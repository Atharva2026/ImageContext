"""Pure image helpers used by several stages: perceptual hash, crops, simple segmentation."""

from __future__ import annotations

import io
from collections import deque

import numpy as np
from PIL import Image


def open_rgb(data: bytes) -> Image.Image:
    img = Image.open(io.BytesIO(data))
    img.load()
    return img.convert("RGB")


def dhash(img: Image.Image, size: int = 8) -> str:
    """64-bit difference hash: near-identical images differ by a few bits."""
    small = np.asarray(img.convert("L").resize((size + 1, size), Image.Resampling.LANCZOS), dtype=np.int16)
    bits = (small[:, 1:] > small[:, :-1]).flatten()
    return f"{int(''.join('1' if b else '0' for b in bits), 2):016x}"


def hamming(a: str, b: str) -> int:
    return bin(int(a, 16) ^ int(b, 16)).count("1")


def encode(img: Image.Image, fmt: str = "PNG", quality: int = 92) -> bytes:
    buf = io.BytesIO()
    if fmt == "JPEG":
        img.save(buf, "JPEG", quality=quality, optimize=True)
    else:
        img.save(buf, fmt, optimize=True)
    return buf.getvalue()


def crop_box(img: Image.Image, box: list[int], pad: float = 0.25, min_side: int = 384) -> Image.Image:
    """Crop a 0-1000 [ymin,xmin,ymax,xmax] box with padding, then upscale so the short side ≥ min_side."""
    w, h = img.size
    ymin, xmin, ymax, xmax = box
    bw, bh = (xmax - xmin) / 1000 * w, (ymax - ymin) / 1000 * h
    left = max(0, int(xmin / 1000 * w - bw * pad))
    top = max(0, int(ymin / 1000 * h - bh * pad))
    right = min(w, int(xmax / 1000 * w + bw * pad) + 1)
    bottom = min(h, int(ymax / 1000 * h + bh * pad) + 1)
    crop = img.crop((left, top, max(right, left + 1), max(bottom, top + 1)))
    short = min(crop.size)
    if short < min_side:
        scale = min(4.0, min_side / max(1, short))
        crop = crop.resize((int(crop.width * scale), int(crop.height * scale)), Image.Resampling.LANCZOS)
    return crop


def segment_regions(img: Image.Image, max_regions: int = 8) -> list[list[int]]:
    """Very rough foreground blobs vs. the dominant background, as 0-1000 boxes (largest first).
    Only used by the offline fake provider so that keyless dev runs still get boxes that line up."""
    grid_w = 120
    grid_h = max(8, round(img.height / img.width * grid_w))
    arr = np.asarray(img.resize((grid_w, grid_h), Image.Resampling.BOX), dtype=np.int16)
    quant = (arr // 24).reshape(-1, 3)
    keys, counts = np.unique(quant, axis=0, return_counts=True)
    bg = (keys[counts.argmax()] * 24 + 12).astype(np.int16)
    mask = np.abs(arr - bg).sum(axis=2) > 60
    for _ in range(2):  # dilate so words merge into blocks
        m = mask.copy()
        m[1:, :] |= mask[:-1, :]
        m[:-1, :] |= mask[1:, :]
        m[:, 1:] |= mask[:, :-1]
        m[:, :-1] |= mask[:, 1:]
        mask = m
    seen = np.zeros_like(mask)
    boxes: list[tuple[int, list[int]]] = []
    for y in range(grid_h):
        for x in range(grid_w):
            if not mask[y, x] or seen[y, x]:
                continue
            q = deque([(y, x)])
            seen[y, x] = True
            ys, xs, area = [y, y], [x, x], 0
            while q:
                cy, cx = q.popleft()
                area += 1
                ys[0], ys[1] = min(ys[0], cy), max(ys[1], cy)
                xs[0], xs[1] = min(xs[0], cx), max(xs[1], cx)
                for ny, nx in ((cy + 1, cx), (cy - 1, cx), (cy, cx + 1), (cy, cx - 1)):
                    if 0 <= ny < grid_h and 0 <= nx < grid_w and mask[ny, nx] and not seen[ny, nx]:
                        seen[ny, nx] = True
                        q.append((ny, nx))
            box_area = (ys[1] - ys[0] + 1) * (xs[1] - xs[0] + 1)
            if area < grid_w * grid_h * 0.004 or box_area > grid_w * grid_h * 0.9:
                continue
            boxes.append(
                (
                    area,
                    [
                        round(ys[0] / grid_h * 1000),
                        round(xs[0] / grid_w * 1000),
                        round((ys[1] + 1) / grid_h * 1000),
                        round((xs[1] + 1) / grid_w * 1000),
                    ],
                )
            )
    boxes.sort(key=lambda t: -t[0])
    return [b for _, b in boxes[:max_regions]]
