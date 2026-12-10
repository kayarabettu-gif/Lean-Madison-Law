"""Catch broken relative links, modules omitted from lake build, and README numbers
that do not come from results/ or a Lean theorem."""
import json
import re
from pathlib import Path
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parents[1]


def test_local_document_links_resolve():
    missing = []
    for doc in [*ROOT.glob('*.md'), *(ROOT / 'notes').glob('*.md')]:
        for link in re.findall(r'\[[^\]\n]*\]\(([^\s)]+)\)', doc.read_text(encoding='utf-8')):
            dest = urlsplit(link)
            if dest.scheme or not dest.path or dest.netloc:
                continue
            if not (doc.parent / unquote(dest.path)).exists():
                missing.append((doc.name, link))
    assert missing == []


def test_all_subject_modules_are_built():
    subjects = {'MadisonLaw.' + p.stem for p in (ROOT / 'MadisonLaw').glob('*.lean')}
    imports = set(re.findall(r'^import (MadisonLaw\.[\w.]+)$', (ROOT / 'MadisonLaw.lean').read_text(), re.M))
    assert subjects == imports


def numbers_in(obj, out):
    if isinstance(obj, bool):
        return out
    if isinstance(obj, (int, float)):
        out.add(int(obj))
    elif isinstance(obj, dict):
        for v in obj.values():
            numbers_in(v, out)
    elif isinstance(obj, list):
        for v in obj:
            numbers_in(v, out)
    return out


def allowed_numbers():
    nums = set()
    for p in (ROOT / 'results').glob('*.json'):
        numbers_in(json.loads(p.read_text()), nums)
    numbers_in(json.loads((ROOT / 'data/deepdives.json').read_text()), nums)
    for p in (ROOT / 'MadisonLaw').rglob('*.lean'):
        for line in p.read_text(encoding='utf-8').splitlines():
            if line.lstrip().startswith(('theorem', 'def', '/--', '--', ' ')) or 'theorem' in line:
                nums.update(int(n.replace(',', '')) for n in re.findall(r'(?<![\w.])\d[\d,]*(?![\w.])', line)
                            if n.replace(',', '').isdigit())
    return nums


def test_every_bold_number_in_readme_is_backed():
    """Every number set in bold in README.md must appear in results/*.json,
    data/deepdives.json or a Lean file (theorem statement or definition)."""
    readme = (ROOT / 'README.md').read_text(encoding='utf-8')
    bold = re.findall(r'\*\*([^*]+)\*\*', readme)
    claimed = set()
    for b in bold:
        # Identifiers are not figures: section numbers ("2.37(6)(c)") and enactment
        # numbers ("RES-07-01056", "ORD-07-00146").
        b = re.sub(r'(?:[A-Z]{2,}-)?\d+(?:[.-]\d+)+(?:\([^)]*\))*', ' ', b)
        for n in re.findall(r'(?<![\w.$])(\d{1,3}(?:,\d{3})+|\d+)(?![\w.%])', b):
            claimed.add(int(n.replace(',', '')))
    unbacked = sorted(claimed - allowed_numbers())
    assert claimed and unbacked == []
