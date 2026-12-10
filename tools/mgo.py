"""Shared parsing rules for the Madison General Ordinances publication PDF.

Every function here is pure: it takes text and returns data, so the rules can be
unit-tested without the (non-redistributable) PDF.
"""
import re
from decimal import Decimal

# Edition frozen by this project (see the README).
EDITION = {
    'label': 'Revision 27 (print/looseleaf), codified through ORD-26-00022, published May 15, 2026',
    'municode_version_id': '495762',
    'municode_version_date': '2026-07-10',
}
LIBRARY = 'https://library.municode.com/wi/madison/codes/code_of_ordinances'
FROZEN = f'{LIBRARY}/{EDITION["municode_version_id"]}'

# Chapter-level Municode node IDs, read from the Library's own table of contents.
# Chapter-level Municode node IDs for all 42 chapters.
CHAPTER_NODES = {
    1: 'COORMAWIVOICH1--10_CH1COEFORTHPU', 2: 'COORMAWIVOICH1--10_CH2STRUGOCOCO',
    3: 'COORMAWIVOICH1--10_CH3OFBOEMPURE', 4: 'COORMAWIVOICH1--10_CH4FI',
    5: 'COORMAWIVOICH1--10_CH5PODEPORE', 6: 'COORMAWIVOICH1--10_CH6FIDEFIRE',
    7: 'COORMAWIVOICH1--10_CH7PUHE', 8: 'COORMAWIVOICH1--10_CH8PUPR',
    9: 'COORMAWIVOICH1--10_CH9LIPE', 10: 'COORMAWIVOICH1--10_CH10STALSIGU',
    11: 'COORMAWIVOIICH11--19_CH11PUUT', 12: 'COORMAWIVOIICH11--19_CH12VECO',
    13: 'COORMAWIVOIICH11--19_CH13PUWASUSY', 14: 'COORMAWIVOIICH11--19_CH14PUWASH',
    15: 'COORMAWIVOIICH11--19_CH15ALDIWA', 16: 'COORMAWIVOIICH11--19_CH16GEPL',
    17: 'COORMAWIVOIICH11--19_CH17RATEELCO', 18: 'COORMAWIVOIICH11--19_CH18PLCO',
    19: 'COORMAWIVOIICH11--19_CH19ELCO', 20: 'COORMAWIVOIICH20--31_CH20IMFEOR',
    21: 'COORMAWIVOIICH20--31_CH21FLZOOR', 22: 'COORMAWIVOIICH20--31_CH22COPRWEME',
    23: 'COORMAWIVOIICH20--31_CH23OFAGPUPO', 24: 'COORMAWIVOIICH20--31_CH24OFAGPEQU',
    25: 'COORMAWIVOIICH20--31_CH25OFAGPUSA', 26: 'COORMAWIVOIICH20--31_CH26OFAGPUMODE',
    27: 'COORMAWIVOIICH20--31_CH27MIHOPRMACO', 28: 'COORMAWIVOIICH20--31_CH28ZOCOOR',
    29: 'COORMAWIVOIICH20--31_CH29BUCO', 30: 'COORMAWIVOIICH20--31_CH30HEVEAICOCO',
    31: 'COORMAWIVOIICH20--31_CH31SICOOR',
    32: 'COORMAWIVOIVCH32--45_CH32LATE', 33: 'COORMAWIVOIVCH32--45_CH33BOCOCO',
    34: 'COORMAWIVOIVCH32--45_CH34FIPRCO', 35: 'COORMAWIVOIVCH32--45_CH35THPUSESY',
    36: 'COORMAWIVOIVCH32--45_CH36VICATESEPR', 37: 'COORMAWIVOIVCH32--45_CH37THPUSTSYINERCO',
    38: 'COORMAWIVOIVCH32--45_CH38ALBERE', 39: 'COORMAWIVOIVCH32--45_CH39DECIRI',
    40: 'COORMAWIVOIVCH32--45_CH40COCO', 41: 'COORMAWIVOIVCH32--45_CH41HIPR',
    45: 'COORMAWIVOIVCH32--45_CH45RE',
}
VOLUME_IV_NODE = 'COORMAWIVOIVCH32--45'


