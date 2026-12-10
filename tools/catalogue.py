"""Phase 3: Legistar catalogue and legislative-history audit. Standard library only.

Inputs (committed): data/catalogue.csv, data/history-notes.csv, data/sections.csv,
                    data/chapter-recreations.csv
Checks:
  1. Title -> code. Parse "Creating/Amending/Repealing Section X.YY ..." from the title
     of every passed ordinance codified in the frozen edition and look each target up
     in the section inventory.
  2. Code -> catalogue. Every ORD-YY-NNNNN enactment number in a history note must be
     a Legistar enactment number; its date must agree with Legistar's.
  3. Chronology. Legistar "relations" are classified by the order of the two dates,
     instead of being read as later law amending earlier law.
See the README.
"""
import json
import re
from collections import Counter, defaultdict

from common import (HEADER, chunked, csv_text, key, lean_list, member_index,
                    pairs, read_csv, resolve_section)

# The frozen edition is codified through ORD-26-00022, published May 15, 2026.
CUTOFF_NUMBER = (26, 22)
CUTOFF_DATE = '2026-05-15'
SEC = r'\d{1,2}\.\d{1,5}(?:\.\d{1,2})?'
VERB = re.compile(r'(?P<verb>Repealing\s+and\s+(?:re-?creating|replacing)|Amending\s+and\s+repealing|'
                  r'Renumbering|Re-?creating|Creating|Amending|Repealing|Adopting|Repeal|Amend|Create)', re.I)
SECREF = re.compile(r'(?<![\d.§])(?P<sec>' + SEC + r')(?![\d])')
STATUTE = re.compile(r'(Wis(?:consin)?\.?\s*Stat|Stats?\.|§|Wisconsin Statutes)', re.I)
ORD = re.compile(r'ORD-(\d\d)-(\d{5})(?!\d)')
CHAPTER_EVENT = re.compile(r'(?P<verb>Repealing\s+and\s+recreating|Repealing|Creating)\s+Chapters?\s+(?P<ch>\d{1,2})\b', re.I)


def norm_number(raw):
    """Legistar stores e.g. "ORD-09-00091 & A"; the enactment number is the ORD part."""
    m = ORD.search(raw or '')
    return f'ORD-{m.group(1)}-{m.group(2)}' if m else (raw or '').strip()


def ord_key(num):
    m = ORD.fullmatch(norm_number(num))
    return int(m.group(1)) * 100000 + int(m.group(2)) if m else None


def chapter_events(cat, recreations):
    """Whole-chapter repeals/recreations: from passed ordinance titles, plus chapter
    headers printed in the code (data/chapter-recreations.csv)."""
    ev = defaultdict(list)
    for r in cat:
        if r['status'] != 'Passed' or not r['enactment_number']:
            continue
        for m in CHAPTER_EVENT.finditer(target_clause(r['title']) + ' ' + r['title'][:120]):
            e = (r['enactment_date'] or r['passed_date'], norm_number(r['enactment_number']),
                 re.sub(r'\s+', ' ', m.group('verb').lower()))
            if e not in ev[int(m.group('ch'))]:
                ev[int(m.group('ch'))].append(e)
    for r in recreations:
        e = (r['effective'], r['enactment'], 'repealing and recreating (chapter header)')
        if e not in ev[int(r['chapter'])]:
            ev[int(r['chapter'])].append(e)
    return {ch: sorted(v) for ch, v in ev.items()}


def target_clause(title):
    """The part of a title that names targets: before "of the Madison General
    Ordinances" (or "MGO"), else before the purpose clause " to ..."."""
    t = re.sub(r'\s+', ' ', title)
    m = re.search(r'\bof\s+(?:the\s+)?(?:Madison\s+General\s+Ordinances?|MGO|M\.G\.O\.)', t)
    if m:
        return t[:m.start()]
    m = re.search(r'\s(?:to|entitled|being|which|relating|related|regarding|for)\s', t)
    return t[:m.start()] if m else t


def title_targets(title):
    """[(verb, section)] for every section number named as a target in a title."""
    clause = target_clause(title)
    out, verb = [], ''
    events = sorted([(m.start(), 'v', m.group('verb')) for m in VERB.finditer(clause)] +
                    [(m.start(), 's', m.group('sec')) for m in SECREF.finditer(clause)])
    for pos, kind, val in events:
        if kind == 'v':
            verb = re.sub(r'\s+', ' ', val.lower()).replace('re-creating', 'recreating')
            continue
        if STATUTE.search(clause[max(0, pos - 14):pos]) or int(val.split('.')[0]) > 45:
            continue
        if not verb or verb.startswith('adopt'):
            continue
        out.append((verb, val))
    return out


