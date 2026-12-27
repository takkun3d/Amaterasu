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
"""Provides skin weight editing and evaluation utilities for Maya."""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal

from maya import cmds

from amaterasu.base import utils
from amaterasu.base.dcc.selection import get_soft_selection_weights
from amaterasu.base.dcc.skin.node import (
    collect_points_by_shape,
    find_related_skin_cluster,
)


def _average_points_weights(skin_cluster: str, points: list[str]) -> bool:
    """Applies the average weight of the given points back to all of them.

    Preserves locked influence weights on each point and distributes the
    remaining weight proportionally across active unlocked influences without
    leaking to unrelated influences.

    Args:
        skin_cluster (str): The target skinCluster node name.
        points (list[str]): Flattened component names belonging to the skin.

    Returns:
        bool: True if weights were updated, False otherwise.
    """
    if len(points) < 2:
        return False

    influences: list[str] = (
        cmds.skinCluster(skin_cluster, query=True, influence=True) or []  # type: ignore
    )
    if not influences:
        return False

    locked_flags: list[bool] = [
        bool(
            cmds.objExists(f"{infl}.lockInfluenceWeights")
            and cmds.getAttr(f"{infl}.lockInfluenceWeights")
        )
        for infl in influences
    ]

    point_weights: list[list[float]] = []
    unlocked_totals: list[float] = [0.0] * len(influences)
    for point in points:
        weights: list[float] = cmds.skinPercent(
            skin_cluster,
            point,
            query=True,
            value=True,
        )  # type: ignore
        point_weights.append(weights)
        for idx, weight in enumerate(weights):
            if not locked_flags[idx] and weight > 0.0:
                unlocked_totals[idx] += weight

    active_unlocked: list[tuple[int, float]] = [
        (idx, total) for idx, total in enumerate(unlocked_totals) if total > 0.0
    ]
    if not active_unlocked:
        return False

    active_sum: float = sum(total for _, total in active_unlocked)
    ratios: list[tuple[int, float]] = [
        (idx, total / active_sum) for idx, total in active_unlocked
    ]
    has_locked: bool = any(locked_flags)

    orig_nw: int = cmds.getAttr(f"{skin_cluster}.nw")
    orig_envelope: float = cmds.getAttr(f"{skin_cluster}.envelope")
    cmds.setAttr(f"{skin_cluster}.nw", 0)
    cmds.setAttr(f"{skin_cluster}.envelope", 0)

    try:
        if not has_locked:
            transform_values: list[tuple[str, float]] = [
                (influences[idx], ratio) for idx, ratio in ratios
            ]
            for point in points:
                cmds.skinPercent(
                    skin_cluster,
                    point,
                    normalize=False,
                    relative=False,
                    transformValue=transform_values,
                )

        else:
            for point, weights in zip(points, point_weights):
                locked_sum: float = sum(
                    weight
                    for weight, is_locked in zip(weights, locked_flags)
                    if is_locked
                )
                available: float = max(0.0, 1.0 - locked_sum)
                transform_values = [
                    (influences[idx], available * ratio)
                    for idx, ratio in ratios
                ]
                cmds.skinPercent(
                    skin_cluster,
                    point,
                    normalize=False,
                    relative=False,
                    transformValue=transform_values,
                )

    finally:
        cmds.setAttr(f"{skin_cluster}.envelope", orig_envelope)
        cmds.setAttr(f"{skin_cluster}.nw", orig_nw)

    return True


def average_skin_weights(nodes: list[str]) -> utils.Result:
    """Averages skin weights across target components per skinned shape.

    Supports vertex, edge, face, CV, lattice point, and full object inputs.

    Args:
        nodes (list[str]): Transform, shape, or component names.

    Returns:
        utils.Result: Result object recording averaged shapes, per-shape
            failures, or validation errors.
    """
    result: utils.Result = utils.Result()
    points_by_shape: dict[str, list[str]] = collect_points_by_shape(nodes)
    if not points_by_shape:
        result.set_error("No deformable objects or components found.")
        return result

    for shape, points in points_by_shape.items():
        if len(points) < 2:
            result.add_failure(shape, "Select at least two points to average.")
            continue

        skin_cluster: str = find_related_skin_cluster(shape)
        if not skin_cluster:
            result.add_failure(shape, "Could not find skinCluster.")
            continue

        if _average_points_weights(skin_cluster, points):
            result.add_info(shape, "Averaged skin weights.")

    return result


