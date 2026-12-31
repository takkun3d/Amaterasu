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
"""Provides hierarchy-related operations for Maya nodes."""

from __future__ import annotations

from collections.abc import Generator
from contextlib import contextmanager

from maya import cmds

from amaterasu.base.dcc.attribute.lock import unlocked_attributes


def get_children(nodes: list[str]) -> list[str]:
    """Gets all unique nodes and their descendants in top-down order.

    Args:
        nodes (list[str]): A list of Maya node names.

    Returns:
        list[str]: A list of full paths ordered from parent to child.
    """
    full_paths: list[str] = cmds.ls(nodes, long=True)  # type: ignore
    if not full_paths:
        return []

    children: list[str] = (
        cmds.listRelatives(full_paths, allDescendents=True, fullPath=True) or []  # type: ignore
    )

    result: list[str] = list(set(full_paths + children))
    result.sort()

    return result


def filter_root_nodes(nodes: list[str]) -> list[str]:
    """Filters out nodes that are descendants of another node in the list.

    Args:
        nodes (list[str]): Full DAG paths or node names to filter.

    Returns:
        list[str]: Top-most unique DAG paths preserving input order.
    """
    if not nodes:
        return []

    full_paths: list[str] = cmds.ls(*nodes, long=True) or []
    path_set: set[str] = set(full_paths)
    roots: list[str] = []
    seen: set[str] = set()

    for path in full_paths:
        if path in seen:
            continue

        seen.add(path)

        parts: list[str] = path.split("|")
        has_selected_ancestor: bool = any(
            "|".join(parts[:idx]) in path_set for idx in range(2, len(parts))
        )
        if not has_selected_ancestor:
            roots.append(path)

    return roots


@contextmanager
def unparented_children(node: str) -> Generator[list[str], None, None]:
    """Temporarily moves direct child transforms into a temporary world group.

    Using an empty temporary transform at the world origin prevents Maya from
    auto-renaming children when identically named nodes exist under the world.
    Children are tracked by UUID and re-parented after the context exits,
    preserving their original attribute lock states.

    Args:
        node (str): The parent DAG node path.

    Yields:
        Generator[list[str], None, None]: Current full paths of the detached
            children.
    """
    children: list[str] = (
        cmds.listRelatives(node, children=True, fullPath=True, type="transform")
        or []
    )
    if not children:
        yield []
        return

    node_uuid: str = cmds.ls(node, uuid=True)[0]
    child_uuids: list[str] = [
        cmds.ls(child, uuid=True)[0] for child in children
    ]
    temp_grp: str = cmds.createNode(
        "transform",
        name="__amaterasu_unparent_temp__#",
        skipSelect=True,
    )
    temp_grp_uuid: str = cmds.ls(temp_grp, uuid=True)[0]

    try:
        with unlocked_attributes(children):
            detached: list[str] = []
            for child_uuid in child_uuids:
                curr: str = cmds.ls(child_uuid, long=True)[0]
                cmds.parent(curr, temp_grp)
                detached.append(cmds.ls(child_uuid, long=True)[0])

            try:
                yield detached

            finally:
                parent_paths: list[str] = cmds.ls(node_uuid, long=True)
                if parent_paths:
                    parent_path: str = parent_paths[0]
                    for child_uuid in child_uuids:
                        child_paths: list[str] = cmds.ls(child_uuid, long=True)
                        cmds.parent(child_paths[0], parent_path)

    finally:
        temp_paths: list[str] = cmds.ls(temp_grp_uuid, long=True)
        if temp_paths and not cmds.listRelatives(temp_paths[0], children=True):
            cmds.delete(temp_paths[0])
