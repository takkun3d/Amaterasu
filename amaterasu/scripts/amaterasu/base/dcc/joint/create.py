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
"""Provides joint creation utilities from selections, nodes, and geometry."""

from __future__ import annotations

from itertools import pairwise

from amaterasu.base.dcc.attribute.lock import unlocked_attributes
from amaterasu.base.dcc.component.sampler import (
    collect_samples,
    resolve_center_orientation,
)
from amaterasu.base.dcc.component.types import ComponentSample
from amaterasu.base.dcc.curve.query import initial_up_vector
from amaterasu.base.dcc.joint.orient import apply_world_rotation_to_orient
from amaterasu.base.dcc.node.dag import to_dag_path, to_shape_dag_path
from amaterasu.base.dcc.space.matrix import (
    AXIS_X,
    AXIS_Y,
    aim_matrix,
    axis_vector,
    transport_up_vector,
)
from amaterasu.base.dcc.space.sample import sample_arc_length
from amaterasu.base.dcc.space.transform import (
    get_world_position,
    get_world_rotation,
    set_world_position,
)
from amaterasu.base.dcc.surface.query import frame_at_param, parse_isoparm
from maya import cmds
from maya.api import OpenMaya


def build_chain(
    positions: list[OpenMaya.MVector],
    rotations: list[OpenMaya.MMatrix],
) -> list[str]:
    """Creates a parented joint chain from world positions and rotations.

    The leaf joint inherits its parent's orientation with zeroed jointOrient.

    Args:
        positions (list[OpenMaya.MVector]): Ordered world-space positions.
        rotations (list[OpenMaya.MMatrix]): World-space rotation matrices for
            non-leaf joints.

    Returns:
        list[str]: Full DAG paths of the created joint chain from root to leaf.
    """
    cmds.select(clear=True)
    created_uuids: list[str] = []
    prev_parent: str | None = None

    for idx, pos in enumerate(positions):
        if prev_parent is not None:
            joint: str = cmds.createNode(
                "joint", parent=prev_parent, skipSelect=True
            )

        else:
            joint = cmds.createNode("joint", skipSelect=True)

        joint_long: str = cmds.ls(joint, long=True)[0]
        set_world_position(joint_long, pos)

        if idx < len(rotations):
            apply_world_rotation_to_orient(joint_long, rotations[idx])

        else:
            cmds.setAttr(f"{joint_long}.r", 0.0, 0.0, 0.0)
            cmds.setAttr(f"{joint_long}.ra", 0.0, 0.0, 0.0)
            cmds.setAttr(f"{joint_long}.jo", 0.0, 0.0, 0.0)

        created_uuids.append(cmds.ls(joint_long, uuid=True)[0])
        prev_parent = joint_long

    result: list[str] = []
    for uuid in created_uuids:
        result.append(cmds.ls(uuid, long=True)[0])

    return result


def create_from_selection(
    targets: list[str],
    each: bool = False,
    align: bool = True,
) -> list[str]:
    """Creates joints at selected components or transforms.

    Args:
        targets (list[str]): Component or transform DAG paths.
        each (bool, optional): If True, creates one joint per target item;
            if False, creates a single joint at the centroid. Defaults to False.
        align (bool, optional): If True, orients joints to match the target
            component or loop frame; if False, uses world orientation.
            Defaults to True.

    Returns:
        list[str]: Names of the newly created joints.
    """
    samples: list[ComponentSample] = collect_samples(targets)
    if not samples:
        return []

    placements: list[tuple[OpenMaya.MVector, OpenMaya.MMatrix | None]] = []
    if each:
        for sample in samples:
            rot_mat: OpenMaya.MMatrix | None = (
                aim_matrix(sample.aim_vec, sample.up_vec) if align else None
            )
            placements.append((sample.position, rot_mat))

    else:
        center: OpenMaya.MVector = OpenMaya.MVector(0.0, 0.0, 0.0)
        for sample in samples:
            center += sample.position

        center /= float(len(samples))
        rot_mat = resolve_center_orientation(samples) if align else None
        placements.append((center, rot_mat))

    # Clear selection so newly created joints are not auto-parented
    cmds.select(clear=True)
    created: list[str] = []
    for pos, rot_mat in placements:
        joint: str = cmds.createNode("joint", skipSelect=True)
        cmds.setAttr(f"{joint}.t", pos.x, pos.y, pos.z)
        if rot_mat is not None:
            apply_world_rotation_to_orient(joint, rot_mat)

        created.append(joint)

    return created


