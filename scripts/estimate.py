"""VRAM budget calculator for Qwen4-35B-A3B on a single RTX 4090.

All constants marked [M] are measured from the b12966 llama-server logs on this
machine. Values marked [E] are estimates and are labelled as such in the output.

Measured anchors (llama-1796373118-port-12836-try0.log):
    CUDA0 model buffer       2,324.32 MiB   (dense/attention weights, Q4_K_XL)
    CUDA_Host model buffer  20,672.81 MiB   (routed experts pinned in host RAM)
    CPU model buffer        10,986.57 MiB   (PLE lookup tables, always host)
    KV buffer (main)         2,915.00 MiB @ 149,248 tok  -> 20.0 KiB/token
    KV buffer (indexer)        728.75 MiB @ 149,248 tok  ->  5.0 KiB/token
    RS buffer (SSM state)      252.38 MiB for 4 slots    -> 63.1 MiB/slot
    compute buffer           2,681.93 MiB @ ubatch 2048
    MoE cache (auto)        13,082.72 MiB of 20,400 MiB host experts
    device free at load     23,036 MiB
"""

# [M] measured
TOTAL_VRAM = 24563
FREE_AT_LOAD = 23036
DENSE_GPU_Q4KXL = 2324
EXPERTS_HOST_Q4KXL = 20400
ALL_GPU_IQ4XS = 19222
PLE_HOST = 10987
KV_MAIN_KIB = 20.0      # f16
KV_INDEX_KIB = 5.0      # f16, indexer cache is not affected by -ctk/-ctv
RS_PER_SLOT = 63.1
COMPUTE_UB2048 = 2682

# [E] estimates
KV_QUANT_FACTOR = {"f16": 1.0, "q8_0": 0.5, "q4_0": 0.25}

# Compute buffer depends on whether experts stream over PCIe, and on slot count.
#   Q4_K_XL, parallel 1, ubatch 2048 : 1,245.58 MiB [M]
#   Q4_K_XL, parallel 4, ubatch 2048 : 2,681.93 MiB [M] (Studio's default)
#   IQ4_XS , parallel 1, ubatch  512 :   174.15 MiB [M]
COMPUTE_UB = {
    "q4kxl": {2048: 1246, 1024: 700, 512: 400},
    "iq4xs": {2048: 1200, 1024: 450, 512: 174},
}

CTX_TARGETS = [("128K", 131072), ("256K", 262144), ("512K", 524288)]


def budget(ctx, quant, kv_type, ubatch, margin, moe_cache_mib=None):
    kv_main = ctx * KV_MAIN_KIB * KV_QUANT_FACTOR[kv_type] / 1024
    kv_idx = ctx * KV_INDEX_KIB / 1024
    kv = kv_main + kv_idx
    compute = COMPUTE_UB[quant].get(ubatch, COMPUTE_UB[quant][2048])
    rs = RS_PER_SLOT
    dense = ALL_GPU_IQ4XS if quant == "iq4xs" else DENSE_GPU_Q4KXL
    experts = 0 if quant == "iq4xs" else EXPERTS_HOST_Q4KXL

    fixed = dense + kv + compute + rs + margin
    headroom = FREE_AT_LOAD - fixed
    if experts == 0:
        moe = 0
        ok = headroom >= 0
        resident = 1.0 if ok else None
    else:
        moe = min(experts, max(0, headroom)) if moe_cache_mib is None else moe_cache_mib
        ok = headroom >= 0
        resident = moe / experts if experts else 0
        if moe_cache_mib is not None:
            ok = (FREE_AT_LOAD - (dense + kv + compute + rs + moe_cache_mib)) >= 0
    return dict(ctx=ctx, quant=quant, kv_type=kv_type, ubatch=ubatch,
                dense=dense, kv=kv, kv_main=kv_main, kv_idx=kv_idx,
                compute=compute, rs=rs, margin=margin,
                moe_cache=moe, experts=experts, resident=resident,
                total=fixed + moe, headroom=FREE_AT_LOAD - (fixed + moe),
                fits=ok)


def main():
    print(f"Measured free VRAM at load: {FREE_AT_LOAD} MiB of {TOTAL_VRAM} MiB")
    print("Names: Q4_K_XL keeps routed experts in host RAM (cached in VRAM);")
    print("       IQ4_XS fits all weights on the GPU.\n")

    hdr = (f"{'Ctx':>5} {'Quant':>7} {'KV':>6} {'ub':>5} "
           f"{'KV MiB':>8} {'Cmp MiB':>8} {'MoE cache':>10} {'Resident':>9} "
           f"{'Total':>8} {'Headroom':>9} {'Verdict':>8}")
    print(hdr)
    print("-" * len(hdr))

    for label, ctx in CTX_TARGETS:
        for quant, kv in (("q4kxl", "f16"), ("q4kxl", "q8_0"),
                          ("iq4xs", "f16"), ("iq4xs", "q8_0")):
            b = budget(ctx, quant, kv, 2048, 1024)
            res = "100%" if quant == "iq4xs" and b["fits"] else (
                "spill" if quant == "iq4xs" else f"{b['resident']*100:.0f}%")
            verdict = "OK" if b["fits"] else "NO FIT"
            print(f"{label:>5} {quant:>7} {kv:>6} {2048:>5} "
                  f"{b['kv']:>8.0f} {b['compute']:>8.0f} {b['moe_cache']:>10.0f} "
                  f"{res:>9} {b['total']:>8.0f} {b['headroom']:>9.0f} {verdict:>8}")
        print()

    print("Verdict semantics:")
    print("  q4kxl + OK      -> experts partially resident; decode slows as the")
    print("                     resident share falls (PCIe traffic per token rises).")
    print("  iq4xs + NO FIT  -> weights alone exhaust VRAM; experts must spill")
    print("                     to host RAM, losing IQ4_XS's main advantage.")


if __name__ == "__main__":
    main()
