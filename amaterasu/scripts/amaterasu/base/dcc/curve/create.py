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
"""Provides functions for creating and replacing NURBS curve nodes in Maya.

This module includes utilities to generate single or multi-shape curves from
`CurveData` presets, replace existing curve shapes, and build specialized
spherical guides.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from maya import cmds

from amaterasu.base import dcc
from amaterasu.base.dcc.curve.preset import CurveData


def _is_periodic_wrapped(points: list[list[float]], degree: int) -> bool:
    """Checks whether periodic CV coordinates already wrap the first degree CVs.

    Args:
        points (list[list[float]]): Control vertex coordinates.
        degree (int): Curve degree.

    Returns:
        bool: True if the trailing degree points match the leading degree
            points within tolerance.
    """
    if len(points) <= degree:
        return False

    for idx in range(degree):
        start_pt: list[float] = points[idx]
        end_pt: list[float] = points[len(points) - degree + idx]
        if (
            abs(start_pt[0] - end_pt[0]) > 1e-4
            or abs(start_pt[1] - end_pt[1]) > 1e-4
            or abs(start_pt[2] - end_pt[2]) > 1e-4
        ):
            return False

    return True


def create_curve(
    name: str,
    parent: str | None,
    curves_data: list[CurveData],
) -> str:
    """Creates a single transform node containing multiple NURBS curve shapes.

    Iterates over the provided `CurveData` list, generating a NURBS curve for
    each entry, and parents all generated shapes under a single transform node.
    Supports both legacy `periodic` booleans and Maya NURBS `form` values.

    Args:
        name (str): The desired name for the main transform node.
        parent (str | None): The name of the parent node. If None, the node
            will be created at the scene root.
        curves_data (list[CurveData]): A list of dictionaries containing
            curve creation parameters (degree, points, knots, periodic/form).

    Returns:
        str: The name of the created main transform node.
    """
    main_ctrl: str = cmds.createNode("transform", name=name, skipSelect=True)
    if parent:
        main_ctrl = cmds.parent(main_ctrl, parent)[0]

    for data in curves_data:
        degree: int = int(data.get("degree", 1))
        points: list[list[float]] = list(data.get("points", []))
        if not points:
            continue

        knots: Sequence[float] | None = data.get("knots")
        form: int | None = data.get("form")
        is_periodic: bool = (
            form == 2 if form is not None else bool(data.get("periodic", False))
        )

        kwargs: dict[str, Any] = {
            "degree": degree,
            "point": points,
        }

        if is_periodic:
            if not _is_periodic_wrapped(points, degree):
                points = points + points[:degree]
                kwargs["point"] = points

            kwargs["periodic"] = True
            kwargs["knot"] = (
                list(knots)
                if knots is not None
                else list(range(-degree + 1, len(points)))
            )
        elif knots is not None:
            kwargs["knot"] = list(knots)

        tmp_crv: str = cmds.curve(**kwargs)
        shapes: list[str] = (
            cmds.listRelatives(tmp_crv, shapes=True, fullPath=True) or []
        )
        for shape in shapes:
            new_shape: str = cmds.rename(shape, f"{name}Shape")
            cmds.parent(new_shape, main_ctrl, shape=True, relative=True)

        cmds.delete(tmp_crv)

    return main_ctrl


def replace_shapes(
    target: str,
    curves_data: list[CurveData],
    radius: float = 1.0,
) -> bool:
    """Replaces NURBS curve shapes on a transform while preserving display info.

    Preserves line width and shape-level drawing override color from the first
    existing NURBS curve shape when present.

    Args:
        target (str): Target transform node name or DAG path.
        curves_data (list[CurveData]): Serialized NURBS curve definitions.
        radius (float, optional): Uniform scale factor applied to the new CVs.
            Defaults to 1.0.

    Returns:
        bool: True if shapes were replaced, False otherwise.
    """
    if not curves_data or not cmds.objExists(target):
        return False

    target_long: str = cmds.ls(target, long=True)[0]
    old_shapes: list[str] = (
        cmds.listRelatives(
            target_long,
            shapes=True,
            noIntermediate=True,
            fullPath=True,
            type="nurbsCurve",
        )
        or []
    )

    line_width: float | None = None
    override_enabled: bool = False
    override_rgb: bool = False
    color_index: int = 0
    color_rgb: tuple[float, float, float] | None = None

    if old_shapes:
        first_shape: str = old_shapes[0]
        if cmds.objExists(f"{first_shape}.lineWidth"):
            line_width = float(cmds.getAttr(f"{first_shape}.lineWidth"))

        override_enabled = bool(cmds.getAttr(f"{first_shape}.overrideEnabled"))
        if override_enabled:
            override_rgb = bool(
                cmds.getAttr(f"{first_shape}.overrideRGBColors")
            )
            if override_rgb:
                raw_rgb: list[tuple[float, float, float]] = cmds.getAttr(
                    f"{first_shape}.overrideColorRGB"
                )
                color_rgb = raw_rgb[0]
            else:
                color_index = int(cmds.getAttr(f"{first_shape}.overrideColor"))

    temp_ctrl: str = create_curve("__amaterasu_temp_ctrl#", None, curves_data)
    temp_shapes: list[str] = (
        cmds.listRelatives(
            temp_ctrl, shapes=True, fullPath=True, type="nurbsCurve"
        )
        or []
    )
    if not temp_shapes:
        cmds.delete(temp_ctrl)
        return False

    if radius != 1.0:
        for shape in temp_shapes:
            cmds.scale(
                radius,
                radius,
                radius,
                f"{shape}.cv[*]",
                pivot=(0.0, 0.0, 0.0),
                objectSpace=True,
                relative=True,
            )

    if old_shapes:
        cmds.delete(old_shapes)

    dcc.shape.combine(target_long, [temp_ctrl])
    dcc.node.normalize_shape_name(target_long)

    new_shapes: list[str] = (
        cmds.listRelatives(
            target_long,
            shapes=True,
            noIntermediate=True,
            fullPath=True,
            type="nurbsCurve",
        )
        or []
    )
    for shape in new_shapes:
        if line_width is not None and cmds.objExists(f"{shape}.lineWidth"):
            cmds.setAttr(f"{shape}.lineWidth", line_width)

        if override_enabled:
            cmds.setAttr(f"{shape}.overrideEnabled", True)
            cmds.setAttr(f"{shape}.overrideRGBColors", override_rgb)
            if override_rgb and color_rgb is not None:
                cmds.setAttr(
                    f"{shape}.overrideColorRGB", *color_rgb, type="double3"
                )
            else:
                cmds.setAttr(f"{shape}.overrideColor", color_index)

    return True


def create_spherical_grid(
    base_name: str,
    parent: str,
    axis: int = 0,
    radius: float = 9999.0,
    division: int = 16,
    line_color: list[float] | None = None,
    line_width: float = 1.0,
) -> str:
    """Creates a spherical vanishing point guide oriented along an axis.

    Generates a series of intersecting circular curves to form a spherical
    grid representing perspective vanishing lines.

    Args:
        base_name (str): The base prefix for the generated curve nodes.
        parent (str): The name of the parent group node to attach the guide.
        axis (int, optional): The axis index determining the orientation
            (0 for X/Horizontal, 1 for Y/Vertical, 2 for Z/Depth).
            Defaults to 0.
        radius (float, optional): The radius of the generated guide curves.
            Defaults to 9999.0.
        division (int, optional): The number of line divisions (circles) to
            generate across the sphere. Defaults to 16.
        line_color (list[float] | None, optional): RGB color array for the
            viewport display. If None, defaults to purple [0.65, 0.2, 1.0].
            Defaults to None.
        line_width (float, optional): The line width for the primary axis
            curve. Defaults to 1.0.

    Returns:
        str: The name of the combined transform node containing all spherical
            shapes.
    """
    if line_color is None:
        line_color = [0.65, 0.2, 1.0]

    step: float = 180.0 / division
    axis_name: tuple[str, str, str] = ("Horizontal", "Vertical", "Depth")
    normal: tuple[tuple[float, float, float], ...] = (
        (0.0, 0.0, 1.0),
        (1.0, 0.0, 0.0),
        (0.0, 1.0, 0.0),
    )
    rotate_mask: tuple[tuple[float, float, float], ...] = (
        (1.0, 0.0, 0.0),
        (0.0, 1.0, 0.0),
        (0.0, 0.0, 1.0),
    )
    curves: list[str] = []
    for i in range(division):
        angle: float = step * i
        curve: str = cmds.circle(
            name=f"{base_name}{axis_name[axis]}{i}_C_crv",
            radius=radius,
            normal=normal[axis],
            sections=64,
            degree=3,
            constructionHistory=False,
        )[0]  # type: ignore
        rotate: tuple[float, float, float] = (
            angle * rotate_mask[axis][0],
            angle * rotate_mask[axis][1],
            angle * rotate_mask[axis][2],
        )
        cmds.setAttr(f"{curve}.rotate", *rotate, type="double3")
        dcc.attribute.lock([curve], translate=True, rotate=True, scale=True)

        curve = cmds.parent(curve, parent)[0]
        dcc.attribute.unlock([curve], translate=True, rotate=True, scale=True)
        cmds.makeIdentity(
            curve, apply=True, translate=True, rotate=True, scale=True
        )

        if i == 0:
            cmds.setAttr(f"{curve}.lineWidth", line_width)

        dcc.node.set_drawing_rgb_color(rgb=line_color, nodes=[curve])
        curves.append(curve)

    dcc.shape.combine(curves[0], curves[1:])
    dcc.attribute.lock_and_hide([curves[0]], translate=True, scale=True)

    curves[0] = cmds.rename(curves[0], f"{base_name}{axis_name[axis]}_C_crv")
    return curves[0]
