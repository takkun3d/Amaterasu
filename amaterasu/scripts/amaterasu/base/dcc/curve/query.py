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
"""Provides query and evaluation utilities for NURBS curves in Maya."""

from __future__ import annotations

from maya import cmds
from maya.api import OpenMaya


def resolve_curves(nodes: list[str]) -> list[str]:
    """Resolves unique non-intermediate NURBS curve shape paths from nodes.

    Args:
        nodes (list[str]): Selected node names or DAG paths.

    Returns:
        list[str]: Unique full DAG paths of NURBS curve shapes.
    """
    if not nodes:
        return []

    curves: list[str] = []
    seen: set[str] = set()

    for node in cmds.ls(*nodes, long=True) or []:
        if cmds.nodeType(node) == "nurbsCurve":
            if (
                not cmds.getAttr(f"{node}.intermediateObject")
                and node not in seen
            ):
                seen.add(node)
                curves.append(node)
            continue

        shapes: list[str] = (
            cmds.listRelatives(
                node,
                shapes=True,
                noIntermediate=True,
                fullPath=True,
                type="nurbsCurve",
            )
            or []
        )
        for shape in shapes:
            if shape not in seen:
                seen.add(shape)
                curves.append(shape)

    return curves


def normal_at_param(
    curve_fn: OpenMaya.MFnNurbsCurve,
    param: float,
) -> OpenMaya.MVector:
    """Returns the curve normal at a parameter with a safe fallback.

    Args:
        curve_fn (OpenMaya.MFnNurbsCurve): Target NURBS curve function set.
        param (float): Parameter value along the curve.

    Returns:
        OpenMaya.MVector: Curve normal vector, or world Y if curvature is zero.
    """
    try:
        normal: OpenMaya.MVector = curve_fn.normal(
            param, OpenMaya.MSpace.kWorld
        )
        if normal.length() >= 1e-6:
            return normal.normal()  # type: ignore
    except RuntimeError:
        pass

    return OpenMaya.MVector(0.0, 1.0, 0.0)


def initial_up_vector(
    curve_fn: OpenMaya.MFnNurbsCurve,
    params: list[float],
    aim_vec: OpenMaya.MVector,
) -> OpenMaya.MVector:
    """Finds a stable initial up vector for orienting a chain along a curve.

    Prefers the first non-collinear curve normal along the sampled parameters,
    falling back to world Y (or world X if nearly vertical).

    Args:
        curve_fn (OpenMaya.MFnNurbsCurve): Target NURBS curve function set.
        params (list[float]): Sampled parameter values along the curve.
        aim_vec (OpenMaya.MVector): Unit aim direction of the first segment.

    Returns:
        OpenMaya.MVector: World-space reference up vector.
    """
    for param in params:
        try:
            normal: OpenMaya.MVector = curve_fn.normal(
                param, OpenMaya.MSpace.kWorld
            )
        except RuntimeError:
            continue
        if (
            normal.length() >= 1e-6
            and (aim_vec ^ normal.normal()).length() >= 1e-3
        ):
            return normal.normal()  # type: ignore

    world_y: OpenMaya.MVector = OpenMaya.MVector(0.0, 1.0, 0.0)
    if (aim_vec ^ world_y).length() >= 1e-3:
        return world_y

    return OpenMaya.MVector(1.0, 0.0, 0.0)
