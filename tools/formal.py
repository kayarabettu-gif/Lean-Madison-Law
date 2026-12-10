"""Generate the Lean modules for the drafting, subsection and ordinance-title checks.

Called by tools/build.py. Inputs are committed data only:
  data/number-pairs.csv, data/penalty-ranges.csv   (tools/consistency.py)
  data/subsection-labels.csv, results rows          (tools/references.py, build.py)
  results/title-targets.csv rows                    (tools/catalogue.py)
"""
import re
from collections import Counter, defaultdict

from common import (HEADER, VOLUMES, chapter_of, chunked, key, lean_list, member_index, pairs, read_csv,
                    resolve_section, unkey)


def label_code(lbl):
    m = re.fullmatch(r'(\d{1,2})([a-z]?)', lbl)
    return int(m.group(1)) * 100 + (ord(m.group(2)) - 96 if m.group(2) else 0)


def volume_of(k):
    return next((v for v, rng in VOLUMES if chapter_of(k) in rng), None)


def drafting():
    pairs_ = read_csv('data/number-pairs.csv')
    ranges = read_csv('data/penalty-ranges.csv')
    triples = [(key(p['section']), int(p['word_value']), int(p['figure_value'])) for p in pairs_]
    mism = [t for t in triples if t[1] != t[2]]
    rs = [(key(r['section']), int(r['chain']), int(r['ordinal']), int(r['min_cents']), int(r['max_cents']))
          for r in ranges]
    files = {}
    n = 4
    size = -(-len(triples) // n)
    names = []
    for i in range(n):
        part = triples[i * size:(i + 1) * size]
        pm = [t for t in part if t[1] != t[2]]
        nm = f'Pairs{i}'
        names.append(nm)
        files[f'MadisonLaw/Drafting/{nm}.lean'] = '\n'.join([
            HEADER.format(note='consistency.md'), 'import MadisonLaw.Drafting.Basic\n',
            'set_option maxRecDepth 16384\nset_option maxHeartbeats 0\n',
            f'namespace MadisonLaw.Drafting.{nm}\n',
            chunked('pairs', 'List Pair', [f'({a}, {b}, {c})' for a, b, c in part], per=8),
            f'theorem count : pairs.length = {len(part)} := by decide\n',
            f'theorem mismatches_checked : mismatches pairs = {lean_list(f"({a}, {b}, {c})" for a, b, c in pm)} := by decide\n',
            f'end MadisonLaw.Drafting.{nm}\n'])
    inv = [r for r in rs if r[4] < r[3]]
    steps = []
    for a, b in zip(rs, rs[1:]):
        if a[1] and a[1] == b[1] and (b[3] < a[3] or b[4] < a[4]):
            steps.append((a, b))
    rl = lambda r: f'⟨{r[0]}, {r[1]}, {r[2]}, {r[3]}, {r[4]}⟩'
    files['MadisonLaw/Drafting/Ranges.lean'] = '\n'.join([
        HEADER.format(note='consistency.md'), 'import MadisonLaw.Drafting.Basic\n',
        'set_option maxRecDepth 16384\nset_option maxHeartbeats 0\n',
        'namespace MadisonLaw.Drafting.Ranges\n',
        '/-- Every "not less than $X nor more than $Y" range in the frozen code, in text order. -/',
        chunked('ranges', 'List Range', [rl(r) for r in rs], per=4),
        f'theorem count : ranges.length = {len(rs)} := by decide\n',
        f'theorem chains : (ranges.map (·.chain)).eraseDups.length = {len({r[1] for r in rs})} := by decide\n',
        f'theorem none_inverted : inverted ranges = {lean_list(rl(r) for r in inv)} := by decide\n',
        f'theorem schedules_never_decrease : decreasingSteps ranges = '
        f'{lean_list(f"({rl(a)}, {rl(b)})" for a, b in steps)} := by decide\n',
        'end MadisonLaw.Drafting.Ranges\n'])
    files['MadisonLaw/Drafting.lean'] = '\n'.join([
        HEADER.format(note='consistency.md'), *[f'import MadisonLaw.Drafting.{nm}' for nm in names],
        'import MadisonLaw.Drafting.Ranges\n', 'namespace MadisonLaw.Drafting\n',
        '/-- All number pairs whose words and figures disagree, across the whole code. -/',
        'def allMismatches : List Pair := ' + ' ++ '.join(f'mismatches {nm}.pairs' for nm in names) + '\n',
        f'theorem all_mismatches : allMismatches = {lean_list(f"({a}, {b}, {c})" for a, b, c in mism)} := by',
        '  unfold allMismatches', '  rw [' + ', '.join(f'{nm}.mismatches_checked' for nm in names) + ']',
        '  rfl\n', 'end MadisonLaw.Drafting\n'])
    stats = {'number_pairs': len(triples), 'dollar_pairs': sum(1 for p in pairs_ if p['kind'] == 'dollars'),
             'number_pair_mismatches': len(mism), 'penalty_ranges': len(rs),
             'penalty_chains': len({r[1] for r in rs if r[1]}),
             'ranges_in_chains': sum(1 for r in rs if r[1]), 'inverted_ranges': len(inv),
             'decreasing_steps': len(steps)}
    rows = [dict(p, mismatch=int(p['word_value'] != p['figure_value'])) for p in pairs_]
    return files, stats, [r for r in rows if r['mismatch']]


def subsections(ref_rows, labels):
    printed = {l['section_id']: sorted({label_code(x) for x in l['labels'].split()}) for l in labels}
    cites = defaultdict(Counter)
    for r in ref_rows:
        if r['subsection_check'] not in ('found', 'not_found'):
            continue
        lbl = re.match(r'\((\d{1,2}[a-z]?)\)', r['target_subsection']).group(1)
        k = key(r['resolved_to'])
        cites[volume_of(k)][(k, label_code(lbl))] += 1
    files, tot = {}, [0, 0, 0, 0]
    for vol, _ in VOLUMES:
        cs = sorted(cites[vol].items())
        secs = sorted({k for (k, _), _ in cs})
        pr = [(k, printed.get(unkey(k), [])) for k in secs]
        have = dict(pr)
        miss = [(k, lbl, n) for (k, lbl), n in cs if have[k] and lbl not in have[k]]
        files[f'MadisonLaw/Subsections/{vol}.lean'] = '\n'.join([
            HEADER.format(note='references.md'), 'import MadisonLaw.Drafting.Basic\n',
            'set_option maxRecDepth 16384\nset_option maxHeartbeats 0\n',
            f'namespace MadisonLaw.Subsections.{vol}\n', 'open MadisonLaw.Drafting\n',
            chunked('printed', 'List (Nat × List Nat)', [f'({k}, {lean_list(l)})' for k, l in pr], per=3),
            chunked('cited', 'List (Nat × Nat × Nat)', [f'({k}, {l}, {n})' for (k, l), n in cs], per=6),
            f'theorem missing_checked : missingSubsections printed cited = '
            f'{lean_list(f"({k}, {l}, {n})" for k, l, n in miss)} := by decide\n',
            f'end MadisonLaw.Subsections.{vol}\n'])
        tot[0] += len(cs)
        tot[1] += sum(n for _, n in cs)
        tot[2] += len(miss)
        tot[3] += sum(n for _, _, n in miss)
    vols = [v for v, _ in VOLUMES]
    files['MadisonLaw/Subsections.lean'] = '\n'.join(
        [HEADER.format(note='references.md')] + [f'import MadisonLaw.Subsections.{v}' for v in vols] + [''])
    return files, dict(zip(['distinct_checked', 'citations_checked', 'distinct_missing', 'missing_citations'], tot))


def titles(title_rows, sections):
    heads = {key(x['section_id']) for x in sections}
    status = {key(x['section_id']): x['status'] for x in sections}
    rngs = member_index(sections)
    by_vol = defaultdict(Counter)
    for r in title_rows:
        k = key(r['target_section'])
        v = volume_of(k)
        if v:
            by_vol[v][k] += 1
    files, tot = {}, [0] * 6
    for vol, _ in VOLUMES:
        ts = sorted(by_vol[vol].items())
        res = {k: resolve_section(unkey(k), heads, status, rngs)[0] for k, _ in ts}
        dang = [(k, c) for k, c in ts if res[k] == 'dangling']
        stale = [(k, c) for k, c in ts if res[k] == 'stale']
        expect = f'⟨{len(ts)}, {sum(c for _, c in ts)}, {pairs(dang)}, {pairs(stale)}⟩'
        tot[0] += len(ts); tot[1] += sum(c for _, c in ts); tot[2] += len(dang); tot[3] += sum(c for _, c in dang)
        tot[4] += len(stale); tot[5] += sum(c for _, c in stale)
        files[f'MadisonLaw/Titles/{vol}.lean'] = '\n'.join([
            HEADER.format(note='catalogue.md'), f'import MadisonLaw.Inventory.{vol}',
            'import MadisonLaw.References.Basic\n', 'set_option maxRecDepth 16384\nset_option maxHeartbeats 0\n',
            f'namespace MadisonLaw.Titles.{vol}\n', 'open MadisonLaw.References MadisonLaw.Inventory\n',
            f'def index : Index := Index.ofChapters Inventory.{vol}.chapters\n',
            '/-- (section key, number of passed, codified ordinances whose title names it). -/',
            chunked('targets', 'List (Nat × Nat)', [f'({k}, {c})' for k, c in ts], per=6),
            'def result : Audit := audit index targets\n',
            '/-- Title targets with no printed heading (dangling) or a repealed/reserved one (stale). -/',
            f'theorem result_checked : result = {expect} := by decide\n',
            f'end MadisonLaw.Titles.{vol}\n'])
    vols = [v for v, _ in VOLUMES]
    files['MadisonLaw/Titles.lean'] = '\n'.join(
        [HEADER.format(note='catalogue.md')] + [f'import MadisonLaw.Titles.{v}' for v in vols] + [''])
    return files, dict(zip(['distinct_targets', 'title_citations', 'dangling_targets', 'dangling_citations',
                            'stale_targets', 'stale_citations'], tot))
