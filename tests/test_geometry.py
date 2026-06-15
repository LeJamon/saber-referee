"""Unit tests for the perception geometry helpers."""

from __future__ import annotations

import math

from saberref.perception import geometry as g


def test_angle_straight():
    assert g.angle_at((0, 0), (1, 0), (2, 0)) == 180.0


def test_angle_right():
    assert math.isclose(g.angle_at((0, 1), (0, 0), (1, 0)), 90.0)


def test_angle_degenerate():
    assert g.angle_at((0, 0), (0, 0), (1, 0)) is None


def test_segments_cross():
    p = g.segments_intersect((0, 0), (2, 2), (0, 2), (2, 0))
    assert p is not None and math.isclose(p[0], 1.0) and math.isclose(p[1], 1.0)


def test_segments_parallel():
    assert g.segments_intersect((0, 0), (2, 0), (0, 1), (2, 1)) is None


def test_segments_no_overlap():
    assert g.segments_intersect((0, 0), (1, 0), (2, 2), (2, 3)) is None
