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
"""Provides chain straightening, planarization, and mirroring utilities."""

from __future__ import annotations

from itertools import pairwise
from typing import Any

from amaterasu.base.dcc.attribute.lock import unlocked_attributes
from amaterasu.base.dcc.joint.constants import MIRROR_PLANE_FLAGS
from amaterasu.base.dcc.joint.orient import (
    apply_world_rotation_to_orient,
    set_same_as_parent,
)
from amaterasu.base.dcc.joint.query import (
    find_chain,
    resolve_chain_from_selection,
)
from amaterasu.base.dcc.node.hierarchy import unparented_children
from amaterasu.base.dcc.space.matrix import (
    AXIS_X,
    AXIS_Y,
    aim_matrix,
    axis_vector,
    plane_normal_from_axis,
)
from amaterasu.base.dcc.space.transform import (
    get_world_position,
    get_world_rotation,
    set_world_position,
)
from maya import cmds
from maya.api import OpenMaya


def mirror(
    joint: str,
    across: int = 1,
    function: int = 0,
    search: str = "",
    replace: str = "",
) -> list[str]:
    """Mirrors a joint hierarchy across the specified plane.

    Args:
        joint (str): Root joint name or DAG path to mirror.
        across (int, optional): Mirror plane index (0: XY, 1: YZ, 2: XZ).
            Defaults to 1.
        function (int, optional): Mirror function index
            (0: Behavior, 1: Orientation). Defaults to 0.
        search (str, optional): Substring to search in joint names.
            Defaults to "".
        replace (str, optional): Replacement substring for mirrored names.
            Defaults to "".

    Returns:
        list[str]: Names of the newly created mirrored joints.

    """
    descendants: list[str] = (
        cmds.listRelatives(
            joint, allDescendents=True, fullPath=True, type="transform"
        )
        or []
    )
    kwargs: dict[str, Any] = {
        MIRROR_PLANE_FLAGS[across]: True,
        "mirrorBehavior": function == 0,
        "searchReplace": (search, replace),
    }

    with unlocked_attributes([joint, *descendants]):
        return cmds.mirrorJoint(joint, **kwargs) or []


def straighten_chain(
    start_joint: str,
    end_joint: str,
    primary_axis: int = AXIS_X,
    secondary_axis: int = AXIS_Y,
    orient: bool = True,
) -> bool:
    """Aligns intermediate joints in a straight line while preserving lengths.

    Optionally aligns the primary axis of each joint in the chain along the
    straightened line using the start joint's secondary axis as the up vector.
    If the end joint has no child joints, its orientation is matched to its
    parent.

    Args:
        start_joint (str): Start joint name or DAG path.
        end_joint (str): End joint name or DAG path.
        primary_axis (int, optional): Primary aim axis index.
            Defaults to AXIS_X.
        secondary_axis (int, optional): Secondary up axis index.
            Defaults to AXIS_Y.
        orient (bool, optional): Whether to orient joints along the line.
            Defaults to True.

    Returns:
        bool: True if the chain was aligned, False if no valid chain was found.
    """
    start_path: str = cmds.ls(start_joint, long=True)[0]
    end_path: str = cmds.ls(end_joint, long=True)[0]

    chain: list[str] = find_chain(start_path, end_path)
    if not chain:
        chain = find_chain(end_path, start_path)

    if not chain:
        return False

    positions: list[OpenMaya.MVector] = [
        get_world_position(jnt) for jnt in chain
    ]
    start_pos: OpenMaya.MVector = positions[0]
    span_vec: OpenMaya.MVector = positions[-1] - start_pos
    if span_vec.length() < 1e-6:
        return True

    if len(chain) > 2:
        cumulative_lengths: list[float] = [0.0]
        for prev_pos, next_pos in pairwise(positions):
            seg_len: float = (next_pos - prev_pos).length()
            cumulative_lengths.append(cumulative_lengths[-1] + seg_len)

        total_length: float = cumulative_lengths[-1]
        if total_length > 1e-6:
            target_positions: list[OpenMaya.MVector] = [
                start_pos + (span_vec * (length / total_length))
                for length in cumulative_lengths[1:-1]
            ]
            for joint, target_pos in zip(
                chain[1:-1], target_positions, strict=True
            ):
                with unparented_children(joint), unlocked_attributes([joint]):
                    set_world_position(joint, target_pos)

    if orient:
        start_world_rot: OpenMaya.MMatrix = get_world_rotation(chain[0])
        up_vec: OpenMaya.MVector = axis_vector(start_world_rot, secondary_axis)
        target_world_rot: OpenMaya.MMatrix = aim_matrix(
            span_vec, up_vec, primary_axis, secondary_axis
        )
        for joint in chain[:-1]:
            with unparented_children(joint), unlocked_attributes([joint]):
                apply_world_rotation_to_orient(joint, target_world_rot)

        end_jnt: str = chain[-1]
        child_joints: list[str] = (
            cmds.listRelatives(
                end_jnt, children=True, fullPath=True, type="joint"
            )
            or []
        )
        if not child_joints:
            set_same_as_parent([end_jnt])

    return True


