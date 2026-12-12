"""Stages 1-2: ingest and sanitise (blueprint §5). Runs at upload time; the result is what gets stored."""

from __future__ import annotations

import hashlib
import io
import time
import warnings
from dataclasses import dataclass, field

from PIL import Image, ImageOps

from app.core.config import get_settings
from app.core.errors import AppError
from app.pipeline.imaging import dhash, encode

FORMATS = {"JPEG": "image/jpeg", "PNG": "image/png", "WEBP": "image/webp"}


@dataclass
class Ingested:
    data: bytes  # sanitised bytes: oriented, metadata stripped, RGB, long edge ≤ model_long_edge
    mime_type: str
    width: int
    height: int
    sha256: str
    phash: str
    original: dict = field(
        default_factory=dict
    )  # format, bytes, width, height, had_exif — never EXIF contents
    timings: dict = field(default_factory=dict)


def ingest(raw: bytes) -> Ingested:
    s = get_settings()
    t0 = time.perf_counter()
    if len(raw) > s.max_upload_mb * 1024 * 1024:
        raise AppError("IMAGE_TOO_LARGE", f"Images must be {s.max_upload_mb} MB or smaller.", 413)
    if not raw:
        raise AppError("EMPTY_FILE", "The file is empty.", 400)

    # Decompression-bomb guard: Pillow raises above this many pixels (warns above half of it).
    Image.MAX_IMAGE_PIXELS = s.max_pixels
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            img = Image.open(io.BytesIO(raw))  # type sniffed from magic bytes, not the extension or MIME
            fmt = img.format
            if fmt not in FORMATS:
                raise AppError("UNSUPPORTED_TYPE", "Only JPEG, PNG and WEBP images are supported.", 415)
            if img.width * img.height > s.max_pixels:
                raise AppError("TOO_MANY_PIXELS", "The image has more than 40 megapixels.", 413)
            if getattr(img, "n_frames", 1) > 1:
                img.seek(0)  # animated WEBP/PNG: first frame only
            img.load()
    except AppError:
        raise
    except (Image.DecompressionBombError, Image.DecompressionBombWarning):
        raise AppError("TOO_MANY_PIXELS", "The image has more than 40 megapixels.", 413) from None
    except Exception:  # noqa: BLE001 — anything Pillow cannot decode is rejected
        raise AppError("DECODE_FAILED", "The file could not be read as an image.", 415) from None
    t1 = time.perf_counter()

    had_exif = bool(img.getexif()) or "exif" in img.info or "xmp" in img.info
    original = {
        "format": fmt.lower(),
        "bytes": len(raw),
        "width": img.width,
        "height": img.height,
        "had_exif": had_exif,
    }

    # Stage 2: orient, strip all metadata (a fresh image carries none), RGB, downscale.
    img = ImageOps.exif_transpose(img)
    if img.mode in ("RGBA", "LA", "P"):
        rgba = img.convert("RGBA")
        bg = Image.new("RGB", rgba.size, (255, 255, 255))
        bg.paste(rgba, mask=rgba.getchannel("A"))
        img = bg
    else:
        img = img.convert("RGB")
    clean = Image.new("RGB", img.size)
    clean.paste(img)
    long_edge = max(clean.size)
    if long_edge > s.model_long_edge:
        scale = s.model_long_edge / long_edge
        clean = clean.resize(
            (round(clean.width * scale), round(clean.height * scale)), Image.Resampling.LANCZOS
        )
    out_fmt = "JPEG" if fmt == "JPEG" else "PNG"
    data = encode(clean, out_fmt)
    t2 = time.perf_counter()

    return Ingested(
        data=data,
        mime_type=FORMATS[out_fmt],
        width=clean.width,
        height=clean.height,
        sha256=hashlib.sha256(data).hexdigest(),
        phash=dhash(clean),
        original=original,
        timings={"ingest_ms": round((t1 - t0) * 1000), "sanitise_ms": round((t2 - t1) * 1000)},
    )