def _round_weight_values(
    weights: list[float],
    locked_flags: list[bool],
    decimals: int,
) -> list[tuple[int, float]]:
    """Rounds active unlocked weights while preserving total weight of 1.0.

    Only influences with non-zero weights and unlocked status are modified.
    Any rounding remainder is absorbed by the largest active unlocked
    influence so unrelated influences never receive leaked weights.

    Args:
        weights (list[float]): Current influence weight values for a point.
        locked_flags (list[bool]): Lock status corresponding to each influence.
        decimals (int): Number of decimal places to round to.

    Returns:
        list[tuple[int, float]]: List of (influence_index, rounded_weight)
            pairs for active unlocked influences.
    """
    quant: Decimal = Decimal(1) if decimals <= 0 else Decimal(f"1e-{decimals}")
    locked_sum: Decimal = Decimal(0)
    active_unlocked: list[tuple[int, Decimal]] = []

    for idx, (weight, is_locked) in enumerate(zip(weights, locked_flags)):
        dec_weight: Decimal = Decimal(str(weight))
        if is_locked:
            locked_sum += dec_weight
        elif weight > 0.0:
            active_unlocked.append((idx, dec_weight))

    if not active_unlocked:
        return []

    target_sum: Decimal = max(Decimal(0), Decimal(1) - locked_sum)
    rounded: dict[int, Decimal] = {
        idx: val.quantize(quant, rounding=ROUND_HALF_UP)
        for idx, val in active_unlocked
    }

    diff: Decimal = target_sum - sum(rounded.values(), Decimal(0))
    if diff != Decimal(0):
        ordered_indices: list[int] = [
            idx
            for idx, _ in sorted(
                active_unlocked, key=lambda pair: pair[1], reverse=True
            )
        ]
        if diff > Decimal(0):
            rounded[ordered_indices[0]] += diff

        else:
            remaining: Decimal = -diff
            for idx in ordered_indices:
                if remaining <= Decimal(0):
                    break

                deduction: Decimal = min(rounded[idx], remaining)
                rounded[idx] -= deduction
                remaining -= deduction

    return [(idx, float(val)) for idx, val in rounded.items()]


def round_skin_weights(nodes: list[str], decimals: int = 3) -> utils.Result:
    """Rounds skin weights to the specified decimal places without leaking.

    Supports both full object and component inputs. Only unlocked influences
    with existing non-zero weights are adjusted, and any remainder is absorbed
    into the strongest active influence.

    Args:
        nodes (list[str]): Transform, shape, or component names.
        decimals (int, optional): Number of decimal places to round to.
            Defaults to 3.

    Returns:
        utils.Result: Result object recording rounded shapes, per-shape
            failures, or validation errors.
    """
    result: utils.Result = utils.Result()
    points_by_shape: dict[str, list[str]] = collect_points_by_shape(nodes)
    if not points_by_shape:
        result.set_error("No deformable objects or components found.")
        return result

    for shape, points in points_by_shape.items():
        skin_cluster: str = find_related_skin_cluster(shape)
        if not skin_cluster:
            result.add_failure(shape, "Could not find skinCluster.")
            continue

        influences: list[str] = (
            cmds.skinCluster(skin_cluster, query=True, influence=True) or []  # type: ignore
        )
        if not influences:
            continue

        locked_flags: list[bool] = [
            bool(
                cmds.objExists(f"{infl}.lockInfluenceWeights")
                and cmds.getAttr(f"{infl}.lockInfluenceWeights")
            )
            for infl in influences
        ]

        orig_nw: int = cmds.getAttr(f"{skin_cluster}.nw")
        orig_envelope: float = cmds.getAttr(f"{skin_cluster}.envelope")
        cmds.setAttr(f"{skin_cluster}.nw", 0)
        cmds.setAttr(f"{skin_cluster}.envelope", 0)

        try:
            for point in points:
                weights: list[float] = cmds.skinPercent(
                    skin_cluster, point, query=True, value=True
                )  # type: ignore
                updates: list[tuple[int, float]] = _round_weight_values(
                    weights, locked_flags, decimals
                )
                if not updates:
                    continue

                transform_values: list[tuple[str, float]] = [
                    (influences[idx], value) for idx, value in updates
                ]
                cmds.skinPercent(
                    skin_cluster,
                    point,
                    normalize=False,
                    relative=False,
                    transformValue=transform_values,
                )

        finally:
            cmds.setAttr(f"{skin_cluster}.envelope", orig_envelope)
            cmds.setAttr(f"{skin_cluster}.nw", orig_nw)

        result.add_info(shape, f"Rounded skin weights ({decimals} decimals)")

    return result


