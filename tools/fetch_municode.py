#!/usr/bin/env python3
"""Rebuild the gitignored Municode cache from the publication PDF.

This script deliberately does NOT download anything. Municode's API refuses
scripted clients (Cloudflare challenge, HTTP 403), and the CivicPlus Terms of
Use (ss. 7, 8, 14) restrict automated access. See NOTICE.md.

To rebuild:
  1. Open https://library.municode.com/wi/madison/codes/code_of_ordinances in a
     browser, click "Download publication PDF", and accept the terms yourself.
  2. Run: python3 tools/fetch_municode.py /path/to/Madison,\\ WI\\ Code\\ of\\ Ordinances.pdf

The script copies the PDF into data/raw/municode/, records its SHA-256 and the
retrieval date, and extracts the text of every page with pypdf. If the bytes
differ from the frozen edition, it stops unless --accept-new-edition is given:
a new edition must be reviewed (see the README).
"""
import argparse
import datetime
import hashlib
import json
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / 'data/raw/municode'
FROZEN_SHA256 = 'dc0fc341d00416be7df57438506db3c9743cf96b07edfe43c9bfdcc4b2818643'
PDF_NAME = 'madison-mgo-rev27-publication.pdf'


def extract(pdf_path, out_path):
    import pypdf  # pinned in requirements.txt
    reader = pypdf.PdfReader(str(pdf_path))
    with open(out_path, 'w') as f:
        for i, page in enumerate(reader.pages):
            f.write(json.dumps({'page': i + 1, 'text': page.extract_text()}) + '\n')
    return len(reader.pages)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('pdf', type=Path, nargs='?', default=RAW / PDF_NAME)
    ap.add_argument('--accept-new-edition', action='store_true')
    ap.add_argument('--retrieved', default=datetime.date.today().isoformat())
    args = ap.parse_args()
    blob = args.pdf.read_bytes()
    digest = hashlib.sha256(blob).hexdigest()
    if digest != FROZEN_SHA256 and not args.accept_new_edition:
        raise SystemExit(f'SHA-256 {digest} is not the frozen edition {FROZEN_SHA256}. '
                         'Review the new edition, then rerun with --accept-new-edition.')
    RAW.mkdir(parents=True, exist_ok=True)
    target = RAW / PDF_NAME
    if args.pdf.resolve() != target.resolve():
        shutil.copyfile(args.pdf, target)
    n = extract(target, RAW / 'pages.jsonl')
    (RAW / 'pages.sha256').write_text(hashlib.sha256((RAW / 'pages.jsonl').read_bytes()).hexdigest() + '\n')
    print(json.dumps({'pdf_sha256': digest, 'pages': n, 'retrieved': args.retrieved}))


if __name__ == '__main__':
    main()