def chapter_node(ch):
    return CHAPTER_NODES.get(ch, VOLUME_IV_NODE)


def chapter_url(ch):
    return f'{FROZEN}?nodeId={chapter_node(ch)}'


SEC = r'\d{1,2}\.\d{1,5}(?:\.\d{1,3})?'
DASH = r'\s*[-–—]\s*'
FOOTER = re.compile(r'^\s*(?:[0-9]{1,2}|[A-Z]{1,3})\s*-\s*\d+(?:\.\d+)?\s*(?:Rev\.\s*\d+,\s*\w+\s+\d{4})?\s*$')
CHAPTER_START = re.compile(r'^\s*CHAPTER\s+(\d{1,2})\s*$')
# Uppercase body heading: "28.001 TITLE." or "1.01 CONSTRUCTION OF ORDINANCES.  In the ...".
HEADING = re.compile(
    r'^\s*(?P<id>' + SEC + r')(?:' + DASH + r'(?P<end>' + SEC + r'))?\.?\s+'
    r'(?P<head>[A-Z0-9"“][^a-z]*?[A-Z0-9)\]"”])\s*\.(?=\s|$)(?P<rest>.*)$')
TOC_ENTRY = re.compile(
    r'^\s*(?P<id>' + SEC + r')(?:' + DASH + r'(?P<end>' + SEC + r'))?\.?\s+(?P<head>\S.*)$')


def norm(s):
    return re.sub(r'[^A-Z0-9]+', ' ', s.upper()).strip()


def sec_key(sid):
    """Order section numbers within a chapter the way the code inserts them (decimal)."""
    parts = sid.split('.')
    return (int(parts[0]), Decimal('0.' + parts[1]), tuple(int(p) for p in parts[2:]))


def in_range(sid, lo, hi):
    if sid.split('.')[0] != lo.split('.')[0]:
        return False
    return sec_key(lo) <= sec_key(sid) <= sec_key(hi)


def classify(heading, note):
    """in_force | repealed | reserved. A reserved heading that carries a repeal note
    ("R. by", "Rep. by", "Repealed") is a repealed section kept as a heading."""
    h = heading.upper()
    if 'RESERVED' in h or h.startswith('REPEALED'):
        if re.search(r'\b(R\.|Rep\.|Repealed|repealed)\s', note or '') or 'REPEALED' in h:
            return 'repealed'
        return 'reserved'
    return 'in_force'


def strip_furniture(lines, chapter_title):
    """Remove page footers ("1 - 8Rev. 27, May 2026") and running headers
    ("1.08(3) CONSTRUCTION AND EFFECT ...") from one page's lines."""
    out = []
    title = norm(chapter_title) if chapter_title else None
    for ln in lines:
        if FOOTER.match(ln):
            continue
        if title and is_running_header(ln, title):
            continue
        out.append(ln)
    return out


RUN_HEAD = re.compile(r'^\s*(' + SEC + r')((?:\([^)\s]*\))*)\s*(?P<text>[A-Z][^a-z.]*?)\s*$')
RUN_HEAD_REV = re.compile(r'^\s*(?P<text>[A-Z][^a-z.]*?)\s*(' + SEC + r')((?:\([^)\s]*\))*)\s*$')


def is_running_header(ln, title):
    """"28.005 ZONING CODE", "1.08(3)CONSTRUCTION AND ...", "VEHICLE CODE 12.78": a
    section locator plus a short form of the chapter title, with no final period."""
    for rx in (RUN_HEAD, RUN_HEAD_REV):
        m = rx.match(ln)
        if m:
            t = norm(m.group('text'))
            if t and len(t) >= 4 and (title.startswith(t) or t.startswith(title)):
                return True
    return False


def note_of(text):
    """The trailing parenthesised history note of a TOC entry or heading, if any."""
    m = re.search(r'\(((?:Cr|Am|R|Rep|Renum|R/ReCr|Rec|Repealed|Created|Amended)[^()]*(?:\([^()]*\)[^()]*)*)\)\s*$', text)
    return m.group(1) if m else ''
