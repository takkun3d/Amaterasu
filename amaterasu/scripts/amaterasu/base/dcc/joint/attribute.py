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
"""Provides attribute configuration utilities for Maya joints."""

from __future__ import annotations

from amaterasu.base.dcc.attribute.lock import safe_set_attr
from maya import cmds


def set_radius(joints: list[str], radius: float) -> None:
    """Sets the display radius attribute on the given joints.

    Args:
        joints (list[str]): Target joint names or DAG paths.
        radius (float): Display radius value to assign.
    """
    for joint in joints:
        safe_set_attr(f"{joint}.radius", radius)


def set_segment_scale_compensate(
    joints: list[str],
    enabled: bool = False,
) -> None:
    """Sets segmentScaleCompensate and ensures parent scale connections.

    Args:
        joints (list[str]): Target joint names or DAG paths.
        enabled (bool, optional): True to enable segmentScaleCompensate, False
            to disable it. Defaults to False.
    """
    for joint in joints:
        safe_set_attr(f"{joint}.ssc", enabled)

        parents: list[str] = (
            cmds.listRelatives(joint, parent=True, fullPath=True) or []
        )
        if not parents:
            continue

        src_plug: str = f"{parents[0]}.s"
        dst_plug: str = f"{joint}.is"
        if not cmds.isConnected(src_plug, dst_plug):
            cmds.connectAttr(src_plug, dst_plug, force=True)


def set_draw_style(joints: list[str], draw_style: int) -> None:
    """Sets the drawStyle attribute on the given joints.

    Args:
        joints (list[str]): Target joint names or DAG paths.
        draw_style (int): Draw style enum index (0: Bone,
            1: Multi-child as Box, 2: None, 3: Joint).

    Raises:
        ValueError: If draw_style is not a valid drawStyle enum index.
    """
    for joint in joints:
        safe_set_attr(f"{joint}.drawStyle", draw_style)


def clear_object_color(joints: list[str]) -> None:
    """Disables object wireframe color on the given joints.

    Args:
        joints (list[str]): Target joint names or DAG paths.
    """
    for joint in joints:
        safe_set_attr(f"{joint}.useObjectColor", 0)
