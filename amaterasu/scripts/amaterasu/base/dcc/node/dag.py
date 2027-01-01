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
"""Provides OpenMaya DAG path utilities for Maya nodes."""

from __future__ import annotations

from collections.abc import Generator

from maya import cmds
from maya.api import OpenMaya


def to_dag_path(node: str) -> OpenMaya.MDagPath:
    """Converts a node name to an OpenMaya MDagPath.

    Args:
        node (str): The DAG node name or path.

    Returns:
        OpenMaya.MDagPath: The resolved MDagPath object.
    """
    selection: OpenMaya.MSelectionList = OpenMaya.MSelectionList()
    selection.add(node)
    return selection.getDagPath(0)  # type: ignore


def to_shape_dag_path(node: OpenMaya.MDagPath) -> OpenMaya.MDagPath:
    """Returns the shape MDagPath for the given transform or shape MDagPath.

    Args:
        node (OpenMaya.MDagPath): The input transform or shape MDagPath.

    Returns:
        OpenMaya.MDagPath: The shape MDagPath.
    """
    shape_dag: OpenMaya.MDagPath = OpenMaya.MDagPath(node)
    if shape_dag.apiType() == OpenMaya.MFn.kTransform:
        shape_dag.extendToShape()

    return shape_dag


def iter_by_uuid(nodes: list[str]) -> Generator[str, None, None]:
    """Yields current full DAG paths for nodes tracked by UUID.

    Args:
        nodes (list[str]): Node names or DAG paths to iterate over.

    Yields:
        Generator[str, None, None]: Resolved full DAG path for each existing
            node.
    """
    uuids: list[str] = [cmds.ls(node, uuid=True)[0] for node in nodes]
    for uuid in uuids:
        # resolved: list[str] = cmds.ls(uuid, long=True) or []
        # if resolved:
        #     yield resolved[0]
        yield cmds.ls(uuid, long=True)[0]
