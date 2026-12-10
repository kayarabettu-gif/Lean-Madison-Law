"""Unit tests for the PDF-text parsers, on synthetic text (no Municode content needed)."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import mgo  # noqa: E402
import inventory  # noqa: E402
import references  # noqa: E402


def test_heading_with_text_on_same_line():
    m = mgo.HEADING.match('1.01 CONSTRUCTION OF ORDINANCES.  In the construction of the ordinances')
    assert m and m.group('id') == '1.01' and m.group('head') == 'CONSTRUCTION OF ORDINANCES'


def test_heading_ending_in_a_number():
    m = mgo.HEADING.match('12.88 PENALTY FOR VIOLATING SECTION 12.87. ')
    assert m and m.group('head') == 'PENALTY FOR VIOLATING SECTION 12.87'


def test_title_case_toc_line_is_not_a_body_heading():
    assert not mgo.HEADING.match('1.01 Construction of Ordinances.')


def test_running_headers_are_removed():
    title = mgo.norm('ZONING CODE ORDINANCE')
    assert mgo.is_running_header('28.005 ZONING CODE', title)
    assert mgo.is_running_header('28.006ZONING CODE', title)
    assert not mgo.is_running_header('28.001 TITLE.', title)


def test_footer():
    assert mgo.FOOTER.match('1 - 8Rev. 27, May 2026 ')
    assert mgo.FOOTER.match('28 - 253 Rev. 25, August 2025 ')


@pytest.mark.parametrize('heading,note,status', [
    ('RESERVED FOR FUTURE USE', '(R. by ORD-07-00127, 10-5-07)', 'repealed'),
    ('Reserved for Future Use.', '', 'reserved'),
    ('RESERVED', 'Rep. by ORD-14-00012, 1-14-14', 'repealed'),
    ('TITLE', '', 'in_force'),
])
def test_classify(heading, note, status):
    assert mgo.classify(heading, note) == status


def test_wrapped_heading_is_joined():
    rows = [(87, '1.07 IMPRISONMENT UPON FAILURE TO PAY PENALTY IMPOSED FOR VIOLATION OF '),
            (87, 'ORDINANCE.  When a forfeiture shall be imposed')]
    joined = inventory.join_headings(rows)
    assert len(joined) == 1 and mgo.HEADING.match(joined[0][1]).group('id') == '1.07'


def test_listed_reserved_headings_are_split():
    out = inventory.expand_lists([(1441, '24.10, 24.11 Reserved for Future Use. ')])
    assert [l.split()[0] for _, l in out] == ['24.10', '24.11']


def test_out_of_order_heading_is_text():
    toc = [(1, '28.182 Zoning Map.'), (1, '28.183 Conditional Uses.')]
    body = [(2, '28.182 ZONING MAP. text'), (2, '28.183 Conditional Uses.'),
            (3, '28.183 CONDITIONAL USES. (1) Statement')]
    toc_rows, heads, _ = inventory.parse_chapter(28, 'ZONING CODE ORDINANCE', toc + body)
    assert [h['section_id'] for h in heads] == ['28.182', '28.183']


def section(text, sid='9.99', ch=9):
    return {'section_id': sid, 'chapter': ch, 'lines': [(500, l) for l in text.split('\n')]}


def test_history_notes_are_not_citations():
    s = section('9.99 TEST. Heading line\nSee Sec. 12.138(3). (Renumbered from Sec. 15.24 by Ord. 7485, 1-2-80)')
    cites, notes, _, _ = references.extract_section(s)
    assert [c['target_section'] for c in cites if c['kind'] == 'section'] == ['12.138']
    assert notes[0]['enactment'] == 'Ord. 7485' and notes[0]['date'] == '1980-01-02'


def test_statute_and_survey_contexts_are_external():
    s = section('9.99 TEST.\nas defined in Wis. Stat. Section 19.35(1), and Section 26, Town 6 North; '
                'see Section 10.28 of the Wisconsin Statutes and Sec. 10.28, MGO')
    cites, _, _, _ = references.extract_section(s)
    ctx = [(c['cited'], c['context']) for c in cites if c['kind'] == 'section']
    assert ('10.28', 'mgo') in ctx and ('19.35(1)', 'external') in ctx
    assert sum(1 for c, k in ctx if k == 'mgo') == 1


def test_lists_and_ranges_after_one_keyword():
    s = section('9.99 TEST.\nviolating Sections 12.89 through 12.915 or Secs. 9.13, 9.135, and 9.136 apply.')
    cites, _, _, _ = references.extract_section(s)
    assert [c['target_section'] for c in cites] == ['12.89', '12.915', '9.13', '9.135', '9.136']


def test_malformed_enactment_number_is_kept_verbatim():
    s = section('9.99 TEST.\ntext (Cr. by ORD-15-0000008, 1-28-15; Am. by ORD-25-00094, 12-20-25)')
    _, notes, _, _ = references.extract_section(s)
    assert [n['enactment'] for n in notes] == ['ORD-15-0000008', 'ORD-25-00094']


def test_deposit_schedule_rows():
    s = section('1.08 ISSUANCE OF CITATIONS.\nPossession of assault weapon prohibited. 25.025 $1,000\n'
                'Three hour parking in parks. 8.18(1) & (8)(b) $60, 1st', sid='1.08', ch=1)
    cites, _, _, _ = references.extract_section(s)
    assert [(c['keyword'], c['target_section']) for c in cites] == [
        ('deposit-schedule', '25.025'), ('deposit-schedule', '8.18')]


import consistency  # noqa: E402


def pairs_of(text):
    p, _ = consistency.extract(section('9.99 TEST.\n' + text))
    return [(x['words'], x['word_value'], x['figure_value']) for x in p]


def test_number_pairs_agree_and_disagree():
    assert pairs_of('within thirty (30) days') == [('thirty', 30, 30)]
    assert pairs_of('a fee of twenty-five dollars ($25)') == [('twenty five', 25, 25)]
    assert pairs_of('no less than ten twenty-five dollars ($25)') == [('ten twenty five', 35, 25)]


def test_number_pair_edge_cases():
    assert pairs_of('one (1) at Step One and two (2) at Step Two') == [('one', 1, 1), ('two', 2, 2)]
    assert pairs_of('two thousand, six hundred forty (2,640) feet') == [('two thousand six hundred forty', 2640, 2640)]
    assert pairs_of('exceeds 1.5 million dollars ($1,500,000)') == []


def test_penalty_ranges_and_chains():
    s = section('9.99 TEST.\nforfeiture of not less than twenty dollars ($20) nor more than fifty dollars ($50) '
                'for a first offense and not less than thirty dollars ($30) nor more than one hundred dollars '
                '($100) for a second offense.')
    _, r = consistency.extract(s)
    assert [(x['ordinal'], x['min_cents'], x['max_cents']) for x in r] == [(1, 2000, 5000), (2, 3000, 10000)]
    assert len(consistency.chains(r)) == 1
