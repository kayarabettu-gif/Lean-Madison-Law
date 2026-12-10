#!/usr/bin/env python3
"""Stage B: regenerate every result and every generated Lean file from committed data.

Standard library only. Inputs are the committed derived CSVs in data/:
  sections.csv, citations.csv, subsection-labels.csv, history-notes.csv,
  catalogue.csv, verification.csv
Outputs: results/*.csv, results/*.json and MadisonLaw/{Inventory,References,Catalogue}*.lean

  python3 tools/build.py            # write
  python3 tools/build.py --check    # fail if anything committed differs (used by CI)
"""
import argparse
import csv
import io
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import catalogue as cat  # noqa: E402
import formal  # noqa: E402
import register  # noqa: E402

from common import (ROOT, VOLUMES, HEADER, key, chapter_of, range_members,  # noqa: E402
                    member_index, resolve_section, read_csv, csv_text, lean_list, pairs, chunked)


# --------------------------------------------------------------------------- inventory
def inventory(sections):
    for s in sections:
        key(s['section_id'])  # validate
    by_ch = defaultdict(list)
    for s in sections:
        by_ch[int(s['chapter'])].append(s)
    chapters = sorted(by_ch)
    files, totals = {}, []
    for vol, rng in VOLUMES:
        body = [HEADER.format(note='inventory.md'), 'import MadisonLaw.Inventory.Basic\n',
                'set_option maxRecDepth 16384\nset_option maxHeartbeats 0\n',
                f'namespace MadisonLaw.Inventory.{vol}\n']
        names, vals = [], []
        for ch in [c for c in chapters if c in rng]:
            rows = by_ch[ch]
            heads = sorted(key(r['section_id']) for r in rows)
            rep = sorted(key(r['section_id']) for r in rows if r['status'] == 'repealed')
            res = sorted(key(r['section_id']) for r in rows if r['status'] == 'reserved')
            rngs = sorted((key(r['section_id']), sorted(key(m) for m in range_members(r['section_id'], r['range_end'])))
                          for r in rows if r['range_end'])
            n = f'ch{ch:02d}'
            body += [chunked(f'{n}Heads', 'List Nat', heads), chunked(f'{n}Repealed', 'List Nat', rep),
                     chunked(f'{n}Reserved', 'List Nat', res),
                     f'def {n}Ranges : List (Nat × List Nat) := '
                     + lean_list(f'({a}, {lean_list(b)})' for a, b in rngs) + '\n',
                     f'def {n} : Chapter := ⟨{ch}, {n}Heads, {n}Repealed, {n}Reserved, {n}Ranges⟩\n']
            v = [len(heads), len(rep), len(res), len(heads) - len(rep) - len(res), len(rngs)]
            body.append(f'theorem {n}_checked : summarize {n} = ⟨true, 1, {", ".join(map(str, v))}⟩ := by decide\n')
            names.append(n)
            vals.append(v)
            totals.append(v)
        agg = [len(names)] + [sum(v[i] for v in vals) for i in range(5)]
        body += [f'def chapters : List Chapter := {lean_list(names)}\n',
                 f'def summary : Summary := aggregate {lean_list("summarize " + n for n in names)}\n',
                 f'theorem summary_checked : summary = ⟨true, {", ".join(map(str, agg))}⟩ := by\n'
                 f'  unfold summary\n  rw [{", ".join(n + "_checked" for n in names)}]\n  decide\n',
                 f'end MadisonLaw.Inventory.{vol}\n']
        files[f'MadisonLaw/Inventory/{vol}.lean'] = '\n'.join(body)
    agg = [len(totals)] + [sum(v[i] for v in totals) for i in range(5)]
    vols = [v for v, _ in VOLUMES]
    files['MadisonLaw/Inventory.lean'] = '\n'.join([
        HEADER.format(note='inventory.md'), *[f'import MadisonLaw.Inventory.{v}' for v in vols],
        '\nnamespace MadisonLaw.Inventory\n',
        f'def summary : Summary := aggregate {lean_list(v + ".summary" for v in vols)}\n',
        '/-- Kernel-checked totals of the frozen section inventory: chapters, headings,',
        '    repealed headings, reserved headings, in-force headings, printed ranges. -/',
        f'theorem summary_checked : summary = ⟨true, {", ".join(map(str, agg))}⟩ := by',
        '  unfold summary', f'  rw [{", ".join(v + ".summary_checked" for v in vols)}]', '  decide\n',
        'end MadisonLaw.Inventory\n'])
    stats = dict(zip(['chapters', 'headings', 'repealed', 'reserved', 'in_force', 'printed_ranges'], agg))
    stats['chapter_numbers'] = chapters
    stats['headings_by_chapter'] = {str(c): len(by_ch[c]) for c in chapters}
    return files, stats


