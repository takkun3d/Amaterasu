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
"""Provides mirroring utilities for NURBS curves and controller hierarchies."""

from __future__ import annotations

from maya import cmds
from maya.api import OpenMaya

from amaterasu.base.dcc.curve.query import resolve_curves
from amaterasu.base.dcc.node.dag import to_dag_path
from amaterasu.base.dcc.node.hierarchy import filter_root_nodes
from amaterasu.base.dcc.node.name import normalize_shape_name, rename_by_pattern
from amaterasu.base.dcc.space.matrix import (
    MIRROR_PLANE_YZ,
    mirror_matrix,
    mirror_signs,
)
from amaterasu.base.dcc.space.transform import (
    get_world_matrix,
    reset_transform,
    set_world_matrix,
)


def _collect_transform_pairs(
    src_node: str,
    dup_node: str,
) -> list[tuple[str, str]]:
    """Collects paired source and duplicated transforms in top-down order.

    Args:
        src_node (str): Source transform DAG path.
        dup_node (str): Duplicated transform DAG path.

    Returns:
        list[tuple[str, str]]: Ordered list of (src_path, dup_path) tuples.
    """
    pairs: list[tuple[str, str]] = [(src_node, dup_node)]

    src_children: list[str] = [
        child
        for child in (
            cmds.listRelatives(src_node, children=True, fullPath=True) or []
        )
        if cmds.nodeType(child) == "transform"
    ]
    dup_children: list[str] = [
        child
        for child in (
            cmds.listRelatives(dup_node, children=True, fullPath=True) or []
        )
        if cmds.nodeType(child) == "transform"
    ]

    for src_child, dup_child in zip(src_children, dup_children):
        pairs.extend(_collect_transform_pairs(src_child, dup_child))

    return pairs


def _resolve_mirrored_parent(
    src_root: str,
    search: str,
    replace: str,
) -> str | None:
    """Finds a matching mirrored parent node if one exists in the scene.

    Args:
        src_root (str): Full DAG path of the source root transform.
        search (str): Search substring for side replacement.
        replace (str): Replacement substring for side replacement.

    Returns:
        str | None: Full DAG path of the mirrored parent if found, or None to
            keep the original parent.
    """
    if not search or search == replace:
        return None

    parents: list[str] = (
        cmds.listRelatives(src_root, parent=True, fullPath=True) or []
    )
    if not parents:
        return None

    parent_short: str = parents[0].split("|")[-1]
    if search not in parent_short:
        return None

    candidate_name: str = parent_short.replace(search, replace)
    matches: list[str] = cmds.ls(candidate_name, type="transform", long=True)
    if len(matches) == 1:
        return matches[0]

    return None


def mirror_cvs(
    src_shape: str,
    dst_shape: str,
    across: int = MIRROR_PLANE_YZ,
) -> None:
    """Copies and mirrors world-space CV positions from source to target curve.

    Args:
        src_shape (str): Full DAG path of the source nurbsCurve shape.
        dst_shape (str): Full DAG path of the destination nurbsCurve shape.
        across (int, optional): Mirror plane index (0: XY, 1: YZ, 2: XZ).
            Defaults to MIRROR_PLANE_YZ.
    """
    sx: float
    sy: float
    sz: float
    sx, sy, sz = mirror_signs(across)

    src_fn: OpenMaya.MFnNurbsCurve = OpenMaya.MFnNurbsCurve(
        to_dag_path(src_shape)
    )
    dst_fn: OpenMaya.MFnNurbsCurve = OpenMaya.MFnNurbsCurve(
        to_dag_path(dst_shape)
    )

    src_cvs: OpenMaya.MPointArray = src_fn.cvPositions(OpenMaya.MSpace.kWorld)
    mirrored_cvs: OpenMaya.MPointArray = OpenMaya.MPointArray()
    for pt in src_cvs:  # type: ignore
        mirrored_cvs.append(
            OpenMaya.MPoint(pt.x * sx, pt.y * sy, pt.z * sz, pt.w)
        )

    dst_fn.setCVPositions(mirrored_cvs, OpenMaya.MSpace.kWorld)
    dst_fn.updateCurve()