def _clamp_weight_values(
    weights: list[float],
    locked_flags: list[bool],
    max_influences: int,
) -> tuple[list[tuple[int, float]], bool]:
    """Clamps active weights to max_influences while preserving locked weights.

    Drops the smallest unlocked influences exceeding the allowed count and
    renormalizes the remaining unlocked influences within the unlocked budget.

    Args:
        weights (list[float]): Current influence weight values for a point.
        locked_flags (list[bool]): Lock status corresponding to each influence.
        max_influences (int): Maximum allowed non-zero influences.

    Returns:
        tuple[list[tuple[int, float]], bool]: A tuple containing:
            - List of (influence_index, clamped_weight) updates, or empty if no
              change is required.
            - True if the point could not be clamped due to locked influences,
              False otherwise.
    """
    active_locked: list[tuple[int, float]] = []
    active_unlocked: list[tuple[int, float]] = []
    for idx, (weight, is_locked) in enumerate(zip(weights, locked_flags)):
        if weight <= 0.0:
            continue

        if is_locked:
            active_locked.append((idx, weight))
        else:
            active_unlocked.append((idx, weight))

    if len(active_locked) + len(active_unlocked) <= max_influences:
        return [], False

    allowed_unlocked: int = max_influences - len(active_locked)
    if allowed_unlocked <= 0:
        return [], True

    sorted_unlocked: list[tuple[int, float]] = sorted(
        active_unlocked, key=lambda pair: pair[1], reverse=True
    )
    kept_unlocked: list[tuple[int, float]] = sorted_unlocked[:allowed_unlocked]
    dropped_unlocked: list[tuple[int, float]] = sorted_unlocked[
        allowed_unlocked:
    ]

    locked_sum: float = sum(weight for _, weight in active_locked)
    available: float = max(0.0, 1.0 - locked_sum)
    kept_sum: float = sum(weight for _, weight in kept_unlocked)
    if kept_sum <= 0.0:
        return [], False

    updates: list[tuple[int, float]] = []
    distributed_sum: float = 0.0
    for idx, weight in kept_unlocked[1:]:
        scaled: float = available * (weight / kept_sum)
        distributed_sum += scaled
        updates.append((idx, scaled))

    # Assign remainder to the strongest kept influence for exact normalization.
    top_idx: int = kept_unlocked[0][0]
    updates.insert(0, (top_idx, max(0.0, available - distributed_sum)))

    for idx, _ in dropped_unlocked:
        updates.append((idx, 0.0))

    return updates, False


def limit_max_influences(
    nodes: list[str],
    max_influences: int | None = 4,
) -> utils.Result:
    """Clamps skin weights to a maximum number of non-zero influences.

    Supports both full object and component inputs. Preserves locked
    influences and renormalizes only the remaining unlocked influences
    without leaking weights to unrelated influences.

    Args:
        nodes (list[str]): Transform, shape, or component names.
        max_influences (int | None, optional): Maximum allowed non-zero
            influences. When None, reads maxInfluences from each skinCluster.
            Defaults to 4.

    Returns:
        utils.Result: Result object recording clamped shapes, skipped locked
            points, or validation errors.
    """
    result: utils.Result = utils.Result()
    if max_influences is not None and max_influences < 1:
        result.set_error("Max influences must be at least 1.")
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

        influences: list[str] = (
            cmds.skinCluster(skin_cluster, query=True, influence=True) or []  # type: ignore
        )
        if not influences:
            continue

        limit: int = (
            max(1, int(cmds.getAttr(f"{skin_cluster}.mi")))
            if max_influences is None
            else max_influences
        )
        locked_flags: list[bool] = [
            bool(
                cmds.objExists(f"{infl}.lockInfluenceWeights")
                and cmds.getAttr(f"{infl}.lockInfluenceWeights")
            )
            for infl in influences
        ]

        orig_nw: int = cmds.getAttr(f"{skin_cluster}.nw")
        orig_envelope: float = cmds.getAttr(f"{skin_cluster}.envelope")
        cmds.setAttr(f"{skin_cluster}.nw", 0)
        cmds.setAttr(f"{skin_cluster}.envelope", 0)

        clamped_count: int = 0
        locked_skipped: int = 0
        try:
            for point in points:
                weights: list[float] = cmds.skinPercent(
                    skin_cluster, point, query=True, value=True
                )  # type: ignore

                updates: list[tuple[int, float]]
                skipped_by_lock: bool
                updates, skipped_by_lock = _clamp_weight_values(
                    weights, locked_flags, limit
                )
                if skipped_by_lock:
                    locked_skipped += 1
                    continue

                if not updates:
                    continue

                transform_values: list[tuple[str, float]] = [
                    (influences[idx], value) for idx, value in updates
                ]
                cmds.skinPercent(
                    skin_cluster,
                    point,
                    normalize=False,
                    relative=False,
                    transformValue=transform_values,
                )
                clamped_count += 1

        finally:
            cmds.setAttr(f"{skin_cluster}.envelope", orig_envelope)
            cmds.setAttr(f"{skin_cluster}.nw", orig_nw)

        if locked_skipped:
            result.add_failure(
                shape,
                f"Skipped {locked_skipped} point(s) due to locked influences",
            )
            continue

        result.add_info(
            shape,
            f"Clamped {clamped_count} point(s) to max {limit} influence(s)",
        )

    return result