def divide(
    start_node: str,
    end_node: str,
    divisions: int = 2,
    parallel: bool = False,
    primary_axis: int = AXIS_X,
    secondary_axis: int = AXIS_Y,
) -> list[str]:
    """Creates evenly spaced joints between start and end nodes.

    If end_node is a direct child of a joint start_node, inserts intermediate
    joints between them (either chained with end_node re-parented, or placed
    in parallel under start_node). Otherwise, creates a new set of joints
    spanning from start_node to end_node (inclusive) under the world root.

    Args:
        start_node (str): Start node name or DAG path.
        end_node (str): End node name or DAG path.
        divisions (int, optional): Number of equal segments (minimum 2).
            Defaults to 2.
        parallel (bool, optional): If True, places created joints as siblings
            instead of chaining them. Defaults to False.
        primary_axis (int, optional): Primary aim axis index.
            Defaults to AXIS_X.
        secondary_axis (int, optional): Secondary up axis index.
            Defaults to AXIS_Y.

    Returns:
        list[str]: Full DAG paths of the newly created joints.
    """
    if divisions < 2:
        return []

    start_path: str = cmds.ls(start_node, long=True)[0]
    end_path: str = cmds.ls(end_node, long=True)[0]
    if start_path == end_path:
        return []

    start_pos: OpenMaya.MVector = get_world_position(start_path)
    end_pos: OpenMaya.MVector = get_world_position(end_path)
    span_vec: OpenMaya.MVector = end_pos - start_pos
    if span_vec.length() < 1e-6:
        return []

    start_world_rot: OpenMaya.MMatrix = get_world_rotation(start_path)
    start_primary: OpenMaya.MVector = axis_vector(start_world_rot, primary_axis)
    start_secondary: OpenMaya.MVector = axis_vector(
        start_world_rot, secondary_axis
    )

    if float(start_primary * span_vec.normal()) >= 1.0 - 1e-5:  # type: ignore
        target_world_rot: OpenMaya.MMatrix = start_world_rot

    else:
        target_world_rot = aim_matrix(
            span_vec, start_secondary, primary_axis, secondary_axis
        )

    is_start_joint: bool = cmds.nodeType(start_path) == "joint"
    radius: float | None = (
        float(cmds.getAttr(f"{start_path}.radius")) if is_start_joint else None
    )

    end_parents: list[str] = (
        cmds.listRelatives(end_path, parent=True, fullPath=True) or []
    )
    is_direct_child: bool = bool(
        is_start_joint and end_parents and end_parents[0] == start_path
    )

    end_uuid: str = cmds.ls(end_path, uuid=True)[0]
    step_indices: range = (
        range(1, divisions) if is_direct_child else range(divisions + 1)
    )
    base_parent: str | None = start_path if is_direct_child else None

    cmds.select(clear=True)
    created_uuids: list[str] = []
    prev_parent: str | None = base_parent

    for step in step_indices:
        ratio: float = float(step) / float(divisions)
        pos: OpenMaya.MVector = start_pos + (span_vec * ratio)
        parent_node: str | None = base_parent if parallel else prev_parent

        if parent_node is not None:
            joint: str = cmds.createNode(
                "joint", parent=parent_node, skipSelect=True
            )

        else:
            joint = cmds.createNode("joint", skipSelect=True)

        joint_long: str = cmds.ls(joint, long=True)[0]
        set_world_position(joint_long, pos)
        apply_world_rotation_to_orient(joint_long, target_world_rot)
        if radius is not None:
            cmds.setAttr(f"{joint_long}.radius", radius)

        created_uuids.append(cmds.ls(joint_long, uuid=True)[0])
        if not parallel:
            prev_parent = joint_long

    if is_direct_child and not parallel and prev_parent is not None:
        resolved_end: str = cmds.ls(end_uuid, long=True)[0]
        with unlocked_attributes([resolved_end]):
            cmds.parent(resolved_end, prev_parent)

    result: list[str] = []
    for uuid in created_uuids:
        resolved: str = cmds.ls(uuid, long=True)[0]
        result.append(resolved)

    return result


def create_from_curve(
    curve: str,
    divisions: int = 4,
    primary_axis: int = AXIS_X,
    secondary_axis: int = AXIS_Y,
) -> list[str]:
    """Creates an evenly spaced joint chain along a NURBS curve.

    Uses world-space arc-length sampling and parallel transport so joints
    maintain uniform spacing and twist-free orientation even across S-curves.
    The leaf joint inherits its parent's orientation.

    Args:
        curve (str): NURBS curve transform or shape DAG path.
        divisions (int, optional): Number of equal segments along the curve
            (minimum 1). Defaults to 4.
        primary_axis (int, optional): Primary aim axis index.
            Defaults to AXIS_X.
        secondary_axis (int, optional): Secondary up axis index.
            Defaults to AXIS_Y.

    Returns:
        list[str]: Full DAG paths of the created joint chain from root to leaf.
    """
    if divisions < 1:
        return []

    try:
        dag_path: OpenMaya.MDagPath = to_shape_dag_path(to_dag_path(curve))

    except RuntimeError:
        return []

    if not dag_path.node().hasFn(OpenMaya.MFn.kNurbsCurve):
        return []

    curve_fn: OpenMaya.MFnNurbsCurve = OpenMaya.MFnNurbsCurve(dag_path)
    u_min: float
    u_max: float
    u_min, u_max = curve_fn.knotDomain

    positions: list[OpenMaya.MVector]
    params: list[float]
    positions, params = sample_arc_length(
        lambda u: OpenMaya.MVector(
            curve_fn.getPointAtParam(u, OpenMaya.MSpace.kWorld)
        ),
        u_min,
        u_max,
        divisions,
    )
    if len(positions) < 2:
        return []

    rotations: list[OpenMaya.MMatrix] = []
    prev_aim: OpenMaya.MVector | None = None
    prev_up: OpenMaya.MVector | None = None

    for prev_pos, next_pos in pairwise(positions):
        seg_vec: OpenMaya.MVector = next_pos - prev_pos
        if seg_vec.length() < 1e-6:
            rotations.append(rotations[-1] if rotations else OpenMaya.MMatrix())
            continue

        curr_aim: OpenMaya.MVector = seg_vec.normal()
        if prev_aim is None or prev_up is None:
            curr_up: OpenMaya.MVector = initial_up_vector(
                curve_fn, params, curr_aim
            )
        else:
            curr_up = transport_up_vector(prev_aim, prev_up, curr_aim)

        rot_mat: OpenMaya.MMatrix = aim_matrix(
            curr_aim, curr_up, primary_axis, secondary_axis
        )
        rotations.append(rot_mat)
        prev_aim = curr_aim
        prev_up = axis_vector(rot_mat, secondary_axis)

    return build_chain(positions, rotations)


