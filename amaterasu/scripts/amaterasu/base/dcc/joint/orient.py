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
"""Provides orientation alignment, twisting, and copy/paste utilities."""

from __future__ import annotations

import math

from amaterasu.base.dcc.attribute.lock import unlocked_attributes
from amaterasu.base.dcc.joint.query import ordered_uuids
from amaterasu.base.dcc.node.dag import iter_by_uuid, to_dag_path
from amaterasu.base.dcc.node.hierarchy import (
    filter_root_nodes,
    unparented_children,
)
from amaterasu.base.dcc.space.matrix import (
    AXIS_VECTORS,
    AXIS_X,
    AXIS_Y,
    aim_matrix,
    axis_vector,
    extract_rotation,
    transport_up_vector,
)
from amaterasu.base.dcc.space.transform import (
    get_world_position,
    get_world_rotation,
)
from maya import cmds
from maya.api import OpenMaya


def apply_world_rotation_to_orient(
    joint: str,
    world_rot_matrix: OpenMaya.MMatrix,
) -> None:
    """Applies a world-space rotation matrix directly to a joint's jointOrient.

    Resets rotate and rotateAxis to zero so the orientation lives solely in
    jointOrient.

    Args:
        joint (str): Target joint name or DAG path.
        world_rot_matrix (OpenMaya.MMatrix): Desired world-space rotation
            matrix.
    """
    parent_rot: OpenMaya.MMatrix = extract_rotation(
        to_dag_path(joint).exclusiveMatrix()
    )
    local_rot: OpenMaya.MMatrix = world_rot_matrix * parent_rot.inverse()
    euler: OpenMaya.MEulerRotation = OpenMaya.MEulerRotation.decompose(
        local_rot, OpenMaya.MEulerRotation.kXYZ
    )

    cmds.setAttr(f"{joint}.r", 0.0, 0.0, 0.0)
    cmds.setAttr(f"{joint}.ra", 0.0, 0.0, 0.0)
    cmds.setAttr(
        f"{joint}.jo",
        math.degrees(euler.x),
        math.degrees(euler.y),
        math.degrees(euler.z),
    )


def _rotate_around_local_axis(
    joints: list[str],
    axis: int,
    degree: float,
) -> None:
    """Rotates joints around a local axis and bakes the result to jointOrient.

    Args:
        joints (list[str]): Target joint names or DAG paths.
        axis (int): Local axis index to rotate around (0: X, 1: Y, 2: Z).
        degree (float): Rotation angle in degrees.
    """
    axis_vec: OpenMaya.MVector = OpenMaya.MVector(*AXIS_VECTORS[axis])
    quat: OpenMaya.MQuaternion = OpenMaya.MQuaternion(
        math.radians(degree), axis_vec
    )
    delta_mat: OpenMaya.MMatrix = quat.asMatrix()

    for joint in iter_by_uuid(joints):
        curr_world_rot: OpenMaya.MMatrix = get_world_rotation(joint)
        target_world_rot: OpenMaya.MMatrix = delta_mat * curr_world_rot
        with unparented_children(joint), unlocked_attributes([joint]):
            apply_world_rotation_to_orient(joint, target_world_rot)


def aim_at_child(
    joints: list[str],
    primary_axis: int = AXIS_X,
    secondary_axis: int = AXIS_Y,
) -> None:
    """Aims each joint's primary axis toward its first child transform.

    Args:
        joints (list[str]): Target joint names or DAG paths.
        primary_axis (int, optional): Primary aim axis index.
            Defaults to AXIS_X.
        secondary_axis (int, optional): Secondary up axis index.
            Defaults to AXIS_Y.
    """
    for joint in iter_by_uuid(joints):
        with unparented_children(joint) as children:
            if not children:
                continue

            child_pos: OpenMaya.MVector = get_world_position(children[0])
            joint_pos: OpenMaya.MVector = get_world_position(joint)
            aim_vec: OpenMaya.MVector = child_pos - joint_pos
            if aim_vec.length() < 1e-6:
                continue

            curr_world_rot: OpenMaya.MMatrix = get_world_rotation(joint)
            up_vec: OpenMaya.MVector = axis_vector(
                curr_world_rot, secondary_axis
            )
            target_world_rot: OpenMaya.MMatrix = aim_matrix(
                aim_vec, up_vec, primary_axis, secondary_axis
            )

            with unlocked_attributes([joint]):
                apply_world_rotation_to_orient(joint, target_world_rot)


