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
"""Provides CV transform and display editing utilities for NURBS curves."""

from __future__ import annotations

from maya import cmds

from amaterasu.base.dcc.curve.query import resolve_curves


def scale_cvs(node_name: str, factor: float) -> None:
    """Uniformly scales curve CVs around the transform's rotate pivot.

    Args:
        node_name (str): The controller transform node name or DAG path.
        factor (float): Uniform scale factor for curve CVs.
    """
    if factor == 1.0:
        return

    shapes: list[str] = resolve_curves([node_name])
    if not shapes:
        return

    pivot: list[float] = cmds.xform(
        node_name,
        query=True,
        worldSpace=True,
        rotatePivot=True,
    )  # type:ignore
    pivot_pos: tuple[float, float, float] = (pivot[0], pivot[1], pivot[2])
    for shape in shapes:
        cmds.scale(
            factor,
            factor,
            factor,
            f"{shape}.cv[*]",
            pivot=pivot_pos,
            objectSpace=True,
            relative=True,
        )


def rotate_cvs(
    node_name: str,
    rx: float,
    ry: float,
    rz: float,
) -> None:
    """Rotates curve CVs around the transform's rotate pivot.

    Args:
        node_name (str): The controller transform node name or DAG path.
        rx (float): Rotation angle around local X in degrees.
        ry (float): Rotation angle around local Y in degrees.
        rz (float): Rotation angle around local Z in degrees.
    """
    shapes: list[str] = resolve_curves([node_name])
    if not shapes:
        return

    pivot: list[float] = cmds.xform(
        node_name,
        query=True,
        worldSpace=True,
        rotatePivot=True,
    )  # type:ignore
    pivot_pos: tuple[float, float, float] = (pivot[0], pivot[1], pivot[2])
    for shape in shapes:
        cmds.rotate(
            rx,
            ry,
            rz,
            f"{shape}.cv[*]",
            pivot=pivot_pos,
            objectSpace=True,
            relative=True,
        )


def set_line_width(nodes: list[str], width: float) -> None:
    """Applies a viewport line width to NURBS curve shapes under nodes.

    Args:
        nodes (list[str]): Target transform or curve shape names.
        width (float): Viewport line width value to set.
    """
    shapes: list[str] = resolve_curves(nodes)
    for shape in shapes:
        if cmds.objExists(f"{shape}.lineWidth"):
            cmds.setAttr(f"{shape}.lineWidth", width)
