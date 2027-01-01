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
"""Provides query and hierarchy resolution utilities for Maya joints."""

from __future__ import annotations

from maya import cmds


def resolve_targets(
    nodes: list[str] | None = None,
    include_hierarchy: bool = True,
) -> list[str]:
    """Resolves target joints from given nodes or the entire scene.

    If no nodes are provided, returns all joints in the scene. Otherwise,
    collects joints from the given nodes and optionally their descendants.

    Args:
        nodes (list[str] | None, optional): Source node names or DAG paths.
            Defaults to None.
        include_hierarchy (bool, optional): Whether to include descendant
            joints under the given nodes. Defaults to True.

    Returns:
        list[str]: Unique full DAG paths of resolved target joints.
    """
    if not nodes:
        return cmds.ls(type="joint", long=True)

    resolved: list[str] = []
    seen: set[str] = set()

    for node in cmds.ls(*nodes, long=True):
        if cmds.nodeType(node) == "joint" and node not in seen:
            seen.add(node)
            resolved.append(node)

        if include_hierarchy:
            descendants: list[str] = (
                cmds.listRelatives(
                    node, allDescendents=True, fullPath=True, type="joint"
                )
                or []
            )
            for child in descendants:
                if child not in seen:
                    seen.add(child)
                    resolved.append(child)

    return resolved


def find_end_joints(nodes: list[str] | None = None) -> list[str]:
    """Returns leaf joints under the given nodes or across the entire scene.

    Args:
        nodes (list[str] | None, optional): Target nodes or DAG paths to
            search. If None or empty, searches all joints in the scene.
            Defaults to None.

    Returns:
        list[str]: Full DAG paths of leaf joints.
    """
    target_joints: list[str] = resolve_targets(nodes, include_hierarchy=True)
    end_joints: list[str] = []
    for joint in target_joints:
        children: list[str] = (
            cmds.listRelatives(
                joint, children=True, fullPath=True, type="joint"
            )
            or []
        )
        if not children:
            end_joints.append(joint)

    return end_joints


def find_chain(start_joint: str, end_joint: str) -> list[str]:
    """Finds the ordered joint hierarchy between two joints.

    Args:
        start_joint (str): Start joint full DAG path.
        end_joint (str): End joint full DAG path.

    Returns:
        list[str]: Ordered full DAG paths from start_joint to end_joint,
            or an empty list if end_joint is not a descendant of start_joint.
    """
    chain: list[str] = [end_joint]
    curr: str = end_joint
    while curr != start_joint:
        parents: list[str] = (
            cmds.listRelatives(curr, parent=True, fullPath=True, type="joint")
            or []
        )
        if not parents:
            return []

        curr = parents[0]
        chain.append(curr)

    chain.reverse()
    return chain


def resolve_chain_from_selection(joints: list[str]) -> list[str]:
    """Resolves a single ordered joint chain from two or more selected joints.

    Args:
        joints (list[str]): Selected joint names or DAG paths.

    Returns:
        list[str]: Ordered full DAG paths from start joint to end joint, or an
            empty list if the selection does not belong to a single chain.
    """
    unique_paths: list[str] = list(dict.fromkeys(cmds.ls(*joints, long=True)))
    if len(unique_paths) < 2:
        return []

    if len(unique_paths) == 2:
        chain: list[str] = find_chain(unique_paths[0], unique_paths[1])
        if not chain:
            chain = find_chain(unique_paths[1], unique_paths[0])

        return chain

    sorted_paths: list[str] = sorted(
        unique_paths, key=lambda path: path.count("|")
    )
    chain = find_chain(sorted_paths[0], sorted_paths[-1])
    if not chain:
        return []

    chain_set: set[str] = set(chain)
    if not all(path in chain_set for path in unique_paths):
        return []

    return chain


def ordered_uuids(joints: list[str]) -> list[str]:
    """Returns unique joint UUIDs ordered from shallowest to deepest.

    Args:
        joints (list[str]): Target joint names or DAG paths.

    Returns:
        list[str]: Unique joint UUIDs sorted in parent-before-child order.
    """
    if not joints:
        return []

    full_paths: list[str] = list(
        dict.fromkeys(cmds.ls(*joints, type="joint", long=True))
    )
    full_paths.sort(key=lambda path: path.count("|"))
    return [cmds.ls(path, uuid=True)[0] for path in full_paths]