def create_from_isoparm(
    isoparm: str,
    divisions: int = 4,
    primary_axis: int = AXIS_X,
    secondary_axis: int = AXIS_Y,
) -> list[str]:
    """Creates an evenly spaced joint chain along a NURBS surface isoparm.

    Uses world-space arc-length sampling and aligns each joint's secondary axis
    to the surface normal, falling back to parallel transport where normals
    are degenerate or collinear.

    Args:
        isoparm (str): NURBS surface isoparm component path
            (e.g., "nurbsPlane1.u[0.5]").
        divisions (int, optional): Number of equal segments along the isoparm
            (minimum 1). Defaults to 4.
        primary_axis (int, optional): Primary aim axis index.
            Defaults to AXIS_X.
        secondary_axis (int, optional): Secondary up axis index.
            Defaults to AXIS_Y.

    Returns:
        list[str]: Full DAG paths of the created joint chain from root to leaf.
    """
    if divisions < 1:
        return []

    parsed: tuple[OpenMaya.MDagPath, bool, float, float, float] | None = (
        parse_isoparm(isoparm)
    )
    if parsed is None:
        return []

    dag_path: OpenMaya.MDagPath
    is_u_fixed: bool
    fixed_param: float
    range_start: float
    range_end: float
    dag_path, is_u_fixed, fixed_param, range_start, range_end = parsed
    surface_fn: OpenMaya.MFnNurbsSurface = OpenMaya.MFnNurbsSurface(dag_path)
    inv_world: OpenMaya.MMatrix = dag_path.inclusiveMatrixInverse()

    def _eval_point(t: float) -> OpenMaya.MVector:
        u: float
        v: float
        u, v = (fixed_param, t) if is_u_fixed else (t, fixed_param)
        return OpenMaya.MVector(
            surface_fn.getPointAtParam(u, v, OpenMaya.MSpace.kWorld)
        )

    positions: list[OpenMaya.MVector]
    params: list[float]
    positions, params = sample_arc_length(
        _eval_point, range_start, range_end, divisions
    )
    if len(positions) < 2:
        return []

    rotations: list[OpenMaya.MMatrix] = []
    prev_aim: OpenMaya.MVector | None = None
    prev_up: OpenMaya.MVector | None = None
    for idx, (prev_pos, next_pos) in enumerate(pairwise(positions)):
        seg_vec: OpenMaya.MVector = next_pos - prev_pos
        if seg_vec.length() < 1e-6:
            rotations.append(rotations[-1] if rotations else OpenMaya.MMatrix())
            continue

        curr_aim: OpenMaya.MVector = seg_vec.normal()
        mid_t: float = (params[idx] + params[idx + 1]) * 0.5
        u: float
        v: float
        u, v = (fixed_param, mid_t) if is_u_fixed else (mid_t, fixed_param)

        surf_normal: OpenMaya.MVector
        _, surf_normal, _ = frame_at_param(surface_fn, inv_world, u, v)

        if (curr_aim ^ surf_normal).length() >= 1e-3:
            curr_up: OpenMaya.MVector = surf_normal

        elif prev_aim is not None and prev_up is not None:
            curr_up = transport_up_vector(prev_aim, prev_up, curr_aim)

        else:
            world_y: OpenMaya.MVector = OpenMaya.MVector(0.0, 1.0, 0.0)
            curr_up = (
                world_y
                if (curr_aim ^ world_y).length() >= 1e-3
                else OpenMaya.MVector(1.0, 0.0, 0.0)
            )

        rot_mat: OpenMaya.MMatrix = aim_matrix(
            curr_aim, curr_up, primary_axis, secondary_axis
        )
        rotations.append(rot_mat)
        prev_aim = curr_aim
        prev_up = axis_vector(rot_mat, secondary_axis)

    return build_chain(positions, rotations)
