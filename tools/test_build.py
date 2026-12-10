"""Tests for the resolver, key encoding, catalogue checks and the committed outputs."""
import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import catalogue  # noqa: E402
import common  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]


def test_key_is_injective_on_digit_count():
    assert common.key('3.05') != common.key('3.050')
    assert common.unkey(common.key('28.100.1')) == '28.100.1'
    assert common.parent(common.key('34.507.5')) == common.key('34.507')


@pytest.mark.parametrize('lo,hi,expect', [
    ('12.05', '12.08', ['12.06', '12.07', '12.08']),
    ('12.93', '12.101', ['12.94', '12.95', '12.96', '12.97', '12.98', '12.99', '12.100', '12.101']),
    ('12.51', '12.522', ['12.52', '12.521', '12.522']),
    ('12.1221', '12.124', ['12.1222', '12.1223', '12.1224', '12.1225', '12.1226', '12.1227', '12.1228',
                           '12.1229', '12.123', '12.124']),
])
def test_range_members(lo, hi, expect):
    assert common.range_members(lo, hi) == expect


SECTIONS = [
    {'section_id': '12.01', 'status': 'in_force', 'range_end': ''},
    {'section_id': '12.93', 'status': 'repealed', 'range_end': '12.121'},
    {'section_id': '34.507', 'status': 'in_force', 'range_end': ''},
    {'section_id': '10.085', 'status': 'repealed', 'range_end': ''},
]


@pytest.mark.parametrize('target,res', [
    ('12.01', 'resolved'), ('34.507.5', 'resolved'), ('10.085', 'stale'),
    ('12.100', 'stale'), ('19.16', 'dangling'),
])
def test_resolve(target, res):
    heads = {common.key(s['section_id']) for s in SECTIONS}
    status = {common.key(s['section_id']): s['status'] for s in SECTIONS}
    assert common.resolve_section(target, heads, status, common.member_index(SECTIONS))[0] == res


def test_title_targets_stop_at_purpose_clause():
    t = ('Amending Sec. 1.08(4) of the Madison General Ordinances to allow the Traffic Engineer '
         'to issue citations for violations of Sec. 10.05.')
    assert catalogue.title_targets(t) == [('amending', '1.08')]


def test_title_targets_verbs_and_statutes():
    t = ('Repealing and recreating Section 29.10 and creating Sec. 10.055 pursuant to Wis. Stat. § 66.0103 '
         'of the Madison General Ordinances')
    assert catalogue.title_targets(t) == [('repealing and recreating', '29.10'), ('creating', '10.055')]


def test_legistar_number_suffix_is_normalised():
    assert catalogue.norm_number('ORD-09-00091 & A') == 'ORD-09-00091'
    assert catalogue.ord_key('ORD-15-0000008') is None


def test_generated_files_match_committed_data():
    """Same as `python3 tools/build.py --check`."""
    r = subprocess.run([sys.executable, str(ROOT / 'tools/build.py'), '--check'], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr


def test_every_exception_is_labelled():
    rows = (ROOT / 'results/reference-exceptions.csv').read_text().splitlines()[1:]
    assert rows and not [r for r in rows if ',unreviewed,' in r]


def test_lean_and_python_agree_on_reference_totals():
    s = json.loads((ROOT / 'results/summary.json').read_text())['references']
    assert s['lean']['section_citations'] == s['section_citations']
    assert s['lean']['dangling_citations'] == s['section_dangling']
    assert s['lean']['stale_citations'] == s['section_stale']
    lean = (ROOT / 'MadisonLaw/References.lean').read_text()
    m = re.search(r'summary_checked : summary = ⟨([\d, ]+)⟩', lean)
    assert [int(x) for x in m.group(1).split(',')] == list(s['lean'].values())


def test_register_is_fully_labelled_and_backed_by_lean():
    import csv as _csv
    rows = list(_csv.DictReader((ROOT / 'results/inconsistencies.csv').open()))
    assert rows and all(r['verification'] in ('confirmed', 'plausible') for r in rows)
    modules = {p.relative_to(ROOT).with_suffix('').as_posix().replace('/', '.') for p in (ROOT / 'MadisonLaw').rglob('*.lean')}
    for r in rows:
        if r['lean']:
            assert r['lean'].rsplit('.', 1)[0] in modules, r['lean']


def test_lean_drafting_matches_python():
    s = json.loads((ROOT / 'results/summary.json').read_text())['drafting']
    lean = (ROOT / 'MadisonLaw/Drafting.lean').read_text()
    listed = re.search(r'theorem all_mismatches : allMismatches = \[(.*)\] := by', lean).group(1)
    assert listed.count('(') == s['number_pair_mismatches'] == 3
    assert s['inverted_ranges'] == 0 and s['decreasing_steps'] == 0
