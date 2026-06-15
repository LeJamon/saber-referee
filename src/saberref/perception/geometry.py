"""2D geometry helpers for the perception layer. Pure Python (math only)."""

from __future__ import annotations

import math

Vec2 = tuple[float, float]


def sub(a: Vec2, b: Vec2) -> Vec2:
    return (a[0] - b[0], a[1] - b[1])


def dot(a: Vec2, b: Vec2) -> float:
    return a[0] * b[0] + a[1] * b[1]


def norm(a: Vec2) -> float:
    return math.hypot(a[0], a[1])


def dist(a: Vec2, b: Vec2) -> float:
    return math.hypot(a[0] - b[0], a[1] - b[1])


def midpoint(a: Vec2, b: Vec2) -> Vec2:
    return ((a[0] + b[0]) / 2.0, (a[1] + b[1]) / 2.0)


def unit(a: Vec2) -> Vec2:
    n = norm(a)
    return (a[0] / n, a[1] / n) if n else (0.0, 0.0)


def angle_between(a: Vec2, b: Vec2) -> float:
    """Unsigned angle between two vectors, in radians (pi if either is zero)."""
    na, nb = norm(a), norm(b)
    if na == 0 or nb == 0:
        return math.pi
    cos = max(-1.0, min(1.0, dot(a, b) / (na * nb)))
    return math.acos(cos)


def angle_at(a: Vec2, vertex: Vec2, c: Vec2) -> float | None:
    """Interior angle a-vertex-c in degrees, or None if degenerate."""
    u, v = sub(a, vertex), sub(c, vertex)
    nu, nv = norm(u), norm(v)
    if nu == 0 or nv == 0:
        return None
    cos = max(-1.0, min(1.0, dot(u, v) / (nu * nv)))
    return math.degrees(math.acos(cos))


def segments_intersect(p1: Vec2, p2: Vec2, q1: Vec2, q2: Vec2) -> Vec2 | None:
    """Intersection point of segments p1p2 and q1q2, or None if they don't cross."""
    r = sub(p2, p1)
    s = sub(q2, q1)
    denom = r[0] * s[1] - r[1] * s[0]
    if denom == 0:
        return None  # parallel or collinear
    qp = sub(q1, p1)
    t = (qp[0] * s[1] - qp[1] * s[0]) / denom
    u = (qp[0] * r[1] - qp[1] * r[0]) / denom
    if 0.0 <= t <= 1.0 and 0.0 <= u <= 1.0:
        return (p1[0] + t * r[0], p1[1] + t * r[1])
    return None