def in_snapshot(row):
    k = ord_key(row['enactment_number'])
    if k is None:
        return (row['enactment_date'] or row['passed_date'] or '9999') <= CUTOFF_DATE
    yy, n = divmod(k, 100000)
    return (yy, n) <= CUTOFF_NUMBER and (row['enactment_date'] or '') <= CUTOFF_DATE


def title_audit(cat, sections, events, cited_by):
    heads = {key(s['section_id']) for s in sections}
    status = {key(s['section_id']): s['status'] for s in sections}
    ranges = member_index(sections)
    passed = [r for r in cat if r['status'] == 'Passed' and r['enactment_number']]
    pre = [r for r in passed if in_snapshot(r)]
    post = [r for r in passed if not in_snapshot(r)]
    # Later repeals/renumberings named in titles explain an absent target.
    removals = defaultdict(list)
    for r in pre:
        for verb, sec in title_targets(r['title']):
            if verb.startswith(('repealing', 'renumbering', 'repeal')) and 'recreat' not in verb and 'replac' not in verb:
                removals[sec].append((r['enactment_date'] or r['passed_date'], r['enactment_number']))
    rows = []
    for r in pre:
        when = r['enactment_date'] or r['passed_date']
        for verb, sec in title_targets(r['title']):
            res, to, why = resolve_section(sec, heads, status, ranges)
            ch = int(sec.split('.')[0])
            explained = ''
            if res == 'resolved':
                outcome = 'present'
            else:
                outcome = 'absent' if res == 'dangling' else 'repealed_or_reserved'
                later = sorted(x for x in removals.get(sec, []) if x[0] >= when and x[1] != r['enactment_number'])
                recs = [x for x in events.get(ch, []) if when < x[0] and 'recreat' in x[2] or
                        when < x[0] and x[2] == 'repealing']
                if verb.startswith(('repealing', 'repeal')) and 'recreat' not in verb and 'replac' not in verb:
                    explained = 'this ordinance repeals it'
                elif verb.startswith('renumbering'):
                    explained = 'renumbering (old or new number)'
                elif sec == '28.06' and re.search(r'28\.022', r['title']):
                    explained = 'zoning-map transition: title gives the old 28.06 and the new 28.022 number'
                elif recs:
                    explained = f'chapter {ch} later {recs[0][2].split(" (")[0].replace("ing", "ed")} by {recs[0][1]} ({recs[0][0]})'
                elif later:
                    explained = f'later title repeals or renumbers it: {later[0][1]}'
                elif outcome == 'repealed_or_reserved':
                    explained = 'heading retained, marked ' + why.split('marked ')[-1]
            num = norm_number(r['enactment_number'])
            rows.append({'matter_id': r['matter_id'], 'enactment_number': num,
                         'enactment_date': r['enactment_date'], 'verb': verb, 'target_section': sec,
                         'outcome': outcome, 'resolved_to': to, 'explanation': explained,
                         'code_sections_citing_enactment': ' '.join(cited_by.get(num, []))})
    post_rows = [{'matter_id': r['matter_id'], 'enactment_number': r['enactment_number'],
                  'enactment_date': r['enactment_date'], 'passed_date': r['passed_date'],
                  'targets': ' '.join(sorted({s for _, s in title_targets(r['title'])}, key=key)),
                  'title': r['title']} for r in sorted(post, key=lambda r: ord_key(r['enactment_number']) or 0)]
    return rows, post_rows, len(pre), len(post)


