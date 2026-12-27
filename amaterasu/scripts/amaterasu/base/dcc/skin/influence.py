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
"""Provides skinCluster influence utilities for Maya."""

from __future__ import annotations

from maya import cmds

from amaterasu.base import utils
from amaterasu.base.dcc.skin.node import (
    collect_points_by_shape,
    find_related_skin_cluster,
)


def unused_influences(skin_cluster: str) -> list[str]:
    """Returns influences in the skinCluster that have no weights assigned.

    Args:
        skin_cluster (str): The skinCluster node name.

    Returns:
        list[str]: A list of unused influence node names.
    """
    influences: list[str] = (
        cmds.skinCluster(skin_cluster, query=True, influence=True) or []  # type: ignore
    )
    weighted: set[str] = set(
        cmds.skinCluster(skin_cluster, query=True, weightedInfluence=True) or []  # type: ignore
    )
    return [infl for infl in influences if infl not in weighted]


def remove_unused_influences(nodes: list[str]) -> utils.Result:
    """Removes unused influences from the skinClusters of the specified nodes.

    Flushes Maya's undo queue if any unused influences are removed.

    Args:
        nodes (list[str]): Transform or shape node names to clean up.

    Returns:
        utils.Result: Result object recording cleaned-up nodes.
    """
    result: utils.Result = utils.Result()
    removed: bool = False
    for node in nodes:
        skin_cluster: str = find_related_skin_cluster(node)
        if not skin_cluster:
            continue

        unused: list[str] = unused_influences(skin_cluster)
        if not unused:
            continue

        removed = True
        cmds.skinCluster(skin_cluster, edit=True, removeInfluence=unused)
        result.add_info(node, f"Removed unused influences: {skin_cluster}")

    if removed:
        cmds.flushUndo()

    return result


def collect_target_influences(nodes: list[str]) -> list[str]:
    """Collects unique influences from joints or skinned objects.

    Args:
        nodes (list[str]): Transform, shape, or joint node names.

    Returns:
        list[str]: Deduplicated list of resolved influence node names.
    """
    influences: list[str] = []
    for node in nodes:
        if cmds.nodeType(node) == "joint":
            influences.append(node)
            continue

        skin_cluster: str = find_related_skin_cluster(node)
        if skin_cluster:
            bound: list[str] = (
                cmds.skinCluster(skin_cluster, query=True, influence=True) or []  # type: ignore
            )
            influences.extend(bound)

    return list(dict.fromkeys(influences))


def bound_influences(nodes: list[str]) -> list[str]:
    """Returns all unique influences bound to the specified skinned objects.

    Args:
        nodes (list[str]): Transform or shape node names.

    Returns:
        list[str]: Deduplicated list of bound influence node names.
    """
    influences: list[str] = []
    for node in nodes:
        skin_cluster: str = find_related_skin_cluster(node)
        if not skin_cluster:
            continue

        bound: list[str] = (
            cmds.skinCluster(skin_cluster, query=True, influence=True) or []  # type: ignore
        )
        influences.extend(bound)

    return list(dict.fromkeys(influences))


def set_influences_locked(
    locked: bool,
    nodes: list[str] | None = None,
) -> bool:
    """Sets the lockInfluenceWeights attribute on target or all scene joints.

    When nodes are provided, locks or unlocks the specified joints and
    influences bound to the specified skinned objects. When None, applies
    to all scene joints.

    Args:
        locked (bool): True to lock influence weights, False to unlock.
        nodes (list[str] | None, optional): Target joints or skinned objects.
            Defaults to None (all scene joints).

    Returns:
        bool: True if target influences were processed, False if nodes were
            provided but no valid influences were found.
    """
    if nodes:
        targets: list[str] = collect_target_influences(nodes)
        if not targets:
            return False
    else:
        targets = cmds.ls(type="joint")

    for target in targets:
        plug: str = f"{target}.lockInfluenceWeights"
        if cmds.objExists(plug):
            cmds.setAttr(plug, locked)

    return True