def exceeding_max_influences(
    nodes: list[str],
    max_influences: int | None = 4,
) -> utils.DataResult[list[str]]:
    """Finds deformable points whose non-zero influences exceed the limit.

    Args:
        nodes (list[str]): Transform, shape, or component names.
        max_influences (int | None, optional): Maximum allowed non-zero
            influences. When None, reads maxInfluences from each skinCluster.
            Defaults to 4.

    Returns:
        utils.DataResult[list[str]]: DataResult containing component names
            exceeding the limit, or an empty list with an error or failure
            record.
    """
    result: utils.DataResult[list[str]] = utils.DataResult([])
    if max_influences is not None and max_influences < 1:
        result.set_error("Max influences must be at least 1.")
        return result

    points_by_shape: dict[str, list[str]] = collect_points_by_shape(nodes)
    if not points_by_shape:
        result.set_error("No deformable objects or components found.")
        return result

    exceeding: list[str] = []
    for shape, points in points_by_shape.items():
        skin_cluster: str = find_related_skin_cluster(shape)
        if not skin_cluster:
            result.add_failure(shape, "Could not find skinCluster.")
            continue

        limit: int = (
            max(1, int(cmds.getAttr(f"{skin_cluster}.mi")))
            if max_influences is None
            else max_influences
        )
        for point in points:
            weights: list[float] = cmds.skinPercent(
                skin_cluster, point, query=True, value=True
            )  # type: ignore
            active_count: int = sum(1 for weight in weights if weight > 0.0)
            if active_count > limit:
                exceeding.append(point)

    if not exceeding:
        result.set_error("No points exceed the max influence limit.")
        return result

    result.set_value(exceeding)
    return result


def _compute_soft_selection_weight_updates(
    weights: list[float],
    locked_flags: list[bool],
    target_idx: int,
    soft_weight: float,
    strength: float,
    mode: int,
) -> tuple[list[tuple[int, float]], bool]:
    """Computes weight updates for a single point from soft selection.

    Preserves other locked influences and rescales only active unlocked
    influences so unrelated zero-weight influences never receive leaked weight.

    Args:
        weights (list[float]): Current influence weight values for the point.
        locked_flags (list[bool]): Lock status corresponding to each influence.
        target_idx (int): Index of the target influence receiving weights.
        soft_weight (float): Soft selection falloff value (0.0 to 1.0).
        strength (float): Weight multiplier value (0.0 to 1.0).
        mode (int): Assignment mode (0: Replace, 1: Add).

    Returns:
        tuple[list[tuple[int, float]], bool]: A tuple containing:
            - List of (influence_index, new_weight) updates, or empty if no
              change is required.
            - True if the point was skipped because remaining weight could not
              be redistributed without leaking, False otherwise.
    """
    if soft_weight <= 0.0:
        return [], False

    delta: float = soft_weight * strength
    if mode == 1 and delta <= 0.0:
        return [], False

    other_locked_sum: float = 0.0
    other_unlocked: list[tuple[int, float]] = []
    for idx, (val, is_locked) in enumerate(zip(weights, locked_flags)):
        if idx == target_idx or val <= 0.0:
            continue

        if is_locked:
            other_locked_sum += val
        else:
            other_unlocked.append((idx, val))

    available: float = max(0.0, 1.0 - other_locked_sum)
    current_target: float = weights[target_idx]
    desired: float = (
        min(available, current_target + delta)
        if mode == 1
        else min(available, delta)
    )
    if abs(desired - current_target) <= 1e-7:
        return [], False

    remaining: float = max(0.0, available - desired)
    other_unlocked_sum: float = sum(val for _, val in other_unlocked)

    if remaining > 1e-6 and other_unlocked_sum <= 0.0:
        return [], True

    updates: list[tuple[int, float]] = [(target_idx, desired)]
    if other_unlocked:
        if remaining <= 0.0:
            for idx, _ in other_unlocked:
                updates.append((idx, 0.0))
        else:
            ordered_others: list[tuple[int, float]] = sorted(
                other_unlocked, key=lambda pair: pair[1], reverse=True
            )
            distributed: float = 0.0
            for idx, val in ordered_others[1:]:
                scaled: float = remaining * (val / other_unlocked_sum)
                distributed += scaled
                updates.append((idx, scaled))

            top_idx: int = ordered_others[0][0]
            updates.append((top_idx, max(0.0, remaining - distributed)))

    return updates, False


