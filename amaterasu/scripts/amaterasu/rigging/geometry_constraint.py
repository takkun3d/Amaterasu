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
"""Creates a follicle-based geometry constraint rig."""

from __future__ import annotations

from enum import IntEnum

from maya import cmds

from amaterasu.base import dcc, utils

__product__: str = "Geometry Constraint"
__version__: str = "1.20"
_logger: utils.Logger = utils.get_logger(__product__)

SUPPORTED_SHAPE_TYPES: tuple[str, ...] = ("mesh", "nurbsSurface")


class ConstraintMode(IntEnum):
    """Constraint types supported by the geometry constraint rig."""

    PARENT = 1
    POINT = 2


# TODO: Consider moving to amaterasu.base (e.g., dcc.node).
def get_short_name(node: str) -> str:
    """Extracts the short node name without DAG paths or namespaces.

    Args:
        node (str): The full or partial node name.

    Returns:
        str: The short node name without namespaces.
    """
    return node.split("|")[-1].split(":")[-1]


# TODO: Consider moving to amaterasu.base (e.g., dcc.node).
def get_geometry_shape(geometry: str) -> tuple[str, str] | None:
    """Retrieves the first non-intermediate supported shape node.

    Args:
        geometry (str): The transform node name of the target geometry.

    Returns:
        tuple[str, str] | None: A tuple of (shape_name, shape_type), or None
            if no supported shape is found.
    """
    shapes: list[str] = (
        cmds.listRelatives(
            geometry, shapes=True, path=True, noIntermediate=True
        )
        or []
    )
    if not shapes:
        _logger.error(
            f"Failed to get a shape node from the target geometry: {geometry}"
        )
        return None

    shape: str = shapes[0]
    shape_type: str = cmds.objectType(shape)  # type: ignore
    if shape_type not in SUPPORTED_SHAPE_TYPES:
        _logger.error(
            f"Unsupported geometry type '{shape_type}'. "
            "Select a mesh or NURBS surface."
        )
        return None

    return shape, shape_type


# TODO: Consider moving to amaterasu.base (e.g., dcc.rig).
def create_follicle(
    name: str,
    geometry: str,
    geo_shape: str,
    shape_type: str,
    u_param: float,
    v_param: float,
) -> tuple[str, str]:
    """Creates and connects a follicle node attached to a geometry.

    Args:
        name (str): The base name for the follicle nodes.
        geometry (str): The transform node of the target geometry.
        geo_shape (str): The shape node of the target geometry.
        shape_type (str): The Maya node type ("mesh" or "nurbsSurface").
        u_param (float): Normalized U parameter in the range [0.0, 1.0].
        v_param (float): Normalized V parameter in the range [0.0, 1.0].

    Returns:
        tuple[str, str]: A tuple of (follicle_transform, follicle_shape).
    """
    follicle_transform: str = cmds.createNode(
        "transform", name=f"{name}_follicle"
    )
    cmds.setAttr(f"{follicle_transform}.visibility", False)

    follicle_shape: str = cmds.createNode(
        "follicle",
        name=f"{name}_follicleShape",
        parent=follicle_transform,
    )
    cmds.setAttr(f"{follicle_shape}.parameterU", u_param)
    cmds.setAttr(f"{follicle_shape}.parameterV", v_param)

    if shape_type == "mesh":
        cmds.connectAttr(f"{geo_shape}.outMesh", f"{follicle_shape}.inputMesh")
    else:
        cmds.connectAttr(f"{geo_shape}.local", f"{follicle_shape}.inputSurface")

    cmds.connectAttr(
        f"{geometry}.worldMatrix[0]", f"{follicle_shape}.inputWorldMatrix"
    )
    cmds.connectAttr(
        f"{follicle_shape}.outTranslate", f"{follicle_transform}.translate"
    )
    cmds.connectAttr(
        f"{follicle_shape}.outRotate", f"{follicle_transform}.rotate"
    )
    return follicle_transform, follicle_shape


