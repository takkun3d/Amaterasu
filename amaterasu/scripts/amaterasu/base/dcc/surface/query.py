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
"""Provides query and evaluation utilities for NURBS surfaces in Maya."""

from __future__ import annotations

import re
from itertools import pairwise
from typing import Any

from amaterasu.base.dcc.node.dag import to_dag_path, to_shape_dag_path
from amaterasu.base.dcc.space.matrix import transform_normal
from maya.api import OpenMaya

_ISOPARM_PATTERN: re.Pattern[str] = re.compile(
    r"^(u|v)\[([^\]]+)\](?:\[([^\]]+)\])?$"
)


def parse_range_midpoint(token: str) -> float:
    """Parses a numeric value or colon-delimited range into its midpoint.

    Args:
        token (str): Numeric string or range (e.g., "0.5" or "0.0:1.0").

    Returns:
        float: The parsed value or range midpoint.
    """
    if ":" in token:
        start_str: str
        end_str: str
        start_str, end_str = token.split(":", 1)
        return (float(start_str) + float(end_str)) * 0.5

    return float(token)


def span_ranges(
    knots: Any,
    domain: tuple[float, float],
) -> list[tuple[float, float]]:
    """Extracts non-zero-length parameter spans within a NURBS knot domain.

    Args:
        knots (Any): Knot sequence from knotsInU() or knotsInV().
        domain (tuple[float, float]): (min_param, max_param) knot domain.

    Returns:
        list[tuple[float, float]]: Ordered (start, end) parameter spans.
    """
    min_k: float
    max_k: float
    min_k, max_k = domain
    return [
        (float(k0), float(k1))
        for k0, k1 in pairwise(knots)
        if k1 - k0 > 1e-6 and k0 >= min_k - 1e-6 and k1 <= max_k + 1e-6
    ]


def frame_at_param(
    surface_fn: OpenMaya.MFnNurbsSurface,
    inv_world: OpenMaya.MMatrix,
    u: float,
    v: float,
    prefer_v_tangent: bool = False,
) -> tuple[OpenMaya.MVector, OpenMaya.MVector, OpenMaya.MVector]:
    """Evaluates world position, normal, and tangent on a NURBS surface.

    Args:
        surface_fn (OpenMaya.MFnNurbsSurface): Target NURBS surface function
            set.
        inv_world (OpenMaya.MMatrix): Inverse world matrix of the shape.
        u (float): U parameter value.
        v (float): V parameter value.
        prefer_v_tangent (bool, optional): If True, prefers the V tangent over
            the U tangent for the secondary axis. Defaults to False.

    Returns:
        tuple[OpenMaya.MVector, OpenMaya.MVector, OpenMaya.MVector]:
            (position, normal, tangent) vectors in world space.
    """
    pt: OpenMaya.MPoint = surface_fn.getPointAtParam(
        u, v, OpenMaya.MSpace.kWorld
    )
    pos: OpenMaya.MVector = OpenMaya.MVector(pt)

    tan_u: OpenMaya.MVector
    tan_v: OpenMaya.MVector
    try:
        tan_u, tan_v = surface_fn.tangents(u, v, OpenMaya.MSpace.kWorld)

    except RuntimeError:
        tan_u = OpenMaya.MVector(1.0, 0.0, 0.0)
        tan_v = OpenMaya.MVector(0.0, 0.0, 1.0)

    normal: OpenMaya.MVector = OpenMaya.MVector(0.0, 0.0, 0.0)
    try:
        normal_obj: OpenMaya.MVector = surface_fn.normal(
            u, v, OpenMaya.MSpace.kObject
        )
        normal = transform_normal(normal_obj, inv_world)

    except RuntimeError:
        pass

    if normal.length() < 1e-6:
        cross_norm: OpenMaya.MVector = tan_u ^ tan_v
        normal = (
            cross_norm.normal()
            if cross_norm.length() >= 1e-6
            else OpenMaya.MVector(0.0, 1.0, 0.0)
        )
    else:
        normal = normal.normal()

    first_tan: OpenMaya.MVector
    second_tan: OpenMaya.MVector
    first_tan, second_tan = (
        (tan_v, tan_u) if prefer_v_tangent else (tan_u, tan_v)
    )

    if first_tan.length() >= 1e-6:
        tangent: OpenMaya.MVector = first_tan.normal()

    elif second_tan.length() >= 1e-6:
        tangent = second_tan.normal()

    else:
        tangent = OpenMaya.MVector(0.0, 1.0, 0.0)

    return pos, normal, tangent


def parse_isoparm(
    item: str,
) -> tuple[OpenMaya.MDagPath, bool, float, float, float] | None:
    """Parses a NURBS surface isoparm component string.

    Args:
        item (str): Component path string (e.g., "nurbsPlane1.u[0.5]").

    Returns:
        tuple[OpenMaya.MDagPath, bool, float, float, float] | None: Tuple of
            (surface_dag_path, is_u_fixed, fixed_param, range_start,
            range_end), or None if item is not a valid NURBS surface isoparm.
    """
    if "." not in item:
        return None

    node_name: str
    comp_part: str
    node_name, comp_part = item.split(".", 1)
    match: re.Match[str] | None = _ISOPARM_PATTERN.match(comp_part)
    if match is None:
        return None

    try:
        dag_path: OpenMaya.MDagPath = to_shape_dag_path(to_dag_path(node_name))

    except RuntimeError:
        return None

    if not dag_path.node().hasFn(OpenMaya.MFn.kNurbsSurface):
        return None

    kind: str | None
    arg1: str | Any
    arg2: str | Any
    kind, arg1, arg2 = match.groups()

    surface_fn: OpenMaya.MFnNurbsSurface = OpenMaya.MFnNurbsSurface(dag_path)
    is_u_fixed: bool = kind == "u"
    fixed_domain: tuple[float, float] = (
        surface_fn.knotDomainInU if is_u_fixed else surface_fn.knotDomainInV
    )
    var_domain: tuple[float, float] = (
        surface_fn.knotDomainInV if is_u_fixed else surface_fn.knotDomainInU
    )

    fixed_param: float = max(
        fixed_domain[0],
        min(parse_range_midpoint(arg1), fixed_domain[1]),
    )

    range_start: float
    range_end: float
    if arg2 in (None, "*"):
        range_start, range_end = var_domain

    elif ":" in arg2:
        start_str: str | Any
        end_str: str | Any
        start_str, end_str = arg2.split(":", 1)
        range_start = max(var_domain[0], min(float(start_str), var_domain[1]))
        range_end = max(var_domain[0], min(float(end_str), var_domain[1]))

    else:
        return None

    if abs(range_end - range_start) <= 1e-6:
        return None

    return dag_path, is_u_fixed, fixed_param, range_start, range_end
