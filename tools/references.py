#!/usr/bin/env python3
"""Stage A: extract internal citations and history notes from the cached section text.

Input : data/raw/municode/sections.jsonl (from tools/inventory.py; gitignored)
Output: data/citations.csv          every citation-shaped string, with its context class
        data/subsection-labels.csv  top-level numbered subsections printed in each section
        data/history-notes.csv      enactment numbers and dates in history notes

Only structural, derived values are written.
"""
import argparse
import csv
import io
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import mgo  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / 'data/raw/municode'

SEC = mgo.SEC
SUB = r'(?:\s?\([0-9A-Za-z]{1,4}\))*(?:\s?\d{1,2}\.(?![0-9]))?(?:[a-z]\.)?'
ITEM = r'(?P<sec>' + SEC + r')(?P<sub>' + SUB + r')'
KW = r'(?:Secs?\.|Sections?|SECS?\.|SECTIONS?|Sec\.\s*MGO|MGO|M\.G\.O\.)'
JOIN = r'(?:\s*,\s*(?:and|or)?\s*|\s+(?:and|or|through|thru|to)\s+|\s*[-–—&]\s*)'
ITEM_NC = SEC + SUB
CHAIN = re.compile(r'(?<![A-Za-z])(?P<kw>' + KW + r')\s*(?P<items>' + ITEM_NC +
                   r'(?:' + JOIN + r'(?:' + ITEM_NC + r'|\([0-9A-Za-z]{1,4}\)' + SUB + r'))*)')
ONE = re.compile(r'(?<![\d.])' + ITEM)
POSTFIX = re.compile(r'(?<![\d.\w§])' + ITEM + r'(?=\s*,?\s*(?:MGO\b|M\.G\.O\.|(?:of\s+(?:the\s+)?)?Madison General Ordinances?|of these [Oo]rdinances))')
CHAPTER = re.compile(r'(?<![A-Za-z])(?P<kw>Chapter|CHAPTER|Chap\.|Ch\.)\s+(?P<ch>\d{1,4})(?![\d.]|\s*-\s*\d)')
DEPOSIT = re.compile(r'(?<![\w.(])' + ITEM + r'(?:\s*(?:&|and)\s*(?:\([0-9A-Za-z]{1,4}\))+)?[ \t]*\$\s?\d')
RELATIVE = re.compile(r'(?<![A-Za-z])(?P<kw>[Ss]ubsec(?:tion|\.)?|[Ss]ub\.)\s*\((?P<label>\d{1,2}[a-z]?)\)')

# Context that marks a citation as pointing outside the Madison General Ordinances.
# A marker counts only when it immediately precedes the citation ("Wis. Stat. § 19.35",
# "IFC Section 3103.2"): a statute named earlier in the sentence does not make a later
# "Sec. 10.28, MGO" external.
EXT_BEFORE = re.compile(
    r'(Wis(?:consin)?\.?\s*(?:Stat(?:ute)?s?|Admin(?:istrative)?\.?\s*Code|Adm\.?\s*Code)\.?'
    r'(?:\s*(?:chs?|§§?|ss?)\.?)?|Stats?\.|§+|(?<![A-Za-z])ss?\.|U\.\s?S\.\s?C\.?|C\.\s?F\.\s?R\.?|'
    r'\b(?:IBC|IFC|IRC|IMC|IPC|IECC|IEBC|IFGC|NFPA|ASME|ANSI|NEC|ICC|UDC|SPS|ATCP|NR|DHS|Trans|Comm|'
    r'ILHR|DNR|COMM|HFS|PSC|ASTM|ASHRAE)(?:\s+\d[\d.]*)?|Federal(?:\s+\w+){0,3}|Code of Federal Regulations|'
    r'International\s+\w+(?:\s+\w+)?\s+Code|Plumbing Code|Electrical Code|Laws of(?:\s+\d{4})?)'
    r'[\s,]*(?:Section|Sec\.|Chapter|Ch\.)?\s*$', re.I)
