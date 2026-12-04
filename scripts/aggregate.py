"""Collect benchmark result JSONs into a markdown table."""
import glob
import json
import os
import sys

RESULTS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'results')

ORDER = [
    'A-q4kxl-live-2k', 'A-q4kxl-live-8k', 'A-q4kxl-live-32k',
    'A-q4kxl-live-64k', 'A-q4kxl-live-120k',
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
    rows = []
    for f in glob.glob(os.path.join(RESULTS, '*.json')):
        d = load(f)
        if d and 'label' in d:
            rows.append(d)

    def key(d):
        label = d['label']
        return (ORDER.index(label) if label in ORDER else 999, label)

    rows.sort(key=key)

    print('| Model / Format | Engine | Ctx limit | Prompt filled | Prefill tok/s '
          '| Decode tok/s | Peak VRAM MiB | Peak RAM MiB | Eviction / OOM |')
    print('|---|---|---|---|---|---|---|---|---|')
    for d in rows:
        print('| {model} | {eng} | {ctx} | {p:,} | {pre:.0f} | {dec:.1f} | {vram} | {ram} | {note} |'.format(
            model=d.get('quant', 'Q4_K_XL'),
            eng=d.get('engine', 'llama.cpp b12966'),
            ctx=d.get('ctx_limit', '—'),
            p=int(d.get('prompt_n') or 0),
            pre=float(d.get('prefill_tok_s') or 0),
            dec=float(d.get('decode_tok_s') or 0),
            vram=('{:.0f}'.format(d['peak_gpu_used_mib']) if d.get('peak_gpu_used_mib') else '—'),
            ram=('{:.0f}'.format(d['ram_used_peak_mib']) if d.get('ram_used_peak_mib') else '—'),
            note=d.get('note', 'none'),
        ))


if __name__ == '__main__':
    main()
