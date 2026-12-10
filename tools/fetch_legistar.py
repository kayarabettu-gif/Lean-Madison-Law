#!/usr/bin/env python3
"""Fetch Madison's ordinance matters from the public Legistar Web API and build
data/catalogue.csv.

  python3 tools/fetch_legistar.py                 # matters only (a few requests)
  python3 tools/fetch_legistar.py --relations     # plus /matters/{id}/relations, cached
  python3 tools/fetch_legistar.py --offline       # rebuild data/catalogue.csv from cache

Requests are spaced at least 1.1 s apart and every response is cached in
data/raw/legistar/ (gitignored) with its SHA-256 in manifest.json, so each URL is
fetched once. Only catalogue fields are requested ($select): the API's free-text
fields can hold staff names and e-mail addresses, which this project does not keep.
"""
import argparse
import csv
import hashlib
import io
import json
import time
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / 'data/raw/legistar'
BASE = 'https://webapi.legistar.com/v1/madison/'
TYPES = ['Ordinance', 'Charter Ordinance']
SELECT = ('MatterId,MatterFile,MatterName,MatterTitle,MatterTypeName,MatterStatusName,'
          'MatterIntroDate,MatterAgendaDate,MatterPassedDate,MatterEnactmentDate,'
          'MatterEnactmentNumber,MatterLastModifiedUtc')
FIELDS = ['matter_id', 'file_number', 'type', 'enactment_number', 'title', 'intro_date',
          'passed_date', 'enactment_date', 'status', 'relations_fetched', 'relations']
UA = 'lean-madison-law research audit (non-commercial; throttled)'
_last = [0.0]


def get(path, params, cache_name):
    target = RAW / cache_name
    if target.exists():
        return json.loads(target.read_text())
    wait = 1.1 - (time.time() - _last[0])
    if wait > 0:
        time.sleep(wait)
    url = BASE + path + '?' + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={'User-Agent': UA, 'Accept': 'application/json'})
    for attempt in range(4):
        try:
            with urllib.request.urlopen(req, timeout=90) as r:
                blob = r.read()
            break
        except Exception:
            if attempt == 3:
                raise
            time.sleep(5 * (attempt + 1))
    _last[0] = time.time()
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(blob)
    man = RAW / 'manifest.json'
    m = json.loads(man.read_text()) if man.exists() else {}
    m[cache_name] = {'url': url, 'sha256': hashlib.sha256(blob).hexdigest(),
                     'retrieved_utc': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())}
    man.write_text(json.dumps(m, indent=1, sort_keys=True))
    return json.loads(blob)


def matters():
    out = []
    for t in TYPES:
        skip = 0
        while True:
            page = get('matters', {'$filter': f"MatterTypeName eq '{t}'", '$select': SELECT,
                                   '$orderby': 'MatterId', '$top': 1000, '$skip': skip},
                       f'matters-{t.replace(" ", "_")}-{skip:05d}.json')
            out += page
            if len(page) < 1000:
                break
            skip += 1000
    return out


def relations(mid):
    return get(f'matters/{mid}/relations', {'$select': 'MatterRelationMatterId'},
               f'relations/{mid}.json')


def day(s):
    return (s or '')[:10]


def build_csv(ms, rel):
    rows = []
    for m in sorted(ms, key=lambda m: m['MatterId']):
        r = rel.get(m['MatterId'])
        rows.append({'matter_id': m['MatterId'], 'file_number': m['MatterFile'] or '',
                     'type': m['MatterTypeName'], 'enactment_number': (m['MatterEnactmentNumber'] or '').strip(),
                     'title': ' '.join((m['MatterTitle'] or m['MatterName'] or '').split()),
                     'intro_date': day(m['MatterIntroDate']), 'passed_date': day(m['MatterPassedDate']),
                     'enactment_date': day(m['MatterEnactmentDate']), 'status': m['MatterStatusName'] or '',
                     'relations_fetched': int(r is not None),
                     'relations': '' if r is None else ';'.join(str(x['MatterRelationMatterId']) for x in r)})
    f = io.StringIO(newline='')
    w = csv.DictWriter(f, fieldnames=FIELDS, lineterminator='\n')
    w.writeheader()
    w.writerows(rows)
    return f.getvalue(), rows


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--relations', action='store_true')
    ap.add_argument('--offline', action='store_true')
    args = ap.parse_args()
    if args.offline:
        ms = []
        for p in sorted(RAW.glob('matters-*.json')):
            ms += json.loads(p.read_text())
    else:
        ms = matters()
    rel = {}
    for i, m in enumerate(sorted(ms, key=lambda m: m['MatterId'])):
        p = RAW / f'relations/{m["MatterId"]}.json'
        if p.exists():
            rel[m['MatterId']] = json.loads(p.read_text())
        elif args.relations and not args.offline:
            rel[m['MatterId']] = relations(m['MatterId'])
            if i % 200 == 0:
                print(f'relations {i}/{len(ms)}', flush=True)
    text, rows = build_csv(ms, rel)
    (ROOT / 'data/catalogue.csv').write_text(text)
    # Relation targets that are not ordinances (resolutions, reports, ...): fetch
    # their type and dates once, so links can be dated. Written to data/related-matters.csv.
    ids = {m['MatterId'] for m in ms}
    targets = sorted({x['MatterRelationMatterId'] for r in rel.values() for x in r} - ids)
    out = []
    for t in targets:
        p = RAW / f'related/{t}.json'
        if p.exists() or not args.offline:
            d = get('matters', {'$filter': f'MatterId eq {t}', '$select': SELECT}, f'related/{t}.json')
            out += d
    f = io.StringIO(newline='')
    w = csv.DictWriter(f, fieldnames=['matter_id', 'type', 'enactment_number', 'title', 'intro_date',
                                      'passed_date', 'status'], lineterminator='\n')
    w.writeheader()
    for m in sorted(out, key=lambda m: m['MatterId']):
        w.writerow({'matter_id': m['MatterId'], 'type': m['MatterTypeName'],
                    'enactment_number': (m['MatterEnactmentNumber'] or '').strip(),
                    'title': ' '.join((m['MatterTitle'] or '').split())[:200],
                    'intro_date': day(m['MatterIntroDate']), 'passed_date': day(m['MatterPassedDate']),
                    'status': m['MatterStatusName'] or ''})
    (ROOT / 'data/related-matters.csv').write_text(f.getvalue())
    print(f'{len(targets)} related non-ordinance matters, {len(out)} found')
    print(f'{len(rows)} matters, {sum(1 for r in rows if r["enactment_number"])} with enactment numbers, '
          f'relations cached for {len(rel)}')


if __name__ == '__main__':
    main()