# --------------------------------------------------------------------------- references
def first_label(sub):
    m = re.match(r'\((\d{1,2}[a-z]?)\)', sub or '')
    return m.group(1) if m else ''


def references(sections, citations, labels, verification):
    heads = {key(s['section_id']) for s in sections}
    status = {key(s['section_id']): s['status'] for s in sections}
    ranges = member_index(sections)
    chapters = {int(s['chapter']) for s in sections}
    src_status = {s['section_id']: s['status'] for s in sections}
    lab = {l['section_id']: l['labels'].split() for l in labels}
    verify = {(v['source_section'], v['cited'], v['finding']): v for v in verification}
    out, exc, ext = [], [], []
    for c in citations:
        if c['context'] == 'external':
            ext.append(c)
            continue
        row = dict(c)
        row['source_status'] = src_status.get(c['source_section'], '')
        if c['kind'] == 'chapter':
            ok = int(c['target_chapter']) in chapters
            row.update(resolution='resolved' if ok else 'dangling', resolved_to=f'ch. {c["target_chapter"]}' if ok else '',
                       reason='chapter printed' if ok else 'no such chapter in the edition')
        else:
            res, to, why = resolve_section(c['target_section'], heads, status, ranges)
            row.update(resolution=res, resolved_to=to, reason=why)
        # Subsection layer (reported separately; not part of the Lean section audit).
        sub_state = ''
        lbl = first_label(c['target_subsection'])
        if row['resolution'] == 'resolved' and lbl and c['kind'] != 'chapter':
            have = lab.get(row['resolved_to'], [])
            sub_state = 'found' if lbl in have else ('not_found' if have else 'unstructured')
        row['subsection_check'] = sub_state
        out.append(row)
        finding = ('dangling_chapter' if c['kind'] == 'chapter' and row['resolution'] == 'dangling' else
                   row['resolution'] if row['resolution'] != 'resolved' else
                   'subsection_not_found' if sub_state == 'not_found' else '')
        if finding:
            v = verify.get((c['source_section'], c['cited'], finding), {})
            exc.append(dict(row, finding=finding, verification=v.get('label', 'unreviewed'),
                            current_edition=v.get('current_edition', ''), verification_note=v.get('note', '')))
    return out, exc, ext


