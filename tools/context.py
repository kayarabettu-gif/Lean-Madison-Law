#!/usr/bin/env python3
"""Print the cached text around a citation, for manual re-checking.

  python3 tools/context.py 23.08 "28.03(2)"        # every occurrence in source section 23.08
  python3 tools/context.py 1.08 --offset 51234     # around a character offset

Reads the gitignored cache (data/raw/municode/sections.jsonl). Offsets are those
recorded in data/citations.csv.
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import references  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('section')
    ap.add_argument('needle', nargs='?')
    ap.add_argument('--offset', type=int)
    ap.add_argument('--width', type=int, default=300)
    args = ap.parse_args()
    for line in (ROOT / 'data/raw/municode/sections.jsonl').open():
        sec = json.loads(line)
        if sec['section_id'] != args.section:
            continue
        text, page_at = references.flatten(sec['lines'])
        hits = [args.offset] if args.offset is not None else []
        if args.needle:
            i = text.find(args.needle)
            while i >= 0:
                hits.append(i)
                i = text.find(args.needle, i + 1)
        for h in hits:
            a, b = max(0, h - args.width), h + args.width
            print(f'--- {args.section} pdf p. {page_at(h)} offset {h}')
            print(text[a:b].replace('\n', ' '))
        return
    raise SystemExit(f'section {args.section} not in cache')


if __name__ == '__main__':
    main()
