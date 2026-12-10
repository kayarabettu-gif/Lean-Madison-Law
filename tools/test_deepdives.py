"""Regression tests for the deep dives: each hand-written Lean model must use the
numbers the importer extracted from the ordinance text (data/deepdives.json)."""
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
D = json.loads((ROOT / 'data/deepdives.json').read_text())


def lean(name):
    return (ROOT / 'MadisonLaw' / f'{name}.lean').read_text()


def defn(src, name):
    m = re.search(rf'def {name} : [^:=]+ := ([^\n]+)', src)
    assert m, name
    return m.group(1).strip()


def test_governance_constants():
    g = lean('Governance')
    assert int(defn(g, 'quorumStated')) == D['quorum_stated']['value']
    seats = int(defn(g, 'seats'))
    a, b = D['quorum_fraction']['fraction']
    assert -(-a * seats // b) == D['quorum_stated']['value']  # ceil(2/3 * 20) = 14
    assert 'atLeast 3 4 yes seats' in g and D['appropriation']['fraction'] == [3, 4]
    assert D['removal_vote']['fraction'] == [3, 4] and D['removal_motion']['fraction'] == 'all members'
    assert 'atLeast 2 3 yes seats' in g and D['suspend_rules']['fraction'] == [2, 3]
    assert 'atLeast 2 3 yes present' in g and D['speaking_time']['fraction'] == [2, 3]
    assert D['majority_all']['fraction'] == 'majority' and 'seats < 2 * yes' in g


def test_housing_constants():
    h = lean('Housing')
    assert int(defn(h, 'minimumF')) == D['heat_minimum']['value'] == 67
    assert 'occupantChoseLower' in h and D['heat_occupant_exception']['section'] == '27.04'


def test_snow_constants():
    s = lean('Snow')
    assert int(defn(s, 'deadlineHour')) == D['snow_deadline']['value'] == 12
    assert defn(s, 'firstOffense') == '({}, {})'.format(*D['snow_first_offense']['range_dollars'])


def test_every_value_has_a_page():
    assert all(isinstance(v['pdf_page'], int) and v['pdf_page'] > 80 for v in D.values())
