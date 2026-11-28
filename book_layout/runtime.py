"""Portable content identities and operator-selected edition aliases."""
import base64
from decimal import Decimal
import hashlib
import json
import os
from pathlib import Path

_EDITION_ALIASES = {
    'KOTO': 'book:NDL:1116200',
    'SHINTO': 'book:NDL:1116191',
    'PLATE_CATALOGUE': 'book:NDL:plates',
    'FOLIO_CATALOGUE': 'book:NDL:folios',
    'ENGLISH_EDITION': 'book:EnglishReference:english',
    'PARALLEL_EDITION': 'book:translation:parallel',
}


def edition_id(role):
    """A corpus deployment may bind each public role to its own edition key."""
    return os.environ.get('BOOK_LAYOUT_' + role, _EDITION_ALIASES[role])

def canonical(value):
    """Encode a receipt deterministically across the file and PostgreSQL interfaces."""
    def encode(item):
        if isinstance(item, (bytes, memoryview)):
            return {"$bytes": base64.b64encode(bytes(item)).decode("ascii")}
        if isinstance(item, Decimal):
            if item == item.to_integral_value() and -(2**63) <= item < 2**63:
                return int(item)
            return float(item)
        raise TypeError(type(item).__name__)
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"),
                      allow_nan=False, default=encode).encode("utf-8")

def digest(value):
    return hashlib.sha256(canonical(value)).hexdigest()

def file_hash(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()

def Jsonb(value):
    """Construct a driver value only when a PostgreSQL caller requests it."""
    from psycopg.types.json import Jsonb as DriverJsonb
    return DriverJsonb(value)

def box_iou(first, second):
    """Intersection area divided by the union of two positive-area rectangles."""
    def area(rect):
        return (rect[2] - rect[0]) * (rect[3] - rect[1])
    width = max(0, min(first[2], second[2]) - max(first[0], second[0]))
    height = max(0, min(first[3], second[3]) - max(first[1], second[1]))
    shared = width * height
    return shared / (area(first) + area(second) - shared)

def printed_number(value):
    """Parse decimal digits or Japanese decimal and tens notation in a printed folio."""
    if not value:
        return Decimal(0)
    if value[0].isdigit():
        return Decimal(value)
    digits = {ch: str(i) for i,ch in enumerate('〇一二三四五六七八九')}
    digits['零'] = '0'
    try:
        if '十' in value:
            tens, units = value.split('十')
            return Decimal(int(digits[tens] if tens else '1') * 10 + int(digits[units] if units else '0'))
        return Decimal(''.join(digits[ch] for ch in value))
    except (KeyError, ValueError) as error:
        raise ValueError(f'Unsupported printed numeral {value!r}') from error
