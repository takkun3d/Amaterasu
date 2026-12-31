# Copyright (c) 2014-2026 takkun (takkun3d). Released under the MIT License.
#
# Permission is hereby granted, free of charge, to any person obtaining a copy
# of this software and associated documentation files (the "Software"), to deal
# in the Software without restriction, including without limitation the rights
# to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
# copies of the Software, and to permit persons to whom the Software is
# furnished to do so, subject to the following conditions:
#
# The above copyright notice and this permission notice shall be included in all
# copies or substantial portions of the Software.
#
# THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
# IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
# FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
# AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
# LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
# OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
# SOFTWARE.
"""Provides parametric spatial sampling utilities."""

from __future__ import annotations

from collections.abc import Callable
from itertools import pairwise

from maya.api import OpenMaya


def sample_arc_length(
    eval_point: Callable[[float], OpenMaya.MVector],
    t_min: float,
    t_max: float,
    divisions: int,
) -> tuple[list[OpenMaya.MVector], list[float]]:
    """Samples evenly spaced world positions along a 1D parametric path.

    Uses a dense world-space polyline lookup table so spacing remains uniform
    even when the source transform has non-uniform scale or shear.

    Args:
        eval_point (Callable[[float], OpenMaya.MVector]): Callback returning a
            world-space position for a parameter value.
        t_min (float): Start parameter value.
        t_max (float): End parameter value.
        divisions (int): Number of equal arc-length segments (minimum 1).

    Returns:
        tuple[list[OpenMaya.MVector], list[float]]: Tuple of (world positions,
            sampled parameters) of length divisions + 1.
    """
    span: float = t_max - t_min
    if abs(span) <= 1e-6 or divisions < 1:
        return [], []

    lut_steps: int = max(divisions * 16, 256)
    lut_params: list[float] = [
        t_min + (span * (float(i) / float(lut_steps)))
        for i in range(lut_steps + 1)
    ]
    lut_points: list[OpenMaya.MVector] = [eval_point(t) for t in lut_params]

    cum_lengths: list[float] = [0.0]
    for prev_pt, next_pt in pairwise(lut_points):
        cum_lengths.append(cum_lengths[-1] + (next_pt - prev_pt).length())

    total_length: float = cum_lengths[-1]
    if total_length <= 1e-6:
        return [], []

    positions: list[OpenMaya.MVector] = [lut_points[0]]
    params: list[float] = [t_min]
    seg_idx: int = 0

    for step in range(1, divisions):
        target_len: float = total_length * (float(step) / float(divisions))
        while seg_idx < lut_steps - 1 and cum_lengths[seg_idx + 1] < target_len:
            seg_idx += 1

        seg_start: float = cum_lengths[seg_idx]
        seg_len: float = cum_lengths[seg_idx + 1] - seg_start
        ratio: float = (
            (target_len - seg_start) / seg_len if seg_len > 1e-9 else 0.0
        )
        t: float = lut_params[seg_idx] + (
            (lut_params[seg_idx + 1] - lut_params[seg_idx]) * ratio
        )
        positions.append(eval_point(t))
        params.append(t)

    positions.append(lut_points[-1])
    params.append(t_max)
    return positions, params
