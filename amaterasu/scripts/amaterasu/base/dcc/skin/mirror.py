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
"""Provides skin weight mirroring utilities for Maya."""

from __future__ import annotations

from maya import cmds

from amaterasu.base import utils
from amaterasu.base.dcc.skin.node import (
    collect_points_by_shape,
    ensure_destination_skin_cluster,
    find_related_skin_cluster,
)

MIRROR_MODES: tuple[str, str, str] = ("XY", "YZ", "XZ")


def mirror_skin_weight(
    src: str,
    dst: str,
    across: int,
    direction: bool,
) -> utils.Result:
    """Mirrors skin weights from a source object to a destination object.

    Automatically binds the destination object using the source skinCluster
    settings if it is not yet bound.

    Args:
        src (str): The source skinned transform node name.
        dst (str): The destination transform node name.
        across (int): The mirror plane index (0: XY, 1: YZ, 2: XZ).
        direction (bool): True to mirror from positive to negative, False for
            negative to positive.

    Returns:
        utils.Result: Result object recording any validation or mirroring
            errors.
    """
    result: utils.Result = utils.Result()
    original_selection: list[str] = cmds.ls(selection=True)
    src_shapes: list[str] = (
        cmds.listRelatives(src, shapes=True, noIntermediate=True, path=True)
        or []
    )
    if not src_shapes:
        result.set_error(f"Source object has no shape: {src}")
        return result

    src_skin_cluster: str = find_related_skin_cluster(src_shapes[0])
    if not src_skin_cluster:
        result.set_error(f"Source object has no skinCluster: {src}")
        return result

    dst_shapes: list[str] = (
        cmds.listRelatives(dst, shapes=True, noIntermediate=True, path=True)
        or []
    )
    if not dst_shapes:
        result.set_error(f"Destination object has no shape: {dst}")
        return result

    dst_skin_cluster: str = find_related_skin_cluster(dst_shapes[0])
    if not dst_skin_cluster:
        dst_skin_cluster = ensure_destination_skin_cluster(
            src_skin_cluster, dst
        )
        if not dst_skin_cluster:
            result.set_error(f"Destination object has no skinCluster: {dst}")
            return result

    cmds.copySkinWeights(
        sourceSkin=src_skin_cluster,
        destinationSkin=dst_skin_cluster,
        mirrorMode=MIRROR_MODES[across],
        mirrorInverse=(not direction),
        surfaceAssociation="closestPoint",
        influenceAssociation=["label", "closestJoint", "oneToOne"],
        normalize=True,
        noMirror=False,
    )

    if original_selection:
        cmds.select(*original_selection, replace=True)

    return result


def mirror_component_skin_weights(
    components: list[str],
    across: int,
    direction: bool,
    src: str | None = None,
) -> utils.Result:
    """Mirrors skin weights on the specified deformable components.

    Supports vertex, edge, face, CV, and lattice point components. When a
    source transform is provided, mirrors weights from the source object onto
    the specified components and automatically binds unbound destinations.

    Args:
        components (list[str]): Target component names to mirror.
        across (int): The mirror plane index (0: XY, 1: YZ, 2: XZ).
        direction (bool): True to mirror from positive to negative, False for
            negative to positive.
        src (str | None, optional): Optional source transform node name for
            cross-mesh component mirroring. Defaults to None.

    Returns:
        utils.Result: Result object recording any validation errors or
            per-shape failures.
    """
    result: utils.Result = utils.Result()
    points_by_shape: dict[str, list[str]] = collect_points_by_shape(components)
    if not points_by_shape:
        result.set_error("No deformable components found to mirror.")
        return result

    src_shape: str = ""
    src_skin_cluster: str = ""
    if src:
        src_shapes: list[str] = (
            cmds.listRelatives(
                src, shapes=True, noIntermediate=True, fullPath=True
            )
            or []
        )
        if not src_shapes:
            result.set_error(f"Source object has no shape node: {src}")
            return result

        src_shape = src_shapes[0]
        src_skin_cluster = find_related_skin_cluster(src_shape)
        if not src_skin_cluster:
            result.set_error(f"Source object has no skinCluster: {src}")
            return result

    original_selection: list[str] = cmds.ls(selection=True)
    try:
        for shape, points in points_by_shape.items():
            dst_skin_cluster: str = find_related_skin_cluster(shape)
            if not dst_skin_cluster:
                if not src_skin_cluster:
                    result.add_failure(shape, "Could not find skinCluster.")
                    continue

                parents: list[str] = (
                    cmds.listRelatives(shape, parent=True, fullPath=True) or []
                )
                if not parents:
                    continue

                dst_skin_cluster = ensure_destination_skin_cluster(
                    src_skin_cluster, parents[0]
                )
                if not dst_skin_cluster:
                    continue

            if src and shape != src_shape:
                cmds.select(src, *points, replace=True)
            else:
                cmds.select(*points, replace=True)

            cmds.copySkinWeights(
                mirrorMode=MIRROR_MODES[across],
                mirrorInverse=(not direction),
                surfaceAssociation="closestPoint",
                influenceAssociation=["label", "closestJoint", "oneToOne"],
                normalize=True,
                noMirror=False,
            )

    finally:
        if original_selection:
            cmds.select(*original_selection, replace=True)

        else:
            cmds.select(clear=True)

    return result
