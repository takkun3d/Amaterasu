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
"""Provides world-space transform evaluation and assignment utilities."""

from __future__ import annotations

from maya import cmds
from maya.api import OpenMaya

from amaterasu.base.dcc.node.dag import to_dag_path
from amaterasu.base.dcc.space.matrix import extract_rotation


def get_world_position(node: str) -> OpenMaya.MVector:
    """Returns the world-space translation of a DAG node.

    Args:
        node (str): Node name or DAG path.

    Returns:
        OpenMaya.MVector: World-space position vector.
    """
    matrix: OpenMaya.MMatrix = to_dag_path(node).inclusiveMatrix()
    return OpenMaya.MVector(matrix[12], matrix[13], matrix[14])


def set_world_position(node: str, world_pos: OpenMaya.MVector) -> None:
    """Moves a DAG node to the specified world-space position.

    Args:
        node (str): Target node name or DAG path.
        world_pos (OpenMaya.MVector): Desired world-space position.
    """
    parent_inv: OpenMaya.MMatrix = to_dag_path(node).exclusiveMatrix().inverse()
    local_pos: OpenMaya.MPoint = (
        OpenMaya.MPoint(world_pos.x, world_pos.y, world_pos.z) * parent_inv
    )
    cmds.setAttr(f"{node}.t", local_pos.x, local_pos.y, local_pos.z)


def get_world_rotation(node: str) -> OpenMaya.MMatrix:
    """Returns the pure world-space rotation matrix of a DAG node.

    Args:
        node (str): Target transform or joint name or DAG path.

    Returns:
        OpenMaya.MMatrix: World-space rotation matrix without scale or shear.
    """
    return extract_rotation(to_dag_path(node).inclusiveMatrix())