def mirror_controller(
    root: str,
    across: int = MIRROR_PLANE_YZ,
    behavior: bool = True,
    search: str = "_L_",
    replace: str = "_R_",
) -> str:
    """Mirrors a controller hierarchy across a world plane without OPM.

    When mirroring in Behavior mode on a directly selected controller transform
    that contains NURBS curve shapes, an offset null transform is automatically
    inserted above the mirrored controller so its local channels stay zeroed.

    Args:
        root (str): Full DAG path of the source root transform.
        across (int, optional): Mirror plane index (0: XY, 1: YZ, 2: XZ).
            Defaults to MIRROR_PLANE_YZ.
        behavior (bool, optional): True for Behavior mirroring, False for
            Orientation mirroring. Defaults to True.
        search (str, optional): Substring to replace in mirrored node names.
            Defaults to "_L_".
        replace (str, optional): Replacement substring for mirrored node names.
            Defaults to "_R_".

    Returns:
        str: Full DAG path of the top-level mirrored transform node.
    """
    src_root: str = cmds.ls(root, long=True)[0]
    dup_root: str = cmds.duplicate(src_root, returnRootsOnly=True)[0]
    dup_root = cmds.ls(dup_root, long=True)[0]

    transform_pairs: list[tuple[str, str]] = _collect_transform_pairs(
        src_root, dup_root
    )

    node_records: list[tuple[str, str, OpenMaya.MMatrix]] = []
    curve_records: list[tuple[str, str]] = []
    for src_node, dup_node in transform_pairs:
        src_uuid: str = cmds.ls(src_node, uuid=True)[0]
        dup_uuid: str = cmds.ls(dup_node, uuid=True)[0]
        mirrored_mat: OpenMaya.MMatrix = mirror_matrix(
            get_world_matrix(src_node),
            across=across,
            behavior=behavior,
        )
        node_records.append((src_uuid, dup_uuid, mirrored_mat))

        src_shapes: list[str] = resolve_curves([src_node])
        dup_shapes: list[str] = resolve_curves([dup_node])
        for src_shape, dup_shape in zip(src_shapes, dup_shapes):
            curve_records.append(
                (
                    cmds.ls(src_shape, uuid=True)[0],
                    cmds.ls(dup_shape, uuid=True)[0],
                )
            )

    mirrored_parent: str | None = _resolve_mirrored_parent(
        src_root, search, replace
    )
    if mirrored_parent:
        dup_root_uuid: str = node_records[0][1]
        current_dup_root: str = cmds.ls(dup_root_uuid, long=True)[0]
        cmds.parent(current_dup_root, mirrored_parent)

    for src_uuid, dup_uuid, _ in reversed(node_records):
        src_path: str = cmds.ls(src_uuid, long=True)[0]
        src_short: str = src_path.split("|")[-1]

        dup_path: str = cmds.ls(dup_uuid, long=True)[0]
        dup_path = rename_by_pattern(
            dup_path,
            search=search,
            replace=replace,
            source_name=src_short,
        )
        normalize_shape_name(dup_path)

    root_has_curves: bool = bool(resolve_curves([src_root]))
    result_root_uuid: str = node_records[0][1]

    if behavior and root_has_curves:
        dup_root_path: str = cmds.ls(node_records[0][1], long=True)[0]
        dup_root_short: str = dup_root_path.split("|")[-1]
        dup_parents: list[str] = (
            cmds.listRelatives(dup_root_path, parent=True, fullPath=True) or []
        )
        if dup_parents:
            offset_null: str = cmds.createNode(
                "transform",
                name=f"{dup_root_short}Offset0_null",
                parent=dup_parents[0],
                skipSelect=True,
            )

        else:
            offset_null = cmds.createNode(
                "transform",
                name=f"{dup_root_short}Offset0_null",
                skipSelect=True,
            )

        offset_null = cmds.ls(offset_null, long=True)[0]
        set_world_matrix(offset_null, node_records[0][2])
        cmds.parent(dup_root_path, offset_null)

        dup_root_path = cmds.ls(node_records[0][1], long=True)[0]
        reset_transform(dup_root_path)

        result_root_uuid = cmds.ls(offset_null, uuid=True)[0]

        for _, dup_uuid, target_mat in node_records[1:]:
            dup_path = cmds.ls(dup_uuid, long=True)[0]
            set_world_matrix(dup_path, target_mat)

    else:
        for _, dup_uuid, target_mat in node_records:
            dup_path = cmds.ls(dup_uuid, long=True)[0]
            set_world_matrix(dup_path, target_mat)

    for src_shape_uuid, dup_shape_uuid in curve_records:
        src_shape_path: str = cmds.ls(src_shape_uuid, long=True)[0]
        dup_shape_path: str = cmds.ls(dup_shape_uuid, long=True)[0]
        mirror_cvs(src_shape_path, dup_shape_path, across=across)

    return cmds.ls(result_root_uuid, long=True)[0]


def mirror_controllers(
    selection: list[str],
    across: int = MIRROR_PLANE_YZ,
    behavior: bool = True,
    search: str = "_L_",
    replace: str = "_R_",
) -> list[str]:
    """Mirrors selected controller hierarchies across a world plane.

    Args:
        selection (list[str]): Selected transform node names or DAG paths.
        across (int, optional): Mirror plane index (0: XY, 1: YZ, 2: XZ).
            Defaults to MIRROR_PLANE_YZ.
        behavior (bool, optional): True for Behavior mirroring, False for
            Orientation mirroring. Defaults to True.
        search (str, optional): Substring to replace in mirrored node names.
            Defaults to "_L_".
        replace (str, optional): Replacement substring for mirrored node names.
            Defaults to "_R_".

    Returns:
        list[str]: Full DAG paths of the created top-level mirrored transforms.
    """
    long_nodes: list[str] = cmds.ls(*selection, type="transform", long=True)
    roots: list[str] = filter_root_nodes(long_nodes)
    if not roots:
        return []

    created: list[str] = []
    for root in roots:
        mirrored: str = mirror_controller(
            root=root,
            across=across,
            behavior=behavior,
            search=search,
            replace=replace,
        )
        if mirrored:
            created.append(mirrored)

    return created