def planarize_chain(
    joints: list[str],
    primary_axis: int = AXIS_X,
    hinge_axis: int = AXIS_Y,
    orient: bool = True,
) -> bool:
    """Projects intermediate joints onto a plane defined by the start joint.

    Builds a plane containing the start and end joints whose normal aligns as
    closely as possible to the start joint's hinge axis (AXIS_Y for XZ plane,
    AXIS_Z for XY plane). Intermediate joints are moved by the shortest
    distance onto this plane, and all joints in the chain are optionally
    oriented with their primary axis aimed at their child and their hinge axis
    aligned to the plane normal.

    Args:
        joints (list[str]): Start and end joints, or three or more joints
            belonging to a single hierarchy.
        primary_axis (int, optional): Primary aim axis index.
            Defaults to AXIS_X.
        hinge_axis (int, optional): Axis index used as the plane normal and
            hinge rotation axis. Defaults to AXIS_Y.
        orient (bool, optional): Whether to orient joints along the plane.
            Defaults to True.

    Returns:
        bool: True if the chain was planarized, False if no valid chain of at
            least three joints could be resolved.

    """
    chain: list[str] = resolve_chain_from_selection(joints)
    if len(chain) < 3:
        return False

    positions: list[OpenMaya.MVector] = [
        get_world_position(jnt) for jnt in chain
    ]
    start_world_rot: OpenMaya.MMatrix = get_world_rotation(chain[0])
    other_axis: int = 3 - primary_axis - hinge_axis
    start_hinge: OpenMaya.MVector = axis_vector(start_world_rot, hinge_axis)
    start_other: OpenMaya.MVector = axis_vector(start_world_rot, other_axis)

    origin: OpenMaya.MVector = positions[0]
    span_vec: OpenMaya.MVector = positions[-1] - origin
    plane_normal: OpenMaya.MVector = plane_normal_from_axis(
        span_vec, start_hinge, start_other
    )

    projected_positions: list[OpenMaya.MVector] = [positions[0]]
    for pos in positions[1:-1]:
        offset: float = float((pos - origin) * plane_normal)  # type: ignore
        projected_positions.append(pos - (plane_normal * offset))

    projected_positions.append(positions[-1])

    chain_uuids: list[str] = [cmds.ls(jnt, uuid=True)[0] for jnt in chain]
    for jnt_uuid, target_pos in zip(
        chain_uuids[1:-1], projected_positions[1:-1], strict=True
    ):
        resolved: list[str] = cmds.ls(jnt_uuid, long=True) or []
        if not resolved:
            continue

        joint: str = resolved[0]
        with unparented_children(joint), unlocked_attributes([joint]):
            set_world_position(joint, target_pos)

    if orient:
        for idx, jnt_uuid in enumerate(chain_uuids[:-1]):
            resolved = cmds.ls(jnt_uuid, long=True) or []
            if not resolved:
                continue

            joint = resolved[0]
            seg_vec: OpenMaya.MVector = (
                projected_positions[idx + 1] - projected_positions[idx]
            )
            if seg_vec.length() < 1e-6:
                continue

            target_world_rot: OpenMaya.MMatrix = aim_matrix(
                seg_vec,
                plane_normal,
                primary_axis=primary_axis,
                secondary_axis=hinge_axis,
            )
            with unparented_children(joint), unlocked_attributes([joint]):
                apply_world_rotation_to_orient(joint, target_world_rot)

        end_resolved: list[str] = cmds.ls(chain_uuids[-1], long=True) or []
        if end_resolved:
            end_jnt: str = end_resolved[0]
            child_joints: list[str] = (
                cmds.listRelatives(
                    end_jnt, children=True, fullPath=True, type="joint"
                )
                or []
            )
            if not child_joints:
                set_same_as_parent([end_jnt])

    return True
