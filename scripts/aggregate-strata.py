"""Collect the Strata matrix results into a markdown table.

Reads results/s*.json (the per-config files written by test-strata.ps1) and
emits a table sorted by context then decode. Decode is the value measured from
t_first_token (see bench-strata.py); the old differenced numbers are not used.
"""
import glob
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RESULTS = os.path.join(ROOT, 'results')

ORDER = [
    's128-iq4-int8-mtpoff',
    's128-iq4-int8-mtpon',
    's128-iq4-fp16-mtpon',
    's128-q4kxl-int8-mtpon',
    's256-iq4-int8-mtpoff',
    's256-iq4-int8-mtpon',
    's256-iq4-q4_0-mtpon',
]


def load(path):
    for enc in ('utf-8-sig', 'utf-8'):
        try:
            with open(path, encoding=enc) as fh:
                return json.load(fh)
        except json.JSONDecodeError:
            continue
    return None


def main():
    rows = {}
    for f in glob.glob(os.path.join(RESULTS, 's*.json')):
        d = load(f)
        if not d or not d.get('label'):
            continue
        if d.get('decode_tok_s') is None:
            continue
        rows[d['label']] = d

    print('| Config | Model | Ctx | KV | MTP | Prompt | Prefill tok/s | Decode tok/s |')
    print('|---|---|---|---|---|---|---|---|')
    for name in ORDER:
        d = rows.get(name)
        if not d:
            print(f'| {name} | — | — | — | — | — | — | — |')
            continue
        parts = name.split('-')
        ctx = '131.072' if parts[0] == 's128' else '262.144'
        model = 'IQ4_XS' if parts[1] == 'iq4' else 'Q4_K_XL'
        kv = parts[2]
        mtp = 'on' if name.endswith('mtpon') else 'off'
        print(f"| {name} | {model} | {ctx} | {kv} | {mtp} | "
              f"{d['prompt_tokens']:,} | {d['prefill_tok_s']:.0f} | **{d['decode_tok_s']:.1f}** |")


if __name__ == '__main__':
    main()