EXT_AFTER = re.compile(
    r'^\W{0,3}(?:,\s*)?(?:of\s+(?:the\s+)?)?(?:Wis(?:consin)?\.?\s*(?:Stat|Adm)|Stats?\b|Wisconsin Statutes|'
    r'(?:the\s+)?[Ss]tatutes|Admin(?:istrative)?\.? Code|IBC|IFC|IRC|NFPA|ASME|ANSI|NEC|ICC|UDC|SPS|ATCP|'
    r'International|Federal|U\.S\.C|C\.F\.R|Uniform Dwelling|Laws of|of the Federal|of the U\.S)')
PLSS_AFTER = re.compile(r'^\W{0,3}(?:Town|T\d|Township|Range)\b')
HISTORY = re.compile(r'\b(?:Cr\.|Am\.|R\.|Rep\.|Renum\.?|Renumbered|Rec\.|R/ReCr|ReCr\.|Created|Amended|'
                     r'Repealed|Ord\.\s*\d|ORD-\d\d-|Adopted|Pub\.)')
EDITOR = re.compile(r'\*?Editor[’\']s\s+note', re.I)
DATE = r'(\d{1,2})-(\d{1,2})-(\d{2,4})'
ENACT = re.compile(r'(?P<num>ORD-\s?\d{2}-\s?\d{5,}|Ord(?:inance)?\.?\s*(?:No\.\s*)?\d{1,2},?\d{3}|Ord(?:inance)?\.?\s*(?:No\.\s*)?\d{3,4})'
                   r'(?P<tail>(?:\s*,\s*(?:(?:Pub(?:lished)?|Adopted|Adopt\.|Eff(?:ective)?)\.?\s*)?' + DATE + r')*)')
ACTION = re.compile(r'(R/ReCr\.?|Rep\.\s*&\s*Rec\.?|R\.\s*&\s*Rec\.?|Renum(?:bered|\.)?|ReCr\.?|Cr\.|Am\.|R\.|Rep\.|Created|Amended|Repealed)')


def flatten(lines):
    """Join a section's lines into one string. Returns (text, page_at_offset).
    A word split by a line-end hyphen in an enactment number ("ORD-21-\\n00016") is rejoined."""
    parts, pages = [], []
    for page, l in lines:
        s = l.rstrip()
        if parts and re.search(r'(ORD-\d\d-|ORD-|\d-)$', parts[-1]):
            sep = ''
        else:
            sep = '\n' if parts else ''
        parts.append(sep + s)
        pages.append(page)
    text, offsets = '', []
    for part, page in zip(parts, pages):
        offsets.append((len(text), page))
        text += part
    def page_at(i):
        pg = offsets[0][1]
        for off, p in offsets:
            if off > i:
                break
            pg = p
        return pg
    return text, page_at


def paren_spans(text):
    """Balanced parenthesised spans (start, end) at every nesting level."""
    spans, stack = [], []
    for i, c in enumerate(text):
        if c == '(':
            stack.append(i)
        elif c == ')' and stack:
            spans.append((stack.pop(), i + 1))
    return spans


def history_spans(text):
    """Outermost parenthesised spans that are history notes, e.g.
    "(Sec. 3.18(3)(c)4. Cr. by Ord. 9546, 7-28-88; Renum. by ORD-07-00048, ...)"."""
    out = []
    for a, b in sorted(paren_spans(text)):
        inner = text[a + 1:b - 1]
        if len(inner) < 6 or not HISTORY.search(inner):
            continue
        if not re.search(r'\b(by|from)\b|ORD-|Ord\.', inner):
            continue
        if out and a < out[-1][1]:
            continue  # nested inside an accepted span
        out.append((a, b))
    return out


def editor_spans(text):
    """An editor's note runs to the next blank-ish break: a line that starts a subsection,
    a heading or another note."""
    out = []
    for m in EDITOR.finditer(text):
        end = len(text)
        for n in re.finditer(r'\n\s*(?:\(\d|\(?[a-z]\)|' + SEC + r'\s+[A-Z]|\*)', text[m.end():]):
            end = m.end() + n.start()
            break
        out.append((m.start(), end))
    return out