def reverse_primary_axis(
    joints: list[str],
    primary_axis: int = AXIS_X,
    secondary_axis: int = AXIS_Y,
) -> None:
    """Reverses the primary axis orientation while preserving the up axis.

    Args:
        joints (list[str]): Target joint names or DAG paths.
        primary_axis (int, optional): Primary axis index to reverse.
            Defaults to AXIS_X.
        secondary_axis (int, optional): Secondary up axis index to preserve.
            Defaults to AXIS_Y.
    """
    _rotate_around_local_axis(joints, secondary_axis, 180.0)


def set_same_as_parent(joints: list[str]) -> None:
    """Resets joint orientation to match its parent node.

    Args:
        joints (list[str]): Target joint names or DAG paths.
    """
    for joint in iter_by_uuid(joints):
        parent: list[str] = (
            cmds.listRelatives(joint, parent=True, fullPath=True) or []
        )
        if not parent:
            continue

        with unparented_children(joint), unlocked_attributes([joint]):
            cmds.setAttr(f"{joint}.r", 0.0, 0.0, 0.0)
            cmds.setAttr(f"{joint}.ra", 0.0, 0.0, 0.0)
            cmds.setAttr(f"{joint}.jo", 0.0, 0.0, 0.0)


def twist(
    joints: list[str],
    degree: float,
    primary_axis: int = AXIS_X,
) -> None:
    """Twists joints around their local primary axis and bakes to jointOrient.

    Args:
        joints (list[str]): Target joint names or DAG paths.
        degree (float): The twist angle in degrees.
        primary_axis (int, optional): Primary axis index to rotate around.
            Defaults to AXIS_X.
    """
    _rotate_around_local_axis(joints, primary_axis, degree)


def _unify_hierarchy(
    joint_uuid: str,
    prev_aim: OpenMaya.MVector | None,
    prev_up: OpenMaya.MVector | None,
    primary_axis: int,
    secondary_axis: int,
) -> None:
    """Recursively aligns primary and secondary axes down a joint hierarchy.

    Args:
        joint_uuid (str): UUID of the current joint node.
        prev_aim (OpenMaya.MVector | None): Parent's unit primary axis vector,
            or None for the chain root.
        prev_up (OpenMaya.MVector | None): Parent's unit secondary axis vector,
            or None for the chain root.
        primary_axis (int): Primary aim axis index.
        secondary_axis (int): Secondary up axis index.
    """
    resolved: list[str] = cmds.ls(joint_uuid, long=True)
    if not resolved:
        return

    joint: str = resolved[0]
    child_joints: list[str] = (
        cmds.listRelatives(joint, children=True, fullPath=True, type="joint")
        or []
    )
    if not child_joints:
        if prev_aim is not None:
            set_same_as_parent([joint])

        return

    child_uuids: list[str] = [
        cmds.ls(child, uuid=True)[0] for child in child_joints
    ]

    curr_world_rot: OpenMaya.MMatrix = get_world_rotation(joint)
    child_pos: OpenMaya.MVector = get_world_position(child_joints[0])
    joint_pos: OpenMaya.MVector = get_world_position(joint)
    aim_vec: OpenMaya.MVector = child_pos - joint_pos
    if aim_vec.length() >= 1e-6:
        curr_aim: OpenMaya.MVector = aim_vec.normal()
        if prev_aim is None or prev_up is None:
            curr_up: OpenMaya.MVector = axis_vector(
                curr_world_rot, secondary_axis
            )

        else:
            curr_up = transport_up_vector(prev_aim, prev_up, curr_aim)

        target_world_rot: OpenMaya.MMatrix = aim_matrix(
            curr_aim, curr_up, primary_axis, secondary_axis
        )
        with unparented_children(joint), unlocked_attributes([joint]):
            apply_world_rotation_to_orient(joint, target_world_rot)

        next_aim: OpenMaya.MVector = axis_vector(target_world_rot, primary_axis)
        next_up: OpenMaya.MVector = axis_vector(
            target_world_rot, secondary_axis
        )

    else:
        next_aim = (
            prev_aim
            if prev_aim is not None
            else axis_vector(curr_world_rot, primary_axis)
        )
        next_up = (
            prev_up
            if prev_up is not None
            else axis_vector(curr_world_rot, secondary_axis)
        )

    for child_uuid in child_uuids:
        _unify_hierarchy(
            child_uuid,
            next_aim,
            next_up,
            primary_axis,
            secondary_axis,
        )