def invert_influences_lock(nodes: list[str] | None = None) -> bool:
    """Inverts lockInfluenceWeights on target influences or all scene joints.

    When nodes are provided, inverts lock states for the specified joints and
    influences bound to the specified skinned objects. When None, applies to
    all scene joints.

    Args:
        nodes (list[str] | None, optional): Target joints or skinned objects.
            Defaults to None (all scene joints).

    Returns:
        bool: True if target influences were processed, False if nodes were
            provided but no valid influences were found.
    """
    if nodes:
        targets: list[str] = collect_target_influences(nodes)
        if not targets:
            return False
    else:
        targets = cmds.ls(type="joint")

    for target in targets:
        plug: str = f"{target}.lockInfluenceWeights"
        if cmds.objExists(plug):
            current: bool = bool(cmds.getAttr(plug))
            cmds.setAttr(plug, not current)

    return True


def go_to_bind_pose(nodes: list[str]) -> bool:
    """Restores the bind pose for joints or skinned objects.

    Args:
        nodes (list[str]): Joint or skinned object node names.

    Returns:
        bool: True if the bind pose was restored, False otherwise.
    """
    target_influences: list[str] = collect_target_influences(nodes)
    if not target_influences:
        return False

    cmds.dagPose(*target_influences, restore=True, g=True, bindPose=True)
    return True


def _resolve_influence_pairs(
    sources: list[str],
    destinations: list[str],
) -> utils.DataResult[list[tuple[str, str]]]:
    """Resolves and validates source-to-destination influence pairs.

    Supports one-to-one, many-to-one (merge), and equal-length paired
    replacement mappings.

    Args:
        sources (list[str]): Source influence node names.
        destinations (list[str]): Destination influence node names.

    Returns:
        utils.DataResult[list[tuple[str, str]]]: DataResult containing a
            deduplicated list of (source_long, dst_long) influence pairs, or
            an empty list with an error message if validation fails.
    """
    result: utils.DataResult[list[tuple[str, str]]] = utils.DataResult([])
    if not sources or not destinations:
        result.set_error("Both source and destination influences are required.")
        return result

    if len(destinations) != 1 and len(sources) != len(destinations):
        result.set_error(
            "Source and destination counts must match, or specify a single destination."
        )
        return result

    resolved_sources: list[str] = []
    for node in sources:
        matches: list[str] = (
            cmds.ls(node, long=True) or [] if "." not in node else []
        )
        if len(matches) != 1:
            result.set_error(
                f"Source influence is missing or not unique: {node}"
            )
            return result

        resolved_sources.append(matches[0])

    resolved_destinations: list[str] = []
    for node in destinations:
        matches = cmds.ls(node, long=True) or [] if "." not in node else []
        if len(matches) != 1:
            result.set_error(
                f"Destination influence is missing or not unique: {node}"
            )
            return result

        resolved_destinations.append(matches[0])

    raw_pairs: list[tuple[str, str]] = (
        [(src, resolved_destinations[0]) for src in resolved_sources]
        if len(resolved_destinations) == 1
        else list(zip(resolved_sources, resolved_destinations))
    )

    seen_sources: dict[str, str] = {}
    pairs: list[tuple[str, str]] = []
    for src, dst in raw_pairs:
        if src == dst:
            continue

        if src in seen_sources:
            if seen_sources[src] != dst:
                result.set_error(
                    f"Duplicate source influence mapped to multiple targets: {src}"
                )
                return result

            continue

        seen_sources[src] = dst
        pairs.append((src, dst))

    if not pairs:
        result.set_error("No valid influence pairs to replace.")
        return result

    result.set_value(pairs)
    return result