def enactment_audit(cat, notes):
    leg = {}
    for r in cat:
        if r['enactment_number']:
            leg.setdefault(norm_number(r['enactment_number']), r)
    rows = []
    for n in notes:
        printed = n['enactment']
        if not printed.startswith('ORD-'):
            continue
        # "ORD-08-000109" or "ORD-15-0000008": more than five digits. Compare by value
        # ("ORD-08-00109", "ORD-15-00008") and record the non-standard form.
        m = re.fullmatch(r'ORD-(\d\d)-(\d{5,})', printed)
        e = f'ORD-{m.group(1)}-{int(m.group(2)):05d}' if m and int(m.group(2)) < 100000 else printed
        fmt = 'standard' if e == printed else 'nonstandard'
        r = leg.get(e)
        if ord_key(e) is None:
            match = 'unreadable_number'
        elif r is None:
            match = 'absent_from_legistar'
        elif not n['date']:
            match = 'no_date_in_note'
        elif n['date_kind'] == 'Eff':
            match = 'effective_date_not_in_legistar'
        elif n['date'] == r['enactment_date']:
            match = 'enactment_date'
        elif r['enactment_date'] and n['date'] == day_before(r['enactment_date']):
            match = 'day_before_enactment_date'
        elif n['date'] == r['passed_date']:
            match = 'passed_date'
        elif n['date'] == r['intro_date']:
            match = 'intro_date'
        else:
            match = 'mismatch'
        rows.append({'source_section': n['source_section'], 'pdf_page': n['pdf_page'], 'action': n['action'],
                     'enactment': e, 'printed_as': printed, 'number_format': fmt,
                     'note_date': n['date'], 'note_date_kind': n['date_kind'],
                     'legistar_matter_id': r['matter_id'] if r else '',
                     'legistar_passed': r['passed_date'] if r else '',
                     'legistar_enactment_date': r['enactment_date'] if r else '', 'match': match})
    return rows


def history_chronology(notes):
    """Within one printed history note, entries normally run oldest to newest. Report
    adjacent entries whose dates run backwards, and the stronger case of an amendment
    dated before the creation it amends ("Am." earlier than "Cr." in the same note)."""
    groups = defaultdict(list)
    for n in notes:
        if n['date']:
            groups[(n['source_section'], n['note'])].append(n)
    backwards, am_before_cr = [], []
    for (sec, note), xs in groups.items():
        for a, b in zip(xs, xs[1:]):
            if a['date'] > b['date']:
                backwards.append((sec, a, b))
        cr = [x['date'] for x in xs if x['action'].startswith(('Cr', 'Created'))]
        for x in xs:
            if x['action'].startswith(('Am', 'Amended')) and cr and x['date'] < min(cr):
                am_before_cr.append((sec, x, min(cr)))
    stats = {'notes_with_dates': len(groups),
             'notes_with_two_or_more_dates': sum(1 for xs in groups.values() if len(xs) > 1),
             'adjacent_pairs': sum(len(xs) - 1 for xs in groups.values() if len(xs) > 1),
             'adjacent_pairs_backwards': len(backwards),
             'amended_before_created': len(am_before_cr)}
    return stats, backwards, am_before_cr


def day_before(iso):
    import datetime
    return (datetime.date.fromisoformat(iso) - datetime.timedelta(days=1)).isoformat()


def chronology(cat, related):
    """Classify each declared Legistar relation by the order of its two dates (passed
    date, else introduction date). A target outside the ordinance catalogue (a
    resolution, plat, petition ...) is dated from data/related-matters.csv."""
    by_id = {r['matter_id']: r for r in cat}
    other = {r['matter_id']: r for r in related}
    when = {i: (r['passed_date'] or r['intro_date']) for i, r in {**other, **by_id}.items()}
    counts, later, outside, edges = Counter(), [], Counter(), set()
    fetched = sum(1 for r in cat if r['relations_fetched'] == '1')
    for r in cat:
        for t in [x for x in r['relations'].split(';') if x]:
            edges.add((r['matter_id'], t))
    for s, t in sorted(edges, key=lambda e: (int(e[0]), int(e[1]))):
        if t not in by_id:
            outside[other.get(t, {}).get('type', 'unknown')] += 1
        a, b = when.get(s, ''), when.get(t, '')
        if not a or not b:
            counts['missing_date'] += 1
        elif a < b:
            counts['target_later'] += 1
            tgt = by_id.get(t) or other.get(t, {})
            later.append({'source_matter_id': s, 'source_enactment': by_id[s]['enactment_number'],
                          'source_date': a, 'target_matter_id': t, 'target_type': tgt.get('type', ''),
                          'target_enactment': tgt.get('enactment_number', ''), 'target_date': b})
        elif a == b:
            counts['same_date'] += 1
        else:
            counts['target_earlier'] += 1
    recip = sum(1 for s, t in edges if (t, s) in edges and int(s) < int(t))
    return {'relations_fetched_for': fetched,
            'matters_with_relations': sum(1 for r in cat if r['relations']),
            'distinct_edges': len(edges),
            'edges_to_ordinances': sum(1 for _, t in edges if t in by_id),
            'edges_outside_ordinance_catalogue_by_type': dict(sorted(outside.items())),
            'classification': dict(sorted(counts.items())),
            'reciprocal_pairs': recip}, later


