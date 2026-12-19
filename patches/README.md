# Patches — Minimal Diffs for Custom Engine Bring-Up (Qwen4-35B-A3B)

This directory stores minimal, auditable source diffs for custom engine
bring-up if an engine needs a local patch on the RTX 4090 (`sm_89`, Ada).

## Conventions

- Naming: `<engine>-<short-fix>-<base-commit-short>.patch`
- Minimal scope: one logical fix per patch; no binaries, models, logs, or
  generated results.
- Include provenance: base repository/commit, toolchain/architecture
  (`sm_89`, CUDA version), and the measured command/log proving the patch is
  required.
- Generate from a clean engine checkout:
  `git diff > patches/<engine>-<short-fix>-<base-commit-short>.patch`
  (or `git diff <base>..HEAD > ...`).
- Apply safely:
  `git apply --check patches/<name>.patch` then `git apply patches/<name>.patch`.

## Patch index

No standalone `.patch` files are stored in this repository for the
Qwen4-35B-A3B audit. Existing engine experiments used prebuilt/released
binaries or stock setup flows:

| Patch file | Engine | Fix / upstream reference | Base | Status | Notes |
|---|---|---|---|---|---|
| — | `llama.cpp` b13029/b13400 | No local patch | Unsloth b13029 / upstream b13400 prebuilt | Not needed for tested configs | CUDA 13 runtime must be on PATH; `--moe-cache-mib auto` rejected by b13400 (use explicit value). See [T1](../docs/engines/llama-ab.md). |
| — | `Strata` 0.2.33 / engine 0.1.83 | No local patch | official terminal setup + `setup.py` generated packs | Not needed for tested Qwen4 configs | GSQ-RCO install needed the local pip-stamp workaround documented in [T5](../docs/engines/gsq-rco.md); not a source patch. See [strata bring-up](../docs/engines/strata-bringup.md). |
| — | `Basalt-RTX40` v0.3.3/v0.3.12 | No local patch; vendor binaries | vendor releases under `<BASALT_HOME>` | Not needed | T6 compares v0.3.3 vs v0.3.12 on the same RadixArk NVFP4 pack; use v0.3.12 binary. See [T6](../docs/engines/basalt-rtx40.md). |
