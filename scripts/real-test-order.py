"""Second real test: order-sensitive extraction over a 110K-token document.

The first test could be passed by a single lucky hit per question. This one
asks for all four planted values *in document order*, which forces the model
to actually track the whole window rather than anchor on one match.
"""

import importlib.util
import json
import sys
import time
import urllib.request

HERE = r"C:\Users\MSI\qwen4-a3b-bench"
spec = importlib.util.spec_from_file_location("rt", HERE + r"\scripts\real-test.py")
rt = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rt)

URL = "http://127.0.0.1:18936"
KEY = open(HERE + r"\api-key.txt", encoding="utf-8-sig").read().strip()
EXPECTED = ["ap-southeast-3", "47", "Rahmawati", "0x9F3A-B71C"]

doc = rt.build_document(int(110000 * 4.0))
n = len(rt._post(f"{URL}/tokenize", {"content": doc}, KEY, 600)["tokens"])

question = (
    "The handbook contains exactly four operational notes. List the value each "
    "note introduces, in the order the notes appear, one per line as 'N: value'. "
    "No commentary."
)
user = f"--- HANDBOOK START ---\n{doc}\n--- HANDBOOK END ---\n\n{question}"

t0 = time.time()
resp = rt._post(f"{URL}/v1/chat/completions", {
    "messages": [{"role": "user", "content": user}],
    "max_tokens": 700,
    "temperature": 0.0,
    "top_k": 1,
    "chat_template_kwargs": {"enable_thinking": True},
    "stream": False,
}, KEY, 3600)
wall = time.time() - t0

msg = resp["choices"][0]["message"]
answer = (msg.get("content") or "").strip()
reasoning = msg.get("reasoning_content") or ""
timings = resp.get("timings") or {}

low = answer.lower()
positions = [low.find(e.lower()) for e in EXPECTED]
all_present = all(p >= 0 for p in positions)
in_order = all_present and positions == sorted(positions)

result = {
    "test": "derived-order",
    "prompt_tokens": n,
    "prefill_tok_s": timings.get("prompt_per_second"),
    "decode_tok_s": timings.get("predicted_per_second"),
    "predicted_n": timings.get("predicted_n"),
    "wall_s": round(wall, 2),
    "all_present": all_present,
    "correct_order": in_order,
    "positions": positions,
    "reasoning_chars": len(reasoning),
    "answer": answer[:800],
}
with open(HERE + r"\results\real-test-order-110k.json", "w", encoding="utf-8") as fh:
    json.dump(result, fh, indent=2, ensure_ascii=False)

print(json.dumps({k: v for k, v in result.items() if k != "answer"}, indent=2))
print("\n--- ANSWER ---")
print(answer[:800])
