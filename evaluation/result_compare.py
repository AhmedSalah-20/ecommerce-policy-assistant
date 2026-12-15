"""Compare SQL result sets: numeric tolerance, order-insensitive unless the gold query has ORDER BY,
and tolerant of column order (a question rarely fixes it)."""

from __future__ import annotations

import math
from typing import Any, Sequence


def _close(a: Any, b: Any) -> bool:
    if a is None or b is None:
        return a is b
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        if isinstance(a, int) and isinstance(b, int):
            return a == b
        return math.isclose(a, b, rel_tol=1e-6, abs_tol=0.011)  # floats: rounding differences only
    return str(a).strip().lower() == str(b).strip().lower()


def _key(row: Sequence[Any]) -> tuple:
    return tuple(sorted(str(round(v, 1)) if isinstance(v, float) else str(v).lower() for v in row))


def _rows_equal(a: Sequence[Any], b: Sequence[Any]) -> bool:
    if len(a) != len(b):
        return False
    if all(_close(x, y) for x, y in zip(a, b)):
        return True
    # column-order tolerant: match values greedily
    remaining = list(b)
    for x in a:
        for i, y in enumerate(remaining):
            if _close(x, y):
                del remaining[i]
                break
        else:
            return False
    return True


def results_match(generated: Sequence[Sequence[Any]], gold: Sequence[Sequence[Any]], ordered: bool) -> bool:
    if len(generated) != len(gold):
        return False
    gen, ref = list(generated), list(gold)
    if not ordered:
        gen.sort(key=_key)
        ref.sort(key=_key)
    return all(_rows_equal(g, r) for g, r in zip(gen, ref))
