"""Stage 5: what code computes exactly — palette (k-means), dimensions, background (blueprint §5)."""

from __future__ import annotations

from math import gcd

import numpy as np
from PIL import Image


def _kmeans(pixels: np.ndarray, k: int, iters: int = 12, seed: int = 7) -> tuple[np.ndarray, np.ndarray]:
    rng = np.random.default_rng(seed)
    # k-means++ initialisation, deterministic via the fixed seed
    centers = [pixels[rng.integers(len(pixels))]]
    for _ in range(1, k):
        d = np.min(((pixels[:, None, :] - np.array(centers)[None]) ** 2).sum(-1), axis=1)
        if d.sum() == 0:
            break
        centers.append(pixels[rng.choice(len(pixels), p=d / d.sum())])
    c = np.array(centers, dtype=np.float64)
    labels = np.zeros(len(pixels), dtype=np.int64)
    for _ in range(iters):
        dist = ((pixels[:, None, :] - c[None]) ** 2).sum(-1)
        labels = dist.argmin(1)
        new = np.array([pixels[labels == i].mean(0) if np.any(labels == i) else c[i] for i in range(len(c))])
        if np.allclose(new, c, atol=0.5):
            break
        c = new
    return c, labels


def palette(img: Image.Image, k: int = 6, min_share: float = 0.01) -> list[dict]:
    small = img.convert("RGB")
    small.thumbnail((160, 160), Image.Resampling.BOX)
    pixels = np.asarray(small, dtype=np.float64).reshape(-1, 3)
    centers, labels = _kmeans(pixels, k)
    counts = np.bincount(labels, minlength=len(centers)).astype(np.float64)
    shares = counts / counts.sum()
    merged: dict[str, float] = {}
    for center, share in zip(centers, shares):
        if share < min_share:
            continue
        hexv = "#{:02X}{:02X}{:02X}".format(*(int(round(v)) for v in np.clip(center, 0, 255)))
        merged[hexv] = merged.get(hexv, 0) + float(share)
    total = sum(merged.values()) or 1.0
    out = [{"hex": h, "share": round(s / total, 3)} for h, s in merged.items()]
    return sorted(out, key=lambda p: -p["share"])


def image_facts(img: Image.Image, original: dict) -> dict:
    w, h = img.size
    g = gcd(w, h) or 1
    border = np.concatenate(
        [np.asarray(img)[0], np.asarray(img)[-1], np.asarray(img)[:, 0], np.asarray(img)[:, -1]]
    ).astype(np.int64)
    bg = tuple(int(v) for v in np.median(border, axis=0))
    return {
        "width": w,
        "height": h,
        "aspect": f"{w // g}:{h // g}" if max(w // g, h // g) <= 64 else f"{w / h:.2f}:1",
        "background": "#{:02X}{:02X}{:02X}".format(*bg),
        "original_format": original.get("format"),
        "original_bytes": original.get("bytes"),
        "original_width": original.get("width"),
        "original_height": original.get("height"),
        "exif_stripped": True,
    }
