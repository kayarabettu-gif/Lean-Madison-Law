#!/usr/bin/env python3
"""Stage A: build the section inventory from the cached Municode publication text.

Input : data/raw/municode/pages.jsonl (built by tools/fetch_municode.py; gitignored)
Output: data/sections.csv, data/toc-entries.csv            (committed, derived only)
        data/raw/municode/sections.jsonl                   (section text; gitignored)

Run `python3 tools/inventory.py --check` to confirm the committed CSVs match the cache.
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
FIELDS = ['chapter', 'section_id', 'range_end', 'heading', 'status', 'node_id', 'url',
          'job_id', 'pdf_page', 'in_toc']
TOC_FIELDS = ['chapter', 'section_id', 'range_end', 'heading', 'status', 'pdf_page', 'in_body']


def chapters(pages):
    """Yield (chapter, title, [(pdf_page, line), ...]) for chapters 1-45."""
    starts = []
    end_page = None
    for p in pages:
        lines = [l for l in p['text'].splitlines() if l.strip()]
        if not lines:
            continue
        m = mgo.CHAPTER_START.match(lines[0])
        if m and p['page'] > 80:
            title = []
            for l in lines[1:4]:
                if re.match(r'^\s*(Section|Subchapter|\(|Chapter\s+\d)', l) or re.match(r'^\s*' + mgo.SEC, l):
                    break
                title.append(l.strip().rstrip('*').strip())
            starts.append((int(m.group(1)), ' '.join(title), p['page']))
        if lines[0].strip() == 'APPENDIX' and end_page is None and starts:
            end_page = p['page']
    bounds = [s[2] for s in starts[1:]] + [end_page]
    for (ch, title, first), last in zip(starts, bounds):
        # Several chapters end with a printed subject index (pages starting "A",
        # with dot leaders to section numbers). The index is not section text.
        for p in pages[first:last - 1]:
            ls = [l.strip() for l in p['text'].splitlines() if l.strip()]
            if ls and ls[0] == 'A' and any(re.search(r'\.{5,}\s*' + mgo.SEC, l) for l in ls):
                last = p['page']
                break
        rows = []
        for p in pages[first - 1:last - 1]:
            for l in mgo.strip_furniture(p['text'].splitlines(), title):
                if l.strip():
                    rows.append((p['page'], l))
        yield ch, title, rows


def join_toc(rows):
    """Join wrapped TOC entries: continuation lines do not start with a number."""
    out = []
    for page, l in rows:
        s = l.strip()
        if mgo.TOC_ENTRY.match(s):
            out.append([page, s])
        elif out and not re.match(r'^(Subchapter|SUBCHAPTER|History|\*|[A-Z][A-Z ,&\-]+$)', s):
            out[-1][1] += ' ' + s
    return out


CAPS_START = re.compile(r'^\s*' + mgo.SEC + r'(?:' + mgo.DASH + mgo.SEC + r')?\.?\s+[A-Z"“][^a-z]*$')
CAPS_LINE = re.compile(r'^[^a-z]+$')
BARE_RESERVED = re.compile(r'^\s*(?P<id>' + mgo.SEC + r')(?:' + mgo.DASH + r'(?P<end>' + mgo.SEC + r'))?\.?\s+'
                           r'(?P<head>RESERVED(?: FOR FUTURE USE)?|REPEALED)\s*$')


def join_headings(rows):
    """Join an all-capitals heading that wraps onto following lines, e.g.
    "1.07 IMPRISONMENT UPON FAILURE TO PAY PENALTY IMPOSED FOR" + "VIOLATION OF
    ORDINANCE." Joined lines keep the page of the heading's first line."""
    out, i = [], 0
    while i < len(rows):
        page, l = rows[i]
        if CAPS_START.match(l) and not heading_match(l):
            joined, j, done = l.rstrip(), i + 1, False
            while j < len(rows) and j <= i + 3:
                joined += ' ' + rows[j][1].strip()
                if mgo.HEADING.match(joined):
                    out.append((page, joined))
                    i, done = j + 1, True
                    break
                if not CAPS_LINE.match(rows[j][1]):
                    break
                j += 1
            if done:
                continue
        out.append((page, l))
        i += 1
    return out


def heading_match(l):
    m = mgo.HEADING.match(l)
    if m:
        return m.group('id'), m.group('end') or '', m.group('head').strip(), m.group('rest')
    m = BARE_RESERVED.match(l)
    if m:
        return m.group('id'), m.group('end') or '', m.group('head').strip(), ''
    return None


LISTED = re.compile(r'^\s*(' + mgo.SEC + r'(?:\s*,\s*' + mgo.SEC + r')+)\s+((?:RESERVED|Reserved)\b.*)$')


def expand_lists(rows):
    """"24.10, 24.11 Reserved for Future Use." prints two reserved headings on one line."""
    out = []
    for page, l in rows:
        m = LISTED.match(l)
        if m:
            out += [(page, f'{sid} {m.group(2)}') for sid in re.split(r'\s*,\s*', m.group(1))]
        else:
            out.append((page, l))
    return out


