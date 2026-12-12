"""Metric functions for the eval harness (blueprint §16). Pure functions, unit-tested."""

from __future__ import annotations

import re
import statistics
import unicodedata


def norm(text: str) -> str:
    text = unicodedata.normalize("NFKC", text).lower()
    return re.sub(r"\s+", " ", text).strip()


def levenshtein(a: str, b: str) -> int:
    if len(a) < len(b):
        a, b = b, a
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


def cer(hypothesis: str, reference: str) -> float:
    ref = norm(reference)
    if not ref:
        return 0.0
    return levenshtein(norm(hypothesis), ref) / len(ref)


def fit_distance(reference: str, hypothesis: str) -> int:
    """Edits to turn `reference` into the closest substring of `hypothesis` (free gaps at both ends)."""
    prev = [0] * (len(hypothesis) + 1)  # starting anywhere in the hypothesis costs nothing
    for i, ca in enumerate(reference, 1):
        cur = [i]
        for j, cb in enumerate(hypothesis, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return min(prev)  # ...and so does ending anywhere


def line_cer(reference_lines: list[str], readings: list[str]) -> float | None:
    """CER of the expected lines, each matched to the reading that fits it best.

    Order-free, and extra (correct) text the model read is not counted against it; spotting invented text
    is the hallucination audit's job, not this metric's.
    """
    refs = [norm(r) for r in reference_lines if norm(r)]
    if not refs:
        return None
    hyps = [norm(h) for h in readings if norm(h)] or [""]
    edits = sum(min(fit_distance(r, h) for h in hyps) for r in refs)
    return edits / sum(len(r) for r in refs)


def found(needle: str, haystack: list[str]) -> bool:
    n = norm(needle)
    return any(n in norm(h) or (len(norm(h)) > 2 and norm(h) in n) for h in haystack)


def recall(expected: list[str], labels: list[str]) -> float | None:
    if not expected:
        return None
    return sum(found(e, labels) for e in expected) / len(expected)


def chart_error(points: dict[str, float], expected: dict[str, float]) -> float | None:
    errs = []
    for k, v in expected.items():
        got = next((p for x, p in points.items() if norm(x) == norm(k)), None)
        errs.append(1.0 if got is None else abs(got - v) / abs(v) if v else abs(got))
    return statistics.fmean(errs) if errs else None


def iou(a: list[int], b: list[int]) -> float:
    y1, x1, y2, x2 = max(a[0], b[0]), max(a[1], b[1]), min(a[2], b[2]), min(a[3], b[3])
    inter = max(0, y2 - y1) * max(0, x2 - x1)
    union = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter
    return inter / union if union else 0.0


def percentile(values: list[float], p: float) -> float | None:
    if not values:
        return None
    v = sorted(values)
    k = (len(v) - 1) * p
    lo, hi = int(k), min(int(k) + 1, len(v) - 1)
    return v[lo] + (v[hi] - v[lo]) * (k - lo)


def mean(values: list[float | None]) -> float | None:
    vals = [v for v in values if v is not None]
    return statistics.fmean(vals) if vals else None
