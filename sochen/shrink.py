"""מכווץ את מודל התמלול פעם אחת, בהתקנה: 1.6 ג'יגה יורדים ל-0.8.

המנוע יודע לכווץ בעצמו בכל טעינה, אבל אז הוא מחזיק את שתי הגרסאות בזיכרון יחד. במחשב עם 8 ג'יגה זה ההבדל בין עובד לתקוע.
החישוב זהה לזה של CTranslate2: לכל שורה במטריצה סולם משלה, והערכים מעוגלים ל-8 סיביות.
"""

from __future__ import annotations

import math
import struct
from pathlib import Path
from typing import BinaryIO

import numpy as np

_TYPES = {0: np.float32, 1: np.int8, 2: np.int16, 3: np.int32, 4: np.float16}
_INT8 = 1


def _text(f: BinaryIO) -> str:
    size, = struct.unpack("<H", f.read(2))
    return f.read(size)[:-1].decode()


def _name(f: BinaryIO, name: str) -> None:
    raw = name.encode() + b"\0"
    f.write(struct.pack("<H", len(raw)) + raw)


def _header(f: BinaryIO, name: str, shape: tuple[int, ...], kind: int, size: int) -> None:
    _name(f, name)
    f.write(struct.pack("<B", len(shape)) + b"".join(struct.pack("<I", n) for n in shape) + struct.pack("<BI", kind, size))


def _quantize(f: BinaryIO, out: BinaryIO, name: str, shape: tuple[int, ...], kind: int) -> None:
    # The vocabulary matrix alone has over 60 million elements. Each row is
    # independent, so keep only a block of weights and one scale per row.
    rows, cols = shape
    _header(out, name, shape, _INT8, rows * cols)
    scales = np.empty(rows, dtype=np.float32)
    for start in range(0, rows, 512):
        scale = scales[start:start + 512]
        count = len(scale) * cols
        weights = np.frombuffer(f.read(count * np.dtype(_TYPES[kind]).itemsize), _TYPES[kind])
        block = weights.reshape(len(scale), cols).astype(np.float32)
        top = np.abs(block).max(axis=1)
        scale.fill(1)
        np.divide(127.0, top, out=scale, where=top > 0)
        block *= scale[:, None]
        np.rint(block, out=block)
        out.write(block.astype(np.int8).tobytes())
    _header(out, name + "_scale", scales.shape, 0, scales.nbytes)
    out.write(scales.tobytes())


def shrink(source: Path, target: Path) -> None:
    """כותב ל-``target`` גרסה מכווצת. קובץ שכבר מכווץ מועתק כמו שהוא."""
    part = target.with_name(target.name + ".part")
    with source.open("rb") as f, part.open("wb") as out:
        version, = struct.unpack("<I", f.read(4))
        if version != 6:
            raise ValueError(f"גרסה לא מוכרת של קובץ מודל: {version}")
        spec = _text(f)
        revision, count = struct.unpack("<II", f.read(8))
        out.write(struct.pack("<I", version))
        _name(out, spec)
        out.write(struct.pack("<I", revision))
        where, written, small = out.tell(), 0, set()
        out.write(struct.pack("<I", 0))
        for _ in range(count):
            name = _text(f)
            rank, = struct.unpack("<B", f.read(1))
            shape = struct.unpack(f"<{rank}I", f.read(4 * rank))
            kind, size = struct.unpack("<BI", f.read(5))
            if size != math.prod(shape) * np.dtype(_TYPES[kind]).itemsize:
                raise ValueError(f"Invalid tensor size for {name}")
            if kind in (0, 4) and rank == 2 and name.endswith("/weight"):
                _quantize(f, out, name, shape, kind)
                written += 2
                small.add(name)
            else:
                _header(out, name, shape, kind, size)
                while size:
                    data = f.read(min(size, 1024 * 1024))
                    if not data:
                        raise ValueError(f"Truncated tensor {name}")
                    out.write(data)
                    size -= len(data)
                written += 1
        same = [(_text(f), _text(f)) for _ in range(struct.unpack("<I", f.read(4))[0])]      # כינויים: שמות נוספים לאותן מטריצות
        same += [(f"{a}_scale", f"{b}_scale") for a, b in same if b in small]
        out.write(struct.pack("<I", len(same)))
        for name in (x for pair in same for x in pair):
            _name(out, name)
        out.seek(where)
        out.write(struct.pack("<I", written))
    part.replace(target)