def mask(text, spans):
    chars = list(text)
    for a, b in spans:
        for i in range(a, b):
            if chars[i] != '\n':
                chars[i] = ' '
    return ''.join(chars)


def external_reason(text, start, end):
    before = text[max(0, start - 40):start]
    after = text[end:end + 45]
    m = EXT_BEFORE.search(before)
    if m:
        return 'before:' + m.group(0).strip()[:20]
    m = EXT_AFTER.search(after)
    if m:
        return 'after:' + m.group(0).strip()[:20]
    if PLSS_AFTER.search(after):
        return 'land-survey'
    return ''


def top_labels(text):
    """Numbered first-level subsections printed in a section: "(1)", "(2a)", ..."""
    labels = []
    for m in re.finditer(r'(?:^|\n|[.:;]\s{1,3}|\A\S.*?\.\s{1,3})\((\d{1,2}[a-z]?)\)\s+\S', text):
        if m.group(1) not in labels:
            labels.append(m.group(1))
    return labels


def norm_enactment(s):
    s = re.sub(r'\s', '', s)
    m = re.match(r'ORD-(\d\d)-(\d{5,})', s)
    if m:
        # A number with more than five digits is kept verbatim: it is malformed in
        # the source (e.g. "ORD-15-0000008") and must not be silently repaired.
        return f'ORD-{m.group(1)}-{m.group(2)}'
    m = re.search(r'(\d{1,2},?\d{3}|\d{3,4})$', s)
    return 'Ord. ' + m.group(1).replace(',', '') if m else s


def iso(m, d, y):
    y = int(y)
    if y < 100:
        y += 2000 if y <= 26 else 1900
    try:
        import datetime
        return datetime.date(y, int(m), int(d)).isoformat()
    except ValueError:
        return ''