# ------------------------------------------------------------------------ Lean
BUCKETS, SHARDS = 64, 4


def lean_shards(cat):
    ids = sorted(int(r['matter_id']) for r in cat)
    incoming = defaultdict(list)
    for r in cat:
        for t in sorted({int(x) for x in r['relations'].split(';') if x}):
            incoming[t].append(int(r['matter_id']))
    files, chunks = {}, []
    note = HEADER.format(note='catalogue.md')
    for sh in range(SHARDS):
        name = f'Shard{sh:02d}'
        s = [note, 'import MadisonLaw.Catalogue.Basic\n', 'set_option maxRecDepth 16384\nset_option maxHeartbeats 0\n',
             f'namespace MadisonLaw.Catalogue.{name}\n']
        vals, bn = [], []
        for b in range(sh * BUCKETS // SHARDS, (sh + 1) * BUCKETS // SHARDS):
            suf = f'{b:02d}'
            bid = [i for i in ids if i % BUCKETS == b]
            bt = sorted(t for t in incoming if t % BUCKETS == b)
            groups = [(t, sorted(incoming[t])) for t in bt]
            absent = [(t, len(srcs)) for t, srcs in groups if t not in set(bid)]
            selfs = [t for t, srcs in groups if t in srcs]
            links = sum(len(srcs) for _, srcs in groups)
            peak = max((len(srcs) for _, srcs in groups), default=0)
            s += [chunked('ids' + suf, 'List Nat', bid, per=14),
                  'def links' + suf + ' : Links := ' + lean_list(f'({t}, {lean_list(srcs)})' for t, srcs in groups) + '\n',
                  f'def result{suf} : Audit := audit {b} ids{suf} links{suf}\n',
                  f'theorem bucket{suf} : result{suf} = ⟨true, {len(bid)}, {links}, {pairs(absent)}, '
                  f'{lean_list(selfs)}, {peak}⟩ := by decide\n']
            vals.append([len(bid), links, len(absent), sum(c for _, c in absent), len(selfs), peak])
            bn.append(suf)
        agg = [sum(v[i] for v in vals) for i in range(5)] + [max(v[5] for v in vals)]
        s += ['def summary : Total := aggregate ' + lean_list('total result' + b for b in bn) + '\n',
              f'theorem summary_checked : summary = ⟨true, {", ".join(map(str, agg))}⟩ := by\n'
              f'  unfold summary\n  rw [{", ".join("bucket" + b for b in bn)}]\n  decide\n',
              f'end MadisonLaw.Catalogue.{name}\n']
        files[f'MadisonLaw/Catalogue/{name}.lean'] = '\n'.join(s)
        chunks.append(agg)
    agg = [sum(v[i] for v in chunks) for i in range(5)] + [max(v[5] for v in chunks)]
    return files, agg


def lean_enactments(enact_rows, cat):
    leg = defaultdict(set)
    for r in cat:
        k = ord_key(r['enactment_number'])
        if k is not None:
            leg[k // 100000].add(k)
    cited = defaultdict(Counter)
    for e in enact_rows:
        k = ord_key(e['enactment'])
        if k is not None:
            cited[k // 100000][k] += 1
    years = sorted(set(leg) | set(cited))
    s = [HEADER.format(note='catalogue.md'), 'import MadisonLaw.Catalogue.Basic\n',
         'set_option maxRecDepth 16384\nset_option maxHeartbeats 0\n', 'namespace MadisonLaw.Catalogue.Enactments\n']
    vals = []
    for y in years:
        l, c = sorted(leg[y]), sorted(cited[y].items())
        absent = [(k, n) for k, n in c if k not in leg[y]]
        s += [chunked(f'legistar{y:02d}', 'List Nat', l, per=10),
              chunked(f'cited{y:02d}', 'List (Nat × Nat)', [f'({k}, {n})' for k, n in c], per=8),
              f'theorem year{y:02d} : auditYear {y} legistar{y:02d} cited{y:02d} = '
              f'⟨true, {len(l)}, {len(c)}, {sum(n for _, n in c)}, {pairs(absent)}⟩ := by decide\n']
        vals.append((len(l), len(c), sum(n for _, n in c), len(absent), sum(n for _, n in absent)))
    names = [f'auditYear {y} legistar{y:02d} cited{y:02d}' for y in years]
    tot = [sum(v[i] for v in vals) for i in range(5)]
    s += ['def summary : EnactTotal := enactAggregate ' + lean_list(f'({n})' for n in names) + '\n',
          '/-- Legistar enactment numbers, distinct ORD numbers cited in history notes, their',
          '    occurrences, cited numbers absent from Legistar and the occurrences of those. -/',
          f'theorem summary_checked : summary = ⟨true, {", ".join(map(str, tot))}⟩ := by\n'
          f'  unfold summary\n  rw [{", ".join(f"year{y:02d}" for y in years)}]\n  decide\n',
          'end MadisonLaw.Catalogue.Enactments\n']
    return '\n'.join(s), tot


def generate(root, sections):
    if not (root / 'data/catalogue.csv').exists():
        return {}, {}
    cat = read_csv('data/catalogue.csv')
    notes = read_csv('data/history-notes.csv')
    recreations = read_csv('data/chapter-recreations.csv')

    events = chapter_events(cat, recreations)
    cited_by = defaultdict(list)
    for n in notes:
        if n['source_section'] not in cited_by[n['enactment']]:
            cited_by[n['enactment']].append(n['source_section'])
    trows, post, n_pre, n_post = title_audit(cat, sections, events, cited_by)
    erows = enactment_audit(cat, notes)
    related = read_csv('data/related-matters.csv')
    chron, later = chronology(cat, related)
    hchron, backwards, am_cr = history_chronology(notes)
    files, shard_tot = lean_shards(cat)
    enact_lean, enact_tot = lean_enactments(erows, cat)
    files['MadisonLaw/Catalogue/Enactments.lean'] = enact_lean
    shards = [f'Shard{i:02d}' for i in range(SHARDS)]
    files['MadisonLaw/Catalogue.lean'] = '\n'.join([
        HEADER.format(note='catalogue.md'), *[f'import MadisonLaw.Catalogue.{n}' for n in shards],
        'import MadisonLaw.Catalogue.Enactments', '\nnamespace MadisonLaw.Catalogue\n',
        'def summary : Total := aggregate ' + lean_list(n + '.summary' for n in shards) + '\n',
        '/-- Kernel-checked totals over all 64 disjoint matter-ID buckets: valid partition, ordinance',
        '    matters, declared relation links, relation targets outside the ordinance catalogue,',
        '    links to them, self-links, and the largest number of links into one matter. -/',
        f'theorem summary_checked : summary = ⟨true, {", ".join(map(str, shard_tot))}⟩ := by',
        '  unfold summary', f'  rw [{", ".join(n + ".summary_checked" for n in shards)}]', '  decide\n',
        'end MadisonLaw.Catalogue\n'])

    unexplained = [r for r in trows if r['outcome'] != 'present' and not r['explanation']]
    mism = [e for e in erows if e['match'] in ('absent_from_legistar', 'unreadable_number')]
    mism += [dict(e, match='nonstandard_number') for e in erows if e['number_format'] == 'nonstandard']
    nums = Counter(norm_number(r['enactment_number']) for r in cat if r['enactment_number'])
    odd = [r for r in cat if r['enactment_number'] and not re.fullmatch(r'(ORD|CHA)-\d\d-\d{5}', norm_number(r['enactment_number']))]
    dup = [r for r in cat if r['enactment_number'] and nums[norm_number(r['enactment_number'])] > 1]
    exc = ([dict(finding='title_target_unexplained', key=f"{r['enactment_number']} {r['verb']} {r['target_section']}",
                 detail=f"{r['outcome']}; history notes citing it: {r['code_sections_citing_enactment'] or 'none'}",
                 matter_id=r['matter_id']) for r in unexplained] +
           [dict(finding='history_' + e['match'], key=f"{e['source_section']} {e['printed_as']}",
                 detail=f"note {e['note_date']} ({e['note_date_kind'] or 'unlabelled'}); Legistar passed "
                        f"{e['legistar_passed']}, enactment {e['legistar_enactment_date']}; pdf p. {e['pdf_page']}",
                 matter_id=e['legistar_matter_id']) for e in mism] +
           [dict(finding='legistar_ordinance_with_non_ORD_number', key=f"file {r['file_number']} {r['enactment_number']}",
                 detail=f"passed {r['passed_date']}, enacted {r['enactment_date']}: {r['title'][:120]}",
                 matter_id=r['matter_id']) for r in odd] +
           [dict(finding='legistar_duplicate_number', key=f"file {r['file_number']} {r['enactment_number']}",
                 detail=f"passed {r['passed_date']}: {r['title'][:120]}", matter_id=r['matter_id']) for r in dup] +
           [dict(finding='relation_target_later', key=f"{l['source_enactment'] or l['source_matter_id']} -> "
                 f"{l['target_enactment'] or l['target_matter_id']}",
                 detail=f"{l['source_date']} -> {l['target_date']}", matter_id=l['source_matter_id']) for l in later] +
           [dict(finding='history_amended_before_created', key=f"{sec} {x['enactment']}",
                 detail=f"{x['action']} {x['date']} precedes creation {cr} in the same note; pdf p. {x['pdf_page']}",
                 matter_id='') for sec, x, cr in am_cr])
    files['results/title-targets.csv'] = csv_text(
        ['matter_id', 'enactment_number', 'enactment_date', 'verb', 'target_section', 'outcome', 'resolved_to',
         'explanation', 'code_sections_citing_enactment'], trows)
    files['results/after-snapshot.csv'] = csv_text(
        ['matter_id', 'enactment_number', 'enactment_date', 'passed_date', 'targets', 'title'], post)
    files['results/code-enactments.csv'] = csv_text(
        ['source_section', 'pdf_page', 'action', 'enactment', 'printed_as', 'number_format', 'note_date',
         'note_date_kind', 'legistar_matter_id',
         'legistar_passed', 'legistar_enactment_date', 'match'], erows)
    files['results/catalogue-exceptions.csv'] = csv_text(['finding', 'key', 'detail', 'matter_id'], exc)
    files['results/chronology.json'] = json.dumps(dict(
        legistar_relations=dict(chron, later_edges=later), history_notes=dict(
            hchron, backwards_pairs=[{'section': s, 'from': f"{a['enactment']} {a['date']}",
                                      'to': f"{b['enactment']} {b['date']}", 'pdf_page': a['pdf_page']}
                                     for s, a, b in backwards])), indent=1, ensure_ascii=False) + '\n'
    oc = Counter((r['outcome'], 'explained' if r['explanation'] else 'unexplained') for r in trows if r['outcome'] != 'present')
    stats = {
        'matters': len(cat), 'by_type': dict(sorted(Counter(r['type'] for r in cat).items())),
        'by_status_top': dict(Counter(r['status'] for r in cat).most_common(6)),
        'with_enactment_number': sum(1 for r in cat if r['enactment_number']),
        'earliest_intro': min(r['intro_date'] for r in cat if r['intro_date']),
        'passed_in_snapshot': n_pre, 'passed_after_snapshot': n_post,
        'title_targets': len(trows), 'title_targets_present': sum(1 for r in trows if r['outcome'] == 'present'),
        'title_targets_not_present': {f'{a}/{b}': n for (a, b), n in sorted(oc.items())},
        'title_targets_unexplained': len(unexplained),
        'title_old_zoning_map_only': len({r['enactment_number'] for r in unexplained if r['target_section'] == '28.06'}),
        'title_target_history_elsewhere': sorted(
            f"{r['enactment_number']} {r['target_section']} -> {r['code_sections_citing_enactment']}"
            for r in unexplained if r['code_sections_citing_enactment'] and r['target_section'] != '28.06'
            and r['target_section'] not in r['code_sections_citing_enactment'].split()),
        'history_ord_occurrences': len(erows),
        'history_ord_distinct': len({e['enactment'] for e in erows}),
        'history_match': dict(sorted(Counter(e['match'] for e in erows).items())),
        'legistar_ordinances_with_non_ORD_number': len(odd),
        'legistar_duplicate_numbers': len(dup),
        'history_date_mismatch_ordinances': len({e['enactment'] for e in erows if e['match'] == 'mismatch'}),
        'history_nonstandard_number_occurrences': sum(1 for e in erows if e['number_format'] == 'nonstandard'),
        'history_nonstandard_numbers': len({e['printed_as'] for e in erows if e['number_format'] == 'nonstandard'}),
        'history_pre2004_occurrences': sum(1 for n in notes if not n['enactment'].startswith('ORD-')),
        'chronology': chron,
        'history_chronology': hchron,
        'chapter_events': {str(ch): [list(e) for e in v] for ch, v in sorted(events.items())},
        'lean_shards': dict(zip(['valid', 'matters', 'links', 'absent_targets', 'absent_links', 'self_links',
                                 'max_incoming'], [True] + shard_tot)),
        'lean_enactments': dict(zip(['legistar_numbers', 'cited_numbers', 'cited_occurrences', 'absent_numbers',
                                     'absent_occurrences'], enact_tot)),
    }
    return files, stats