def apply(
    geometry: str,
    markers: list[str],
    parent: str = "geometryConstraint_grp",
    mode: int = ConstraintMode.PARENT,
) -> bool:
    """Creates a follicle-based geometry constraint rig for marker nodes.

    Args:
        geometry (str): The transform node of the target geometry (mesh or
            NURBS surface).
        markers (list[str]): Transform nodes to constrain to the geometry.
        parent (str, optional): Group node name to parent created follicles
            under. Defaults to "geometryConstraint_grp".
        mode (int, optional): Constraint mode (1: parentConstraint,
            2: pointConstraint). Defaults to ConstraintMode.PARENT.

    Returns:
        bool: True if the rig was created successfully, False otherwise.
    """
    if not markers:
        _logger.error("No marker nodes specified.")
        return False

    if mode not in (ConstraintMode.PARENT, ConstraintMode.POINT):
        _logger.error(f"Unsupported constraint mode: {mode}")
        return False

    shape_info: tuple[str, str] | None = get_geometry_shape(geometry)
    if shape_info is None:
        return False

    geo_shape: str = shape_info[0]
    shape_type: str = shape_info[1]

    if parent and not cmds.objExists(parent):
        parent = cmds.createNode("transform", name=parent)

    min_u: float = 0.0
    min_v: float = 0.0
    max_u: float = 1.0
    max_v: float = 1.0
    span_u: float = 1.0
    span_v: float = 1.0

    if shape_type == "mesh":
        closest_point: str = cmds.createNode("closestPointOnMesh")
        cmds.connectAttr(f"{geo_shape}.worldMesh[0]", f"{closest_point}.inMesh")

    else:
        closest_point = cmds.createNode("closestPointOnSurface")
        cmds.connectAttr(
            f"{geo_shape}.worldSpace[0]", f"{closest_point}.inputSurface"
        )
        min_u, max_u = cmds.getAttr(f"{geo_shape}.minMaxRangeU")[0]
        min_v, max_v = cmds.getAttr(f"{geo_shape}.minMaxRangeV")[0]
        span_u = max_u - min_u or 1.0
        span_v = max_v - min_v or 1.0

    try:
        for marker in markers:
            position: list[float] = cmds.xform(
                marker, query=True, worldSpace=True, rotatePivot=True
            )  # type: ignore
            cmds.setAttr(f"{closest_point}.inPosition", *position)
            raw_u: float = cmds.getAttr(f"{closest_point}.parameterU")
            raw_v: float = cmds.getAttr(f"{closest_point}.parameterV")

            u_param: float = (raw_u - min_u) / span_u
            v_param: float = (raw_v - min_v) / span_v

            marker_name: str = get_short_name(marker)

            follicle_transform: str
            follicle_shape: str
            follicle_transform, follicle_shape = create_follicle(
                marker_name,
                geometry,
                geo_shape,
                shape_type,
                u_param,
                v_param,
            )

            dcc.attribute.add_float(
                marker,
                "paramU",
                default_val=u_param,
                keyable=True,
            )
            dcc.attribute.add_float(
                marker,
                "paramV",
                default_val=v_param,
                keyable=True,
            )
            cmds.connectAttr(f"{marker}.paramU", f"{follicle_shape}.parameterU")
            cmds.connectAttr(f"{marker}.paramV", f"{follicle_shape}.parameterV")

            if mode == ConstraintMode.PARENT:
                cmds.parentConstraint(
                    follicle_transform,
                    marker,
                    maintainOffset=True,
                )

            else:
                cmds.pointConstraint(
                    follicle_transform,
                    marker,
                    maintainOffset=True,
                )

            if parent:
                cmds.parent(follicle_transform, parent)

    finally:
        if cmds.objExists(closest_point):
            cmds.delete(closest_point)

    return True


def main() -> None:
    """Applies a geometry constraint rig to the current selection.

    Select one or more marker transform nodes followed by a target geometry
    node (mesh or NURBS surface).
    """
    selection: list[str] = cmds.ls(selection=True, type="transform") or []
    if len(selection) < 2:
        _logger.error("Select marker nodes followed by a target geometry node.")
        return

    if apply(selection[-1], selection[:-1]):
        cmds.select(*selection[:-1])
        _logger.info("Done.")