def reference_lean(rows):
    """One Lean file per Municode volume of the *target* chapter."""
    secs = [r for r in rows if r['kind'] == 'section']
    by_vol = defaultdict(Counter)
    for r in secs:
        k = key(r['target_section'])
        vol = next(v for v, rng in VOLUMES if chapter_of(k) in rng) if chapter_of(k) <= 45 else None
        by_vol[vol][k] += 1
    files, aggs = {}, []
    for vol, rng in VOLUMES:
        targets = sorted(by_vol[vol].items())
        dangling = [(k, c) for k, c in targets if resolve_cached(k)[0] == 'dangling']
        stale = [(k, c) for k, c in targets if resolve_cached(k)[0] == 'stale']
        total = sum(c for _, c in targets)
        body = [HEADER.format(note='references.md'), f'import MadisonLaw.Inventory.{vol}',
                'import MadisonLaw.References.Basic\n',
                'set_option maxRecDepth 16384\nset_option maxHeartbeats 0\n',
                f'namespace MadisonLaw.References.{vol}\n',
                'open MadisonLaw.Inventory in',
                f'def index : Index := Index.ofChapters Inventory.{vol}.chapters\n',
                '/-- (target section key, number of citation occurrences), for every MGO section',
                '    citation whose target chapter lies in this volume. -/',
                chunked('targets', 'List (Nat × Nat)', [f'({k}, {c})' for k, c in targets], per=6),
                'def result : Audit := audit index targets\n',
                '/-- Exact dangling and stale targets with their occurrence counts. -/',
                f'theorem result_checked : result = ⟨{len(targets)}, {total}, {pairs(dangling)}, {pairs(stale)}⟩ := by decide\n',
                '/-- Every target that is not listed as dangling is a printed heading, a child of one,',
                '    or inside a printed range: the resolved set is contained in the heading set. -/',
                'theorem resolved_subset : (targets.filter (fun t => !(result.dangling.map Prod.fst).contains t.1)).all',
                '    (fun t => index.covers t.1) = true := by decide\n',
                f'end MadisonLaw.References.{vol}\n']
        files[f'MadisonLaw/References/{vol}.lean'] = '\n'.join(body)
        aggs.append((len(targets), total, sum(c for _, c in dangling), len(dangling), sum(c for _, c in stale), len(stale)))
    vols = [v for v, _ in VOLUMES]
    tot = [sum(a[i] for a in aggs) for i in range(6)]
    files['MadisonLaw/References.lean'] = '\n'.join([
        HEADER.format(note='references.md'), *[f'import MadisonLaw.References.{v}' for v in vols],
        '\nnamespace MadisonLaw.References\n',
        f'def summary : Total := aggregate {lean_list(v + ".result" for v in vols)}\n',
        '/-- Distinct targets, citation occurrences, dangling occurrences, distinct dangling',
        '    targets, stale occurrences, distinct stale targets, over the whole code. -/',
        f'theorem summary_checked : summary = ⟨{", ".join(map(str, tot))}⟩ := by',
        '  unfold summary', f'  rw [{", ".join(v + ".result_checked" for v in vols)}]',
        '  decide\n', 'end MadisonLaw.References\n'])
    return files, dict(zip(['distinct_targets', 'section_citations', 'dangling_citations', 'dangling_targets',
                            'stale_citations', 'stale_targets'], tot))


_RESOLVE = {}


def resolve_cached(k):
    return _RESOLVE[k]


