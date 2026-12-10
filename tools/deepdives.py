#!/usr/bin/env python3
"""Importer for the Phase 4 deep dives: extract the numbers that the hand-written
Lean models use, with their PDF page, from the cached ordinance text.

  python3 tools/deepdives.py            # rewrite data/deepdives.json from data/raw
  python3 tools/deepdives.py --check    # fail if data/deepdives.json differs

data/deepdives.json is committed; tools/test_deepdives.py checks that each Lean
model (Governance, Housing, Snow) uses exactly these numbers. A phrase that is no
longer found stops the importer: a new edition must be reviewed by hand.
"""
import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import references  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
WORDS = {'two-thirds': (2, 3), 'three-fourths': (3, 4), 'three-quarters': (3, 4)}
NUMBER = {'fourteen': 14, 'sixty-seven': 67}

# (key, section, regex). Each regex must match exactly once in that section's text.
RULES = [
    ('quorum_stated', '2.01', r'As currently constituted, quorum is (?P<w>fourteen) \((?P<n>\d+)\) alderpersons'),
    ('quorum_fraction', '2.01', r'A quorum of the Council shall be (?P<f>two-thirds) (?:\([^)]*\)\s*)?of the members, excluding the Mayor'),
    ('majority_all', '2.18', r'affirmative vote of a (?P<f>majority) of all the members of the Common Council'),
    ('vacancy_rule', '2.18', r'(?P<f>an absence, abstention, vacancy or other failure to vote does not change the number of votes)'),
    ('appropriation', '2.19', r'affirmative vote of (?P<f>three-fourths) \(3/4\) of all members of the Common Council'),
    ('suspend_rules', '2.34', r'The assent of (?P<f>two-thirds) (?:\([^)]*\)\s*)?of all members of the Council shall be required to suspend'),
    ('speaking_time', '2.12', r'unless the Council by a (?P<f>two-thirds) vote of the members present shall grant an extension'),
    ('removal_motion', '2.37', r'Such motion requires a second and an affirmative vote of (?P<f>all members) of the Council'),
    ('removal_vote', '2.37', r'Removal requires an affirmative vote of (?P<f>three-quarters) (?:\([^)]*\)\s*)?of the members of the Common Council'),
    ('respondent_votes', '2.37', r'(?P<f>The alder-respondent shall be permitted to vote)'),
    ('heat_minimum', '27.04', r'A minimum temperature of (?P<w>sixty-seven) degrees Fahrenheit \((?P<n>\d+)°\) shall be maintained in all habitable rooms, kitchens and bathrooms'),
    ('heat_occupant_exception', '27.04', r'(?P<f>The occupant of a room or an apartment may maintain a lesser temperature)'),
    ('snow_deadline', '10.28', r'not later than (?P<n>12):00 noon of the day after the snow or ice has accumulated'),
    ('snow_any_source', '10.28', r'(?P<f>regardless of the source of accumulation)'),
    ('snow_first_offense', '10.28', r'forfeiture of not less than twenty dollars \(\$(?P<lo>\d+)\) nor more than fifty dollars \(\$(?P<hi>\d+)\) for a first offense'),
]


def extract(sections):
    out = {}
    for name, sid, rx in RULES:
        sec = sections[sid]
        text, page_at = references.flatten(sec['lines'])
        pattern = rx.replace(' ', r'\s+')
        ms = list(re.finditer(pattern, text))
        if len(ms) != 1:
            raise SystemExit(f'{name}: expected one match in {sid}, found {len(ms)}')
        m = ms[0]
        g = m.groupdict()
        rec = {'section': sid, 'pdf_page': page_at(m.start())}
        if g.get('f'):
            f = ' '.join(g['f'].split()).lower()
            rec['fraction'] = list(WORDS[f]) if f in WORDS else f
        if g.get('n'):
            rec['value'] = int(g['n'])
            if g.get('w') and NUMBER[g['w']] != rec['value']:
                raise SystemExit(f'{name}: words and digits disagree')
        if g.get('lo'):
            rec['range_dollars'] = [int(g['lo']), int(g['hi'])]
        out[name] = rec
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--check', action='store_true')
    args = ap.parse_args()
    sections = {}
    for line in (ROOT / 'data/raw/municode/sections.jsonl').open():
        s = json.loads(line)
        sections[s['section_id']] = s
    content = json.dumps(extract(sections), indent=1, ensure_ascii=False) + '\n'
    target = ROOT / 'data/deepdives.json'
    if args.check:
        if target.read_text() != content:
            raise SystemExit('data/deepdives.json differs from the cache')
        print('deep-dive values match the cache')
    else:
        target.write_text(content)
        print('data/deepdives.json written')


if __name__ == '__main__':
    main()