def replace_influences(
    nodes: list[str],
    sources: list[str],
    destinations: list[str],
) -> utils.Result:
    """Replaces or merges skin weights from source to destination influences.

    Supports full object and component inputs. Automatically adds missing
    destination influences to affected skinClusters, temporarily unlocks
    involved influences during transfer, and leaves source influences at zero
    weight without removing them.

    Args:
        nodes (list[str]): Target transform, shape, or component names.
        sources (list[str]): Source influence node names.
        destinations (list[str]): Destination influence node names.

    Returns:
        utils.Result: Result object recording replaced shapes, failures, or
            validation errors.
    """
    result: utils.Result = utils.Result()
    pairs_result: utils.DataResult[list[tuple[str, str]]] = (
        _resolve_influence_pairs(sources, destinations)
    )
    pairs: list[tuple[str, str]] = pairs_result.value()
    if not pairs:
        result.set_error(pairs_result.error())
        return result

    points_by_shape: dict[str, list[str]] = collect_points_by_shape(nodes)
    if not points_by_shape:
        result.set_error("No deformable objects or components found.")
        return result

    for shape, points in points_by_shape.items():
        skin_cluster: str = find_related_skin_cluster(shape)
        if not skin_cluster:
            result.add_failure(shape, "Could not find skinCluster")
            continue

        old_influences: list[str] = (
            cmds.skinCluster(skin_cluster, query=True, influence=True) or []  # type: ignore
        )
        if not old_influences:
            continue

        old_longs: list[str] = cmds.ls(*old_influences, long=True)
        old_long_to_idx: dict[str, int] = {
            long_name: idx for idx, long_name in enumerate(old_longs)
        }
        shape_pairs: list[tuple[str, str]] = [
            (src, dst) for src, dst in pairs if src in old_long_to_idx
        ]
        if not shape_pairs:
            continue

        point_weights: list[list[float]] = [
            cmds.skinPercent(skin_cluster, point, query=True, value=True)  # type: ignore
            for point in points
        ]
        active_pairs: list[tuple[str, str]] = [
            (src, dst)
            for src, dst in shape_pairs
            if any(
                weights[old_long_to_idx[src]] > 0.0 for weights in point_weights
            )
        ]
        if not active_pairs:
            continue

        missing_dsts: list[str] = list(
            dict.fromkeys(
                dst for _, dst in active_pairs if dst not in old_long_to_idx
            )
        )
        if missing_dsts:
            cmds.skinCluster(
                skin_cluster,
                edit=True,
                dropoffRate=4.0,
                useGeometry=True,
                polySmoothness=0,
                nurbsSamples=10,
                lockWeights=False,
                weight=0.0,
                addInfluence=missing_dsts,
            )

        current_influences: list[str] = (
            cmds.skinCluster(skin_cluster, query=True, influence=True) or []  # type: ignore
        )
        current_longs: list[str] = cmds.ls(*current_influences, long=True)
        long_to_infl: dict[str, str] = dict(
            zip(current_longs, current_influences)
        )

        involved_longs: list[str] = list(
            dict.fromkeys(
                [src for src, _ in active_pairs]
                + [dst for _, dst in active_pairs]
            )
        )
        locked_attrs: list[str] = []
        for infl_long in involved_longs:
            lock_attr: str = f"{infl_long}.lockInfluenceWeights"
            if cmds.objExists(lock_attr) and cmds.getAttr(lock_attr):
                locked_attrs.append(lock_attr)
                cmds.setAttr(lock_attr, False)

        orig_nw: int = cmds.getAttr(f"{skin_cluster}.nw")
        orig_envelope: float = cmds.getAttr(f"{skin_cluster}.envelope")
        cmds.setAttr(f"{skin_cluster}.nw", 0)
        cmds.setAttr(f"{skin_cluster}.envelope", 0)

        replaced_count: int = 0
        try:
            for point, weights in zip(points, point_weights):
                removed_sources: set[str] = set()
                added: dict[str, float] = {}
                for src_long, dst_long in active_pairs:
                    src_weight: float = weights[old_long_to_idx[src_long]]
                    if src_weight <= 0.0:
                        continue

                    removed_sources.add(src_long)
                    added[dst_long] = added.get(dst_long, 0.0) + src_weight

                if not removed_sources:
                    continue

                touched: list[str] = list(
                    dict.fromkeys([*removed_sources, *added.keys()])
                )
                transform_values: list[tuple[str, float]] = []
                for infl_long in touched:
                    base: float = (
                        0.0
                        if infl_long in removed_sources
                        else (
                            weights[old_long_to_idx[infl_long]]
                            if infl_long in old_long_to_idx
                            else 0.0
                        )
                    )
                    transform_values.append(
                        (
                            long_to_infl[infl_long],
                            base + added.get(infl_long, 0.0),
                        )
                    )

                cmds.skinPercent(
                    skin_cluster,
                    point,
                    normalize=False,
                    relative=False,
                    transformValue=transform_values,
                )
                replaced_count += 1

        finally:
            for lock_attr in locked_attrs:
                cmds.setAttr(lock_attr, True)

            cmds.setAttr(f"{skin_cluster}.envelope", orig_envelope)
            cmds.setAttr(f"{skin_cluster}.nw", orig_nw)

        if replaced_count:
            result.add_info(shape, "Replaced influences")

    return result