# --------------------------------------------------------------------------- main
def generate():
    sections = read_csv('data/sections.csv')
    citations = read_csv('data/citations.csv')
    labels = read_csv('data/subsection-labels.csv')
    verification = read_csv('data/verification.csv')
    files, inv_stats = inventory(sections)

    heads = {key(s['section_id']) for s in sections}
    status = {key(s['section_id']): s['status'] for s in sections}
    ranges = member_index(sections)
    for c in citations:
        if c['kind'] != 'chapter' and c['context'] == 'mgo':
            k = key(c['target_section'])
            _RESOLVE[k] = resolve_section(c['target_section'], heads, status, ranges)

    rows, exc, ext = references(sections, citations, labels, verification)
    lean, ref_stats = reference_lean(rows)
    files.update(lean)
    fields = ['source_section', 'source_status', 'pdf_page', 'kind', 'keyword', 'cited', 'target_section',
              'target_subsection', 'target_chapter', 'resolution', 'resolved_to', 'reason', 'subsection_check']
    files['results/references.csv'] = csv_text(fields, rows)
    files['results/reference-exceptions.csv'] = csv_text(
        ['finding', 'verification', 'current_edition', 'verification_note'] + fields,
        sorted(exc, key=lambda r: (['dangling', 'dangling_chapter', 'stale', 'subsection_not_found'].index(r['finding']),
                                   key(r['source_section']), int(r['pdf_page']))))
    files['results/references-external.csv'] = csv_text(
        ['source_section', 'pdf_page', 'kind', 'keyword', 'cited', 'external_reason'], ext)
    by = Counter((r['kind'], r['resolution']) for r in rows)
    fexc = Counter(e['finding'] for e in exc)
    vexc = Counter((e['finding'], e['verification']) for e in exc)
    ref_json = {
        'section_citations': sum(v for (k, _), v in by.items() if k == 'section'),
        'section_resolved': by[('section', 'resolved')], 'section_stale': by[('section', 'stale')],
        'section_dangling': by[('section', 'dangling')],
        'deposit_schedule_citations': sum(1 for r in rows if r['keyword'] == 'deposit-schedule'),
        'chapter_citations': sum(v for (k, _), v in by.items() if k == 'chapter'),
        'chapter_dangling': by[('chapter', 'dangling')],
        'relative_subsection_citations': sum(v for (k, _), v in by.items() if k == 'relative_subsection'),
        'external_citations': len(ext),
        'subsection_checks': dict(sorted(Counter(r['subsection_check'] for r in rows if r['subsection_check']).items())),
        'this_chapter_mentions': sum(int(l['this_chapter_mentions']) for l in labels),
        'exceptions': dict(sorted(fexc.items())),
        'exceptions_by_verification': {f'{a}/{b}': n for (a, b), n in sorted(vexc.items())},
        'confirmed_by_target': {f'{f}/{t}': n for (f, t), n in sorted(Counter(
            (e['finding'], e['resolved_to'] or e['target_section']) for e in exc
            if e['verification'] == 'confirmed').items())},
        'confirmed_still_printed_in_current_edition': sum(
            1 for e in exc if e['verification'] == 'confirmed' and e['current_edition'].startswith(('still printed', 'citation still printed'))),
        'confirmed_corrected_since_snapshot': sum(
            1 for e in exc if e['verification'] == 'confirmed'
            and e['current_edition'].startswith(('corrected', 'removed', 'no longer'))),
        'source_sections_with_citations': len({r['source_section'] for r in rows}),
        'lean': ref_stats,
    }

    cat_files, cat_stats = cat.generate(ROOT, sections)
    files.update(cat_files)

    d_files, d_stats, d_mism = formal.drafting()
    files.update(d_files)
    s_files, s_stats = formal.subsections(rows, labels)
    files.update(s_files)
    title_rows = list(csv.DictReader(io.StringIO(cat_files['results/title-targets.csv'])))
    t_files, t_stats = formal.titles(title_rows, sections)
    files.update(t_files)
    files['results/number-mismatches.csv'] = csv_text(
        ['section', 'pdf_page', 'words', 'word_value', 'figure', 'figure_value', 'kind'], d_mism)
    reg, reg_stats = register.build(exc, d_mism, title_rows)
    files['results/inconsistencies.csv'] = csv_text(register.FIELDS, reg)
    files['results/inconsistencies.md'] = register.markdown(reg, reg_stats) + '\n'
    summary = {'inventory': inv_stats, 'references': ref_json, 'catalogue': cat_stats,
               'drafting': d_stats, 'subsections_lean': s_stats, 'titles_lean': t_stats, 'register': reg_stats,
               'source': json.loads((ROOT / 'data/source.json').read_text())}
    files['results/summary.json'] = json.dumps(summary, indent=2, ensure_ascii=False) + '\n'
    return files


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--check', action='store_true')
    args = ap.parse_args()
    files = generate()
    bad = []
    for name, content in files.items():
        target = ROOT / name
        if args.check:
            if not target.exists() or target.read_text(encoding='utf-8') != content:
                bad.append(name)
        else:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(content, encoding='utf-8')
    if bad:
        raise SystemExit('generated files differ from committed copies: ' + ', '.join(bad))
    print(f"{len(files)} generated files {'match' if args.check else 'written'}.")


if __name__ == '__main__':
    main()
