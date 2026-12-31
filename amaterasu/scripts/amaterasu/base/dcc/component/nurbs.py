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
"""Provides world-space frame sampling utilities for NURBS components."""

from __future__ import annotations

import re
from typing import Any

from amaterasu.base.dcc.component.types import ComponentSample
from amaterasu.base.dcc.curve.query import normal_at_param
from amaterasu.base.dcc.node.dag import to_dag_path, to_shape_dag_path
from amaterasu.base.dcc.surface.query import (
    frame_at_param,
    parse_range_midpoint,
    span_ranges,
)
from maya import cmds
from maya.api import OpenMaya

PARAM_COMP_PATTERN: re.Pattern[str] = re.compile(
    r"^(u|v|uv|sf|ep)\[([^\]]+)\](?:\[([^\]]+)\])?$"
)


def sample_curve_cvs(
    dag_path: OpenMaya.MDagPath,
    component: OpenMaya.MObject,
) -> list[ComponentSample]:
    """Samples positions and tangent/normal frames for NURBS curve CVs.

    Args:
        dag_path (OpenMaya.MDagPath): NURBS curve shape DAG path.
        component (OpenMaya.MObject): Curve CV component object.

    Returns:
        list[ComponentSample]: Sampled CV frames.
    """
    curve_fn: OpenMaya.MFnNurbsCurve = OpenMaya.MFnNurbsCurve(dag_path)
    samples: list[ComponentSample] = []

    it: OpenMaya.MItCurveCV = OpenMaya.MItCurveCV(dag_path, component)
    while not it.isDone():
        pt: OpenMaya.MPoint = it.position(OpenMaya.MSpace.kWorld)
        param: float
        _, param = curve_fn.closestPoint(pt, space=OpenMaya.MSpace.kWorld)
        tangent: OpenMaya.MVector = curve_fn.tangent(
            param, OpenMaya.MSpace.kWorld
        )
        if tangent.length() < 1e-6:
            tangent = OpenMaya.MVector(1.0, 0.0, 0.0)

        else:
            tangent = tangent.normal()

        normal: OpenMaya.MVector = normal_at_param(curve_fn, param)
        samples.append(
            ComponentSample(
                position=OpenMaya.MVector(pt),
                aim_vec=tangent,
                up_vec=normal,
                is_surface=False,
            )
        )
        it.next()

    return samples


def sample_surface_cvs(
    dag_path: OpenMaya.MDagPath,
    component: OpenMaya.MObject,
) -> list[ComponentSample]:
    """Samples positions and normal/tangent frames for NURBS surface CVs.

    Args:
        dag_path (OpenMaya.MDagPath): NURBS surface shape DAG path.
        component (OpenMaya.MObject): Surface CV component object.

    Returns:
        list[ComponentSample]: Sampled CV frames.
    """
    surface_fn: OpenMaya.MFnNurbsSurface = OpenMaya.MFnNurbsSurface(dag_path)
    inv_world: OpenMaya.MMatrix = dag_path.inclusiveMatrixInverse()
    samples: list[ComponentSample] = []

    it: OpenMaya.MItSurfaceCV = OpenMaya.MItSurfaceCV(dag_path, component)
    while not it.isDone():
        while not it.isRowDone():
            pt: OpenMaya.MPoint = it.position(OpenMaya.MSpace.kWorld)
            u: float
            v: float
            _, u, v = surface_fn.closestPoint(pt, space=OpenMaya.MSpace.kWorld)

            normal: OpenMaya.MVector
            tangent: OpenMaya.MVector
            _, normal, tangent = frame_at_param(surface_fn, inv_world, u, v)
            samples.append(
                ComponentSample(
                    position=OpenMaya.MVector(pt),
                    aim_vec=normal,
                    up_vec=tangent,
                    is_surface=True,
                )
            )
            it.next()

        it.nextRow()

    return samples