def unify_chain_orient(
    joints: list[str],
    primary_axis: int = AXIS_X,
    secondary_axis: int = AXIS_Y,
) -> None:
    """Unifies primary and secondary axis orientations down joint chains.

    Starts from each selected root joint's current secondary axis, aims each
    joint toward its first child joint, and propagates the secondary axis
    recursively via parallel transport. Leaf joints are aligned to their
    parent.

    Args:
        joints (list[str]): Root joint names or DAG paths.
        primary_axis (int, optional): Primary aim axis index.
            Defaults to AXIS_X.
        secondary_axis (int, optional): Secondary up axis index.
            Defaults to AXIS_Y.
    """
    roots: list[str] = filter_root_nodes(joints)
    root_uuids: list[str] = [cmds.ls(root, uuid=True)[0] for root in roots]
    for root_uuid in root_uuids:
        _unify_hierarchy(
            root_uuid,
            None,
            None,
            primary_axis,
            secondary_axis,
        )


def get_local_orient(joint: str) -> tuple[float, float, float]:
    """Returns the local jointOrient Euler angles of a joint.

    Args:
        joint (str): Target joint name or DAG path.

    Returns:
        tuple[float, float, float]: Local (X, Y, Z) jointOrient values.
    """
    raw_orient: tuple[float, float, float] = cmds.getAttr(f"{joint}.jo")[0]
    return (
        float(raw_orient[0]),
        float(raw_orient[1]),
        float(raw_orient[2]),
    )


def set_orient_world(
    joints: list[str],
    world_rotation: OpenMaya.MMatrix,
) -> None:
    """Applies a world-space rotation matrix into each joint's jointOrient.

    Processes joints from parent to child while preserving child world
    transforms.

    Args:
        joints (list[str]): Target joint names or DAG paths.
        world_rotation (OpenMaya.MMatrix): Desired world-space rotation matrix.
    """
    for jnt_uuid in ordered_uuids(joints):
        resolved: list[str] = cmds.ls(jnt_uuid, long=True)
        if not resolved:
            continue

        joint: str = resolved[0]
        with unparented_children(joint), unlocked_attributes([joint]):
            apply_world_rotation_to_orient(joint, world_rotation)


def set_orient_local(
    joints: list[str],
    orient: tuple[float, float, float],
) -> None:
    """Applies local jointOrient Euler angles to each target joint.

    Resets rotate and rotateAxis to zero and processes joints from parent to
    child while preserving child world transforms.

    Args:
        joints (list[str]): Target joint names or DAG paths.
        orient (tuple[float, float, float]): Local (X, Y, Z) jointOrient
            values.
    """
    for jnt_uuid in ordered_uuids(joints):
        resolved: list[str] = cmds.ls(jnt_uuid, long=True)
        if not resolved:
            continue

        joint: str = resolved[0]
        with unparented_children(joint), unlocked_attributes([joint]):
            cmds.setAttr(f"{joint}.r", 0.0, 0.0, 0.0)
            cmds.setAttr(f"{joint}.ra", 0.0, 0.0, 0.0)
            cmds.setAttr(f"{joint}.jo", orient[0], orient[1], orient[2])


def copy_orient(
    source: str,
    targets: list[str],
    world_space: bool = True,
) -> None:
    """Copies orientation from a source node to target joints.

    Args:
        source (str): Source joint or transform name or DAG path.
        targets (list[str]): Destination joint names or DAG paths.
        world_space (bool, optional): If True, matches world-space orientation;
            if False, copies local jointOrient values. Defaults to True.

    Raises:
        ValueError: If world_space is False and source is not a joint.
    """
    if world_space:
        set_orient_world(targets, get_world_rotation(source))
        return

    if cmds.nodeType(source) != "joint":
        raise ValueError(
            f"Source node must be a joint for local space copy: {source}"
        )
    set_orient_local(targets, get_local_orient(source))
