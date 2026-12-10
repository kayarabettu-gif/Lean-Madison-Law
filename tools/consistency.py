#!/usr/bin/env python3
"""Stage A: extract the numbers the code states twice, and its forfeiture ranges.

Input : data/raw/municode/sections.jsonl (gitignored cache)
Output: data/number-pairs.csv   every number written in words and figures, "thirty (30)",
                                 "fifty dollars ($50)", with both values
        data/penalty-ranges.csv every "not less than $X nor more than $Y" range, with the
                                 offence ordinal (first/second/...) when the text gives one
History notes and editor's notes are skipped, as in tools/references.py.
"""
import argparse
import csv
import io
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import references  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
UNITS = {'zero': 0, 'one': 1, 'two': 2, 'three': 3, 'four': 4, 'five': 5, 'six': 6, 'seven': 7, 'eight': 8,
         'nine': 9, 'ten': 10, 'eleven': 11, 'twelve': 12, 'thirteen': 13, 'fourteen': 14, 'fifteen': 15,
         'sixteen': 16, 'seventeen': 17, 'eighteen': 18, 'nineteen': 19, 'twenty': 20, 'thirty': 30,
         'forty': 40, 'fifty': 50, 'sixty': 60, 'seventy': 70, 'eighty': 80, 'ninety': 90}
SCALES = {'hundred': 100, 'thousand': 1000, 'million': 10 ** 6}
NUMWORD = (r'(?:zero|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|thirteen|fourteen|'
           r'fifteen|sixteen|seventeen|eighteen|nineteen|twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety|'
           r'hundred|thousand|million)')
# Number words joined by spaces or hyphens ("twenty-five"), "and" ("one hundred and five")
# or a comma ("two thousand, six hundred"), immediately followed by the figure in
# parentheses, optionally with "dollars" between: "fifty dollars ($50)", "ten (10) days".
PAIR = re.compile(r'(?<![A-Za-z])(?P<w>' + NUMWORD + r'(?:(?:[\s-]+|\s+and\s+|,\s+)' + NUMWORD + r')*)'
                  r'\s*(?P<d>dollars\s*)?\(\s*(?P<s>\$)?\s?(?P<n>\d{1,3}(?:,\d{3})+|\d+)(?:\.00)?\s*\)', re.I)


def chain_words(raw):
    """The number named just before the figure. An 'and' that does not follow
    'hundred'/'thousand' ("Step One and two (2)") or a comma that does not follow a
    scale word ends the previous number."""
    toks = re.findall(r'[A-Za-z]+|,', raw.lower())
    out = []
    for i, t in enumerate(toks):
        if t in ('and', ','):
            if (toks[i - 1] if i else '') not in SCALES:
                out = []
            continue
        out.append(t)
    return out


def value(words):
    total = cur = 0
    for w in words:
        if w in UNITS:
            cur += UNITS[w]
        elif w == 'hundred':
            cur = max(cur, 1) * 100
        else:
            total += max(cur, 1) * SCALES[w]
            cur = 0
    return total + cur


AMT = r'\(\s*\$\s?([\d,]+(?:\.\d\d)?)\s*\)'
RANGE = re.compile(r'not\s+less\s+than\s+[^$()]{0,60}?' + AMT + r'\s*(?:,\s*)?(?:nor|and|or)\s+(?:not\s+)?more\s+than\s+'
                   r'[^$()]{0,60}?' + AMT, re.I)
ORDINAL = re.compile(r'\b(first|second|third|fourth|1st|2nd|3rd|4th)\b', re.I)
ORD = {'first': 1, '1st': 1, 'second': 2, '2nd': 2, 'third': 3, '3rd': 3, 'fourth': 4, '4th': 4}


def cents(s):
    return int(round(float(s.replace(',', '')) * 100))


def extract(sec):
    text, page_at = references.flatten(sec['lines'])
    clean = references.mask(text, references.history_spans(text) + references.editor_spans(text))
    pairs, ranges = [], []
    for m in PAIR.finditer(clean):
        words = chain_words(m.group('w'))
        if not words or re.search(r'\d\s*$', clean[max(0, m.start() - 4):m.start()]):
            continue  # "1.5 million dollars ($1,500,000)": the words are only part of the number
        pairs.append({'section': sec['section_id'], 'pdf_page': page_at(m.start()),
                      'words': ' '.join(words), 'word_value': value(words),
                      'figure': m.group('n'), 'figure_value': int(m.group('n').replace(',', '')),
                      'kind': 'dollars' if m.group('s') else 'number'})
    for m in RANGE.finditer(clean):
        after, before = clean[m.end():m.end() + 45], clean[max(0, m.start() - 45):m.start()]
        o = ORDINAL.search(after) or (list(ORDINAL.finditer(before))[-1:] or [None])[0]
        ranges.append({'section': sec['section_id'], 'pdf_page': page_at(m.start()), 'offset': m.start(),
                       'ordinal': ORD[o.group(1).lower()] if o else 0,
                       'min_cents': cents(m.group(1)), 'max_cents': cents(m.group(2))})
    return pairs, ranges


def chains(ranges):
    """Runs of ranges in one section numbered first, second, third ... within 600
    characters of each other: a graduated penalty schedule."""
    out, i = [], 0
    while i < len(ranges):
        r = ranges[i]
        if r['ordinal'] == 1:
            ch, j = [r], i + 1
            while (j < len(ranges) and ranges[j]['section'] == r['section'] and
                   ranges[j]['ordinal'] == ch[-1]['ordinal'] + 1 and ranges[j]['offset'] - ch[-1]['offset'] < 600):
                ch.append(ranges[j])
                j += 1
            if len(ch) > 1:
                out.append(ch)
            i = j
        else:
            i += 1
    return out


def csv_text(fields, rows):
    f = io.StringIO(newline='')
    w = csv.DictWriter(f, fieldnames=fields, lineterminator='\n', extrasaction='ignore')
    w.writeheader()
    w.writerows(rows)
    return f.getvalue()


def generate(sections):
    pairs, ranges = [], []
    for sec in sections:
        p, r = extract(sec)
        pairs += p
        ranges += r
    chain_of = {}
    for n, ch in enumerate(chains(ranges), start=1):
        for r in ch:
            chain_of[(r['section'], r['offset'])] = n
    for r in ranges:
        r['chain'] = chain_of.get((r['section'], r['offset']), 0)
    return {'data/number-pairs.csv': csv_text(['section', 'pdf_page', 'words', 'word_value', 'figure',
                                               'figure_value', 'kind'], pairs),
            'data/penalty-ranges.csv': csv_text(['section', 'pdf_page', 'chain', 'ordinal', 'min_cents',
                                                 'max_cents'], ranges)}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--check', action='store_true')
    args = ap.parse_args()
    sections = [json.loads(l) for l in (ROOT / 'data/raw/municode/sections.jsonl').open()]
    for name, content in generate(sections).items():
        target = ROOT / name
        if args.check:
            if target.read_text() != content:
                raise SystemExit(f'{name} differs from the cache')
        else:
            target.write_text(content)
    print('number pairs and penalty ranges', 'match' if args.check else 'written')


if __name__ == '__main__':
    main()