def sample_param_component(item: str) -> ComponentSample | None:
    """Samples parametric curve or NURBS surface components from a path string.

    Supports curve points (.u[]), edit points (.ep[]), surface points
    (.uv[][]), isoparms (.u[] / .v[]), and surface patches (.sf[][]).

    Args:
        item (str): Component path string (e.g., "nurbsPlane1.uv[0.5][0.5]").

    Returns:
        ComponentSample | None: Sampled frame, or None if unsupported.
    """
    node_name: str
    comp_part: str
    node_name, comp_part = item.split(".", 1)
    match: re.Match[str] | None = PARAM_COMP_PATTERN.match(comp_part)
    if match is None:
        return None

    kind: str | Any
    arg1: str | Any
    arg2: str | Any
    kind, arg1, arg2 = match.groups()
    try:
        dag_path: OpenMaya.MDagPath = to_shape_dag_path(to_dag_path(node_name))

    except RuntimeError:
        return None

    if dag_path.node().hasFn(OpenMaya.MFn.kNurbsCurve):
        curve_fn: OpenMaya.MFnNurbsCurve = OpenMaya.MFnNurbsCurve(dag_path)
        if kind == "u":
            param: float = parse_range_midpoint(arg1)
            pt: OpenMaya.MPoint = curve_fn.getPointAtParam(
                param, OpenMaya.MSpace.kWorld
            )
            pos: OpenMaya.MVector = OpenMaya.MVector(pt)

        elif kind == "ep":
            coords: list[float] = cmds.pointPosition(item, world=True)
            pt = OpenMaya.MPoint(coords[0], coords[1], coords[2])
            _, param = curve_fn.closestPoint(pt, space=OpenMaya.MSpace.kWorld)
            pos = OpenMaya.MVector(pt)

        else:
            return None

        tangent: OpenMaya.MVector = curve_fn.tangent(
            param, OpenMaya.MSpace.kWorld
        )
        if tangent.length() < 1e-6:
            tangent = OpenMaya.MVector(1.0, 0.0, 0.0)

        else:
            tangent = tangent.normal()

        return ComponentSample(
            position=pos,
            aim_vec=tangent,
            up_vec=normal_at_param(curve_fn, param),
            is_surface=False,
        )

    if dag_path.node().hasFn(OpenMaya.MFn.kNurbsSurface):
        surface_fn: OpenMaya.MFnNurbsSurface = OpenMaya.MFnNurbsSurface(
            dag_path
        )
        inv_world: OpenMaya.MMatrix = dag_path.inclusiveMatrixInverse()
        u_domain: tuple[float, float] = surface_fn.knotDomainInU
        v_domain: tuple[float, float] = surface_fn.knotDomainInV
        prefer_v: bool = False

        if kind == "uv" and arg2 is not None:
            u: float = parse_range_midpoint(arg1)
            v: float = parse_range_midpoint(arg2)

        elif kind == "u":
            u = parse_range_midpoint(arg1)
            v = (
                parse_range_midpoint(arg2)
                if arg2 is not None
                else (v_domain[0] + v_domain[1]) * 0.5
            )
            prefer_v = True

        elif kind == "v":
            v = parse_range_midpoint(arg1)
            u = (
                parse_range_midpoint(arg2)
                if arg2 is not None
                else (u_domain[0] + u_domain[1]) * 0.5
            )

        elif kind == "sf" and arg2 is not None:
            u_spans: list[tuple[float, float]] = span_ranges(
                surface_fn.knotsInU(), u_domain
            )
            v_spans: list[tuple[float, float]] = span_ranges(
                surface_fn.knotsInV(), v_domain
            )
            if not u_spans or not v_spans:
                return None
            u_idx: int = max(
                0, min(int(parse_range_midpoint(arg1)), len(u_spans) - 1)
            )
            v_idx: int = max(
                0, min(int(parse_range_midpoint(arg2)), len(v_spans) - 1)
            )
            u = (u_spans[u_idx][0] + u_spans[u_idx][1]) * 0.5
            v = (v_spans[v_idx][0] + v_spans[v_idx][1]) * 0.5

        else:
            return None

        normal: OpenMaya.MVector
        pos, normal, tangent = frame_at_param(
            surface_fn, inv_world, u, v, prefer_v_tangent=prefer_v
        )
        return ComponentSample(
            position=pos,
            aim_vec=normal,
            up_vec=tangent,
            is_surface=True,
        )

    return None
