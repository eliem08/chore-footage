"""Read duration, resolution and frame rate from an MP4 or MOV file, so contributors cannot misstate them.

Phones and cameras record MP4 (or QuickTime MOV, the same box format). This walks the file's boxes with seeks,
reading only the headers it needs, so a multi-gigabyte clip costs a few kilobytes of reading:
- duration: the video track's media header (mdhd), else the movie header (mvhd);
- resolution: the video track header (tkhd) width and height, labelled by the shorter side, so a portrait
  1080x1920 phone clip is 1080p;
- frame rate: frames in the track's time-to-sample table (stts) over its duration, rounded, so 29.97 reads as 30.

WebM, MKV and AVI are not read; `submit` then needs --seconds, --resolution and --fps given by hand.
"""

from __future__ import annotations

import os
import struct
from dataclasses import dataclass

CONTAINERS = {b"moov", b"trak", b"mdia", b"minf", b"stbl", b"edts"}
LABELS = ((2160, "4k"), (1080, "1080p"), (720, "720p"), (480, "480p"))


class VideoError(ValueError):
    pass


@dataclass
class VideoInfo:
    seconds: float
    width: int
    height: int
    fps: int
    fps_exact: float

    @property
    def resolution(self) -> str:
        short = min(self.width, self.height)
        for px, label in LABELS:
            if short >= px * 0.98:  # 1066-line "1080p" crops still count
                return label
        return "below-480p"


def _boxes(fh, start: int, end: int):
    pos = start
    while pos + 8 <= end:
        fh.seek(pos)
        head = fh.read(8)
        if len(head) < 8:
            return
        size, kind = struct.unpack(">I4s", head)
        hdr = 8
        if size == 1:
            ext = fh.read(8)
            if len(ext) < 8:
                return
            size, hdr = struct.unpack(">Q", ext)[0], 16
        elif size == 0:
            size = end - pos
        if size < hdr or pos + size > end:
            raise VideoError("the file is damaged or not a complete MP4/MOV")
        yield kind, pos + hdr, pos + size
        pos += size


def _read(fh, start: int, n: int) -> bytes:
    fh.seek(start)
    return fh.read(n)


def _track(fh, start: int, end: int, out: dict):
    for kind, b, e in _boxes(fh, start, end):
        if kind == b"tkhd":
            data = _read(fh, b, min(e - b, 100))
            off = 88 if data[0] == 1 else 76  # after the matrix; version 1 has 64-bit times
            if len(data) >= off + 8:
                w, h = struct.unpack(">II", data[off : off + 8])
                out["w"], out["h"] = w >> 16, h >> 16
        elif kind == b"mdhd":
            data = _read(fh, b, 32)
            if data[0] == 1:
                out["ts"], out["dur"] = struct.unpack(">IQ", data[20:32])
            else:
                out["ts"], out["dur"] = struct.unpack(">II", data[12:20])
        elif kind == b"hdlr":
            out.setdefault("handler", _read(fh, b + 8, 4))  # QuickTime adds a data hdlr inside minf: keep the first
        elif kind == b"stts":
            data = _read(fh, b, 8)
            count = struct.unpack(">I", data[4:8])[0]
            if count > 10_000_000:
                raise VideoError("the file is damaged (impossible frame table)")
            table = _read(fh, b + 8, count * 8)
            out["frames"] = sum(struct.unpack(">I", table[i : i + 4])[0] for i in range(0, len(table) - 7, 8))
        elif kind in CONTAINERS:
            _track(fh, b, e, out)


def probe(path: str) -> VideoInfo:
    size = os.path.getsize(path)
    with open(path, "rb") as fh:
        head = fh.read(12)
        if len(head) < 12 or head[4:8] not in (b"ftyp", b"moov", b"wide", b"mdat", b"free", b"skip"):
            raise VideoError("not an MP4 or MOV file (WebM, MKV and AVI are not read)")
        movie = None
        tracks = []
        for kind, b, e in _boxes(fh, 0, size):
            if kind == b"moov":
                for k2, b2, e2 in _boxes(fh, b, e):
                    if k2 == b"mvhd":
                        data = _read(fh, b2, 32)
                        movie = struct.unpack(">IQ", data[20:32]) if data[0] == 1 else struct.unpack(">II", data[12:20])
                    elif k2 == b"trak":
                        t: dict = {}
                        _track(fh, b2, e2, t)
                        tracks.append(t)
    video = [t for t in tracks if t.get("handler") == b"vide" and t.get("w")]
    if not video:
        raise VideoError("no video track found (or the recording was not finished and has no index)")
    v = max(video, key=lambda t: t["w"] * t["h"])
    if v.get("ts") and v.get("dur"):
        seconds = v["dur"] / v["ts"]
    elif movie and movie[0]:
        seconds = movie[1] / movie[0]
    else:
        raise VideoError("the file does not say how long it is")
    if seconds <= 0 or not v.get("frames"):
        raise VideoError("the video track has no frames")
    exact = v["frames"] / seconds
    return VideoInfo(round(seconds, 3), v["w"], v["h"], round(exact), round(exact, 3))