def extract_section(sec):
    text, page_at = flatten(sec['lines'])
    hist = history_spans(text)
    edit = editor_spans(text)
    clean = mask(text, hist + edit)
    sid, ch = sec['section_id'], sec['chapter']
    cites = []
    # The heading line itself is not a citation.
    first_nl = clean.find('\n')
    head_end = first_nl if first_nl > 0 else 0
    taken = set()

    def add(kind, kw, m_start, m_end, raw, tsec, tsub, reason):
        cites.append({'source_section': sid, 'source_chapter': ch, 'pdf_page': page_at(m_start),
                      'offset': m_start, 'kind': kind, 'keyword': kw, 'cited': raw.strip(),
                      'target_section': tsec, 'target_subsection': tsub,
                      'target_chapter': tsec.split('.')[0] if tsec else '',
                      'context': 'external' if reason else 'mgo', 'external_reason': reason})

    for m in CHAIN.finditer(clean):
        if m.start() < head_end:
            continue
        reason = external_reason(clean, m.start(), m.end())
        for it in ONE.finditer(m.group('items')):
            a = m.start('items') + it.start()
            taken.add(a)
            tch = int(it.group('sec').split('.')[0])
            r = reason or ('chapter>45' if tch > 45 else '')
            add('section', m.group('kw'), a, a + len(it.group(0)), it.group(0),
                it.group('sec'), re.sub(r'\s', '', it.group('sub')), r)
    for m in POSTFIX.finditer(clean):
        if m.start() < head_end or m.start() in taken:
            continue
        reason = external_reason(clean, m.start(), m.end())
        tch = int(m.group('sec').split('.')[0])
        add('section', 'postfix-MGO', m.start(), m.end(), m.group(0), m.group('sec'),
            re.sub(r'\s', '', m.group('sub')), reason or ('chapter>45' if tch > 45 else ''))
    if sid == '1.08':
        # The cash-deposit schedule in 1.08(3)-(4) is a table: offence, section, deposit.
        for m in DEPOSIT.finditer(clean):
            if m.start() in taken:
                continue
            tch = int(m.group('sec').split('.')[0])
            add('section', 'deposit-schedule', m.start(), m.end(), m.group(0).split('$')[0],
                m.group('sec'), re.sub(r'\s', '', m.group('sub')), 'chapter>45' if tch > 45 else '')
    for m in CHAPTER.finditer(clean):
        if m.start() < head_end:
            continue
        reason = external_reason(clean, m.start(), m.end())
        n = int(m.group('ch'))
        add('chapter', m.group('kw'), m.start(), m.end(), m.group(0), '', '',
            reason or ('chapter>45' if n > 45 else ''))
        cites[-1]['target_chapter'] = str(n)
    for m in RELATIVE.finditer(clean):
        reason = external_reason(clean, m.start(), m.end())
        add('relative_subsection', m.group('kw'), m.start(), m.end(), m.group(0), sid,
            '(' + m.group('label') + ')', reason)
    this_chapter = len(re.findall(r'\b[Tt]his\s+[Cc]hapter\b', clean))

    notes = []
    for note_no, (a, b) in enumerate(hist, start=1):
        inner = text[a + 1:b - 1]
        flat = re.sub(r'\s+', ' ', inner)
        for e in ENACT.finditer(flat):
            acts = ACTION.findall(flat[:e.start()])
            dates = re.findall(r'(?:(Pub(?:lished)?|Adopted|Adopt|Eff(?:ective)?)\.?\s*)?' + DATE, e.group('tail'))
            if not dates:
                notes.append({'source_section': sid, 'note': note_no, 'pdf_page': page_at(a), 'action': acts[-1] if acts else '',
                              'enactment': norm_enactment(e.group('num')), 'date_kind': '', 'date_text': '',
                              'date': ''})
            for kind, mo, d, y in dates:
                kind = {'Published': 'Pub', 'Adopt': 'Adopted', 'Effective': 'Eff'}.get(kind, kind)
                notes.append({'source_section': sid, 'note': note_no, 'pdf_page': page_at(a), 'action': acts[-1] if acts else '',
                              'enactment': norm_enactment(e.group('num')), 'date_kind': kind,
                              'date_text': f'{mo}-{d}-{y}', 'date': iso(mo, d, y)})
    return cites, notes, top_labels(clean), this_chapter


CITE_FIELDS = ['source_section', 'source_chapter', 'pdf_page', 'offset', 'kind', 'keyword', 'cited',
               'target_section', 'target_subsection', 'target_chapter', 'context', 'external_reason']
NOTE_FIELDS = ['source_section', 'note', 'pdf_page', 'action', 'enactment', 'date_kind', 'date_text', 'date']


def csv_text(fields, rows):
    f = io.StringIO(newline='')
    w = csv.DictWriter(f, fieldnames=fields, lineterminator='\n', extrasaction='ignore')
    w.writeheader()
    w.writerows(rows)
    return f.getvalue()


def generate(sections):
    cites, notes, labels, this_ch = [], [], [], {}
    for sec in sections:
        c, n, lab, tc = extract_section(sec)
        cites += c
        notes += n
        labels.append({'section_id': sec['section_id'], 'labels': ' '.join(lab)})
        this_ch[sec['section_id']] = tc
    return {
        'data/citations.csv': csv_text(CITE_FIELDS, cites),
        'data/history-notes.csv': csv_text(NOTE_FIELDS, notes),
        'data/subsection-labels.csv': csv_text(['section_id', 'labels', 'this_chapter_mentions'],
                                               [dict(l, this_chapter_mentions=this_ch[l['section_id']]) for l in labels]),
    }


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--check', action='store_true')
    args = ap.parse_args()
    sections = [json.loads(l) for l in (RAW / 'sections.jsonl').open()]
    for name, content in generate(sections).items():
        target = ROOT / name
        if args.check:
            if target.read_text() != content:
                raise SystemExit(f'{name} differs from the cache')
        else:
            target.write_text(content)
    print('citations, history notes and subsection labels', 'match' if args.check else 'written')


if __name__ == '__main__':
    main()