def assign_soft_selection_weights(
    influence: str,
    mode: int = 0,
    weight: float = 1.0,
) -> utils.Result:
    """Assigns skin weights to a target influence using soft selection falloff.

    Automatically adds the target influence to affected skinClusters if
    missing, preserves other locked influences without leaking to unrelated
    influences, and temporarily unlocks the target influence if locked.

    Args:
        influence (str): The target influence node name.
        mode (int, optional): Assignment mode (0: Replace, 1: Add).
            Defaults to 0.
        weight (float, optional): Weight multiplier applied to soft selection
            falloff values (0.0 to 1.0). Defaults to 1.0.

    Returns:
        utils.Result: Result object recording any validation errors or
            per-shape failures.
    """
    result: utils.Result = utils.Result()
    matches: list[str] = (
        cmds.ls(influence, long=True) or [] if "." not in influence else []
    )
    if len(matches) != 1:
        result.set_error(
            f"Target influence is missing or not unique: {influence}"
        )
        return result

    target_long: str = matches[0]
    weights_by_shape: dict[str, dict[str, float]] = get_soft_selection_weights()
    if not weights_by_shape:
        result.set_error("Select deformable components with soft selection.")
        return result

    for shape, point_weights in weights_by_shape.items():
        skin_cluster: str = find_related_skin_cluster(shape)
        if not skin_cluster:
            result.add_failure(shape, "Could not find skinCluster.")
            continue

        influences: list[str] = (
            cmds.skinCluster(skin_cluster, query=True, influence=True) or []  # type: ignore
        )
        infl_longs: list[str] = (
            cmds.ls(*influences, long=True) if influences else []
        )
        if target_long not in infl_longs:
            cmds.skinCluster(
                skin_cluster,
                edit=True,
                dropoffRate=4.0,
                useGeometry=True,
                polySmoothness=0,
                nurbsSamples=10,
                lockWeights=False,
                weight=0.0,
                addInfluence=[target_long],
            )
            influences = (
                cmds.skinCluster(skin_cluster, query=True, influence=True) or []  # type: ignore
            )
            infl_longs = cmds.ls(*influences, long=True)

        if target_long not in infl_longs:
            continue

        target_idx: int = infl_longs.index(target_long)
        locked_flags: list[bool] = [
            bool(
                cmds.objExists(f"{infl}.lockInfluenceWeights")
                and cmds.getAttr(f"{infl}.lockInfluenceWeights")
            )
            for infl in influences
        ]

        target_lock_attr: str = f"{target_long}.lockInfluenceWeights"
        relock_target: bool = False
        if cmds.objExists(target_lock_attr) and cmds.getAttr(target_lock_attr):
            cmds.setAttr(target_lock_attr, False)
            relock_target = True

        orig_nw: int = cmds.getAttr(f"{skin_cluster}.nw")
        orig_envelope: float = cmds.getAttr(f"{skin_cluster}.envelope")
        cmds.setAttr(f"{skin_cluster}.nw", 0)
        cmds.setAttr(f"{skin_cluster}.envelope", 0)

        updated_count: int = 0
        skipped_count: int = 0
        try:
            for point, soft_w in point_weights.items():
                current_weights: list[float] = cmds.skinPercent(
                    skin_cluster, point, query=True, value=True
                )  # type: ignore
                updates: list[tuple[int, float]]
                skipped: bool
                updates, skipped = _compute_soft_selection_weight_updates(
                    current_weights,
                    locked_flags,
                    target_idx,
                    soft_w,
                    weight,
                    mode,
                )
                if skipped:
                    skipped_count += 1
                    continue

                if not updates:
                    continue

                transform_values: list[tuple[str, float]] = [
                    (influences[idx], val) for idx, val in updates
                ]
                cmds.skinPercent(
                    skin_cluster,
                    point,
                    normalize=False,
                    relative=False,
                    transformValue=transform_values,
                )
                updated_count += 1

        finally:
            if relock_target:
                cmds.setAttr(target_lock_attr, True)

            cmds.setAttr(f"{skin_cluster}.envelope", orig_envelope)
            cmds.setAttr(f"{skin_cluster}.nw", orig_nw)

        if skipped_count:
            result.add_failure(
                shape,
                f"Skipped {skipped_count} point(s) with no unlocked fallback influence.",
            )

    return result