def parse_chapter(ch, title, rows):
    """Split a chapter into its table of contents and body headings."""
    rows = join_headings(expand_lists(rows))
    first_body = next((i for i, (_, l) in enumerate(rows) if heading_match(l)), len(rows))
    toc = []
    for page, s in join_toc(rows[:first_body]):
        m = mgo.TOC_ENTRY.match(s)
        if m.group('id').split('.')[0] != str(ch):
            continue
        head = m.group('head').strip()
        toc.append({'chapter': ch, 'section_id': m.group('id'), 'range_end': m.group('end') or '',
                    'heading': head, 'status': mgo.classify(head, mgo.note_of(head)),
                    'pdf_page': page})
    # Fallback for body headings printed in title case or without a final period
    # (e.g. "3.035 Office of the Common Council ...", "40.06 APPLICATION"): accept a
    # line that starts with a TOC number followed by that entry's own heading words.
    pending = {t['section_id']: mgo.norm(re.sub(r'\([^)]*\)\s*$', '', t['heading']))[:24]
               for t in toc}
    # Headings must follow the chapter's own table of contents in order; a heading-like
    # line out of order (a table cell such as "28.183 Conditional Uses.") is text.
    order = {t['section_id']: i for i, t in enumerate(toc)}
    toc_ids = [t['section_id'] for t in toc]
    last = -1
    body, texts = [], []
    for page, l in rows[first_body:]:
        m = heading_match(l)
        if not m:
            f = re.match(r'^\s*(' + mgo.SEC + r')\s+(\S.*)$', l)
            nxt = toc_ids[last + 1] if last + 1 < len(toc_ids) else None
            if f and f.group(1) == nxt and pending.get(nxt) and \
                    mgo.norm(f.group(2)).startswith(pending[nxt]):
                m = (f.group(1), '', f.group(2).strip().rstrip('.').strip(), '')
        if m and m[0] in order:
            if order[m[0]] <= last:
                m = None
            else:
                last = order[m[0]]
        if m:
            pending.pop(m[0], None)
        if m and m[0].split('.')[0] == str(ch):
            sid, end, head, rest = m
            body.append({'chapter': ch, 'section_id': sid, 'range_end': end,
                         'heading': head, 'pdf_page': page, 'rest': rest})
            texts.append([sid, page, [(page, l)]])
        elif texts:
            texts[-1][2].append((page, l))
    # A repeal note follows the heading on the same line or in the section's own text.
    for b, t in zip(body, texts):
        own = ' '.join([b['rest']] + [l for _, l in t[2][1:]])[:400]
        b['status'] = mgo.classify(b['heading'], own)
    return toc, body, texts


def build(pages):
    sections, toc_rows, text_rows, chapters_seen = [], [], [], []
    for ch, title, rows in chapters(pages):
        chapters_seen.append((ch, title))
        toc, body, texts = parse_chapter(ch, title, rows)
        seen = set()
        toc_ids = {t['section_id'] for t in toc}
        body_ids = set()
        toc_status = {t['section_id']: t['status'] for t in toc}
        for b, t in zip(body, texts):
            sid = b['section_id']
            pair = {b['status'], toc_status.get(sid, b['status'])}
            b['status'] = ('repealed' if 'repealed' in pair else
                           'reserved' if 'reserved' in pair else 'in_force')
            if sid in seen:
                raise ValueError(f'heading {sid} printed twice in chapter {ch}')
            seen.add(sid)
            body_ids.add(sid)
            sections.append({
                'chapter': ch, 'section_id': sid, 'range_end': b['range_end'],
                'heading': b['heading'], 'status': b['status'],
                'node_id': mgo.chapter_node(ch), 'url': mgo.chapter_url(ch),
                'job_id': mgo.EDITION['municode_version_id'], 'pdf_page': b['pdf_page'],
                'in_toc': int(sid in toc_ids)})
            text_rows.append({'section_id': sid, 'chapter': ch, 'pdf_page': t[1],
                              'status': b['status'], 'lines': t[2]})
        for t in toc:
            t['in_body'] = int(t['section_id'] in body_ids)
            toc_rows.append(t)
    return sections, toc_rows, text_rows, chapters_seen


def csv_text(fields, rows):
    f = io.StringIO(newline='')
    w = csv.DictWriter(f, fieldnames=fields, lineterminator='\n', extrasaction='ignore')
    w.writeheader()
    w.writerows(rows)
    return f.getvalue()


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--check', action='store_true')
    args = ap.parse_args()
    pages = [json.loads(l) for l in (RAW / 'pages.jsonl').open()]
    sections, toc, texts, chs = build(pages)
    outputs = {'data/sections.csv': csv_text(FIELDS, sections),
               'data/toc-entries.csv': csv_text(TOC_FIELDS, toc)}
    for name, content in outputs.items():
        target = ROOT / name
        if args.check:
            if target.read_text() != content:
                raise SystemExit(f'{name} differs from the cache')
        else:
            target.write_text(content)
    if not args.check:
        with (RAW / 'sections.jsonl').open('w') as f:
            for t in texts:
                f.write(json.dumps(t) + '\n')
    print(f'{len(chs)} chapters, {len(sections)} body headings, {len(toc)} TOC entries')


if __name__ == '__main__':
    main()
