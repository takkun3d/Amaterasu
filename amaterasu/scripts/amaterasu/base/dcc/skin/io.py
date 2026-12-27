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
"""Provides skin weight file I/O utilities for Maya."""

from __future__ import annotations

import json
from typing import Any

from maya import cmds

from amaterasu.base import utils
from amaterasu.base.dcc.skin.node import (
    find_related_skin_cluster,
    get_deformable_points,
)


def export_skin_weights(node: str, filename: str) -> utils.Result:
    """Exports skin weight data from the specified node to a JSON file.

    Args:
        node (str): The source skinned transform node name.
        filename (str): The output file path (.swd).

    Returns:
        utils.Result: Result object recording any export errors.
    """
    result: utils.Result = utils.Result()
    shapes: list[str] = (
        cmds.listRelatives(node, shapes=True, noIntermediate=True, path=True)
        or []
    )
    if not shapes:
        result.set_error(f"Failed to find shape node: {node}")
        return result

    skin_cluster: str = find_related_skin_cluster(shapes[0])
    if not skin_cluster:
        result.set_error(f"Could not find skinCluster: {node}")
        return result

    skin_cluster_data: dict[str, Any] = {
        "skinningMethod": cmds.getAttr(f"{skin_cluster}.skm"),
        "dropoffRate": cmds.getAttr(f"{skin_cluster}.dr"),
        "maintainMaxInfluences": cmds.getAttr(f"{skin_cluster}.mmi"),
        "maxInfluences": cmds.getAttr(f"{skin_cluster}.mi"),
        "bindMethod": cmds.getAttr(f"{skin_cluster}.bm"),
        "normalizeWeights": cmds.getAttr(f"{skin_cluster}.nw"),
    }

    joints: list[str] = (
        cmds.skinCluster(skin_cluster, query=True, influence=True) or []  # type: ignore
    )
    points: list[str] = get_deformable_points(shapes[0])
    if not points:
        result.set_error(f"Unsupported object type for export: {node}")
        return result

    weight_data: list[list[float]] = []
    position_data: list[list[float]] = []
    for point in points:
        data: list[float] = cmds.skinPercent(
            skin_cluster, point, query=True, value=True
        )  # type: ignore
        weight_data.append(data)

        position: list[float] = cmds.pointPosition(point, world=True)
        position_data.append(position)

    write_data: dict[str, Any] = {
        "skinCluster": skin_cluster_data,
        "joints": joints,
        "weight": weight_data,
        "position": position_data,
    }

    try:
        with open(filename, "w", encoding="utf-8") as file_obj:
            json.dump(write_data, file_obj, indent=4)

    except OSError:
        result.set_error(f"Failed to write file: {filename}")
        return result

    return result


def import_skin_weights(node: str, filename: str) -> utils.Result:
    """Imports skin weight data from a JSON file onto the specified node.

    Automatically binds the target node if it has no skinCluster, adds any
    missing influences, and temporarily unlocks locked influences during
    weight assignment.

    Args:
        node (str): The destination transform node name.
        filename (str): The path to the skin weight data (.swd) file.

    Returns:
        utils.Result: Result object recording any validation or import errors.
    """
    result: utils.Result = utils.Result()
    try:
        with open(filename, "r", encoding="utf-8") as file_obj:
            data: dict[str, Any] = json.load(file_obj)

    except (OSError, json.JSONDecodeError):
        result.set_error(f"Failed to read file: {filename}")
        return result

    skin_cluster_data: dict[str, Any] = data["skinCluster"]
    joints: list[str] = data["joints"]
    weight_data: list[list[float]] = data["weight"]

    shapes: list[str] = (
        cmds.listRelatives(node, shapes=True, noIntermediate=True, path=True)
        or []
    )
    if not shapes:
        result.set_error(f"Failed to find shape node: {node}")
        return result

    points: list[str] = get_deformable_points(shapes[0])
    if not points:
        result.set_error(f"Unsupported object type: {node}")
        return result

    if len(points) != len(weight_data):
        result.set_error(
            f"Point count mismatch for {node} (expected {len(weight_data)}, got {len(points)})."
        )
        return result

    for joint in joints:
        if not cmds.objExists(joint):
            result.set_error(f"Joint does not exist: {joint}")
            return result

    skin_cluster: str = find_related_skin_cluster(shapes[0])
    if not skin_cluster:
        temp: list[str] = cmds.skinCluster(
            node,  # type: ignore
            joints,  # type: ignore
            obeyMaxInfluences=skin_cluster_data["maintainMaxInfluences"],
            maximumInfluences=skin_cluster_data["maxInfluences"],
            dropoffRate=skin_cluster_data["dropoffRate"],
            skinMethod=skin_cluster_data["skinningMethod"],
            normalizeWeights=skin_cluster_data["normalizeWeights"],
            toSelectedBones=True,
        )
        skin_cluster = temp[0]

    else:
        temp = cmds.skinCluster(skin_cluster, query=True, influence=True) or []  # type: ignore
        existing: set[str] = (
            set(cmds.ls(*temp, long=True) or []) if temp else set()
        )
        required: set[str] = (
            set(cmds.ls(*joints, long=True)) if joints else set()
        )
        missing: list[str] = list(required - existing)
        if missing:
            cmds.skinCluster(
                skin_cluster,
                edit=True,
                lockWeights=False,
                weight=0.0,
                addInfluence=missing,
            )

    all_influences: list[str] = (
        cmds.skinCluster(skin_cluster, query=True, influence=True) or []  # type: ignore
    )
    locked_attrs: list[str] = []
    for infl in all_influences:
        lock_attr: str = f"{infl}.lockInfluenceWeights"
        if cmds.objExists(lock_attr) and cmds.getAttr(lock_attr):
            locked_attrs.append(lock_attr)
            cmds.setAttr(lock_attr, False)

    cmds.setAttr(f"{skin_cluster}.nw", 0)
    cmds.setAttr(f"{skin_cluster}.envelope", 0)
    try:
        for point, weights in zip(points, weight_data):
            cmds.skinPercent(
                skin_cluster,
                point,
                relative=False,
                transformValue=list(zip(joints, weights)),
            )
    finally:
        for lock_attr in locked_attrs:
            cmds.setAttr(lock_attr, True)

        cmds.setAttr(f"{skin_cluster}.envelope", 1)
        cmds.setAttr(
            f"{skin_cluster}.nw", skin_cluster_data["normalizeWeights"]
        )

    return result
