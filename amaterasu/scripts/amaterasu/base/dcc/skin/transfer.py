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
"""Provides skin weight transfer utilities for Maya."""

from __future__ import annotations

from maya import cmds

from amaterasu.base import utils
from amaterasu.base.dcc.mesh.component import get_index
from amaterasu.base.dcc.mesh.vertex import closest_vertex_ids
from amaterasu.base.dcc.skin.node import (
    collect_points_by_shape,
    ensure_destination_skin_cluster,
    find_related_skin_cluster,
)


def _split_transfer_destinations(
    dsts: list[str],
) -> tuple[list[str], dict[str, list[str]]]:
    """Splits destination entries into full transforms and per-shape points.

    Args:
        dsts (list[str]): Destination transform, shape, or component names
            (compressed ranges such as ``mesh.vtx[0:10]`` are supported).

    Returns:
        tuple[list[str], dict[str, list[str]]]: A tuple of:
            - Deduplicated list of full-object transform paths.
            - Mapping of full shape paths to flattened component lists.
    """
    full_objects: list[str] = []
    component_items: list[str] = []

    for item in dsts:
        expanded: list[str] = cmds.ls(item, flatten=True)
        if not expanded:
            continue

        for entry in expanded:
            if "." in entry:
                component_items.append(entry)
            else:
                full_objects.append(entry)

    unique_objects: list[str] = list(dict.fromkeys(full_objects))
    points_by_shape: dict[str, list[str]] = (
        collect_points_by_shape(component_items) if component_items else {}
    )
    return unique_objects, points_by_shape


def transfer_skin_weight(src: str, dsts: list[str]) -> utils.Result:
    """Transfers skin weights from a source object to destinations.

    Supports both full transform objects and deformable components (vertices,
    edges, faces, CVs, lattice points). Automatically binds unbound targets.

    Args:
        src (str): The source skinned transform node name.
        dsts (list[str]): Destination transform or component names.

    Returns:
        utils.Result: Result object recording transferred targets or
            validation errors.
    """
    result: utils.Result = utils.Result()
    shapes: list[str] = (
        cmds.listRelatives(src, shapes=True, noIntermediate=True, path=True)
        or []
    )
    if not shapes:
        result.set_error(f"Source object has no shape node: {src}")
        return result

    src_skin_cluster: str = find_related_skin_cluster(shapes[0])
    if not src_skin_cluster:
        result.set_error(f"Source object has no skinCluster: {src}")
        return result

    full_objects: list[str]
    points_by_shape: dict[str, list[str]]
    full_objects, points_by_shape = _split_transfer_destinations(dsts)
    if not full_objects and not points_by_shape:
        result.set_error("No valid destination objects or components found.")
        return result

    original_selection: list[str] = cmds.ls(selection=True)
    try:
        for dst in full_objects:
            dst_skin_cluster: str = ensure_destination_skin_cluster(
                src_skin_cluster, dst
            )
            if not dst_skin_cluster:
                continue

            cmds.copySkinWeights(
                sourceSkin=src_skin_cluster,
                destinationSkin=dst_skin_cluster,
                surfaceAssociation="closestPoint",
                influenceAssociation=["name", "closestJoint", "oneToOne"],
                normalize=True,
                noMirror=True,
            )
            result.add_info(dst, f"Transferred skin weights: {src}")

        for shape, points in points_by_shape.items():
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

            cmds.select(src, *points, replace=True)
            cmds.copySkinWeights(
                surfaceAssociation="closestPoint",
                influenceAssociation=["name", "closestJoint", "oneToOne"],
                normalize=True,
                noMirror=True,
            )
            result.add_info(
                shape,
                f"Transferred component skin weights: {src} ({len(points)} point(s))",
            )

    finally:
        if original_selection:
            cmds.select(*original_selection, replace=True)
        else:
            cmds.select(clear=True)

    return result


def _extract_vertex_indices(points: list[str]) -> set[int]:
    """Extracts integer vertex indices from poly vertex component names.

    Args:
        points (list[str]): Flattened component names.

    Returns:
        set[int]: Set of vertex indices.
    """
    indices: set[int] = set()
    for point in points:
        if ".vtx[" not in point:
            continue

        idx: int = get_index(point)
        if idx >= 0:
            indices.add(idx)

    return indices


def masked_transfer_skin_weight(
    srcs: list[str],
    dsts: list[str],
    threshold: float,
) -> utils.Result:
    """Transfers skin weights only to vertices within a proximity threshold.

    Supports both full object and component destinations. Uses component
    selection without sourceSkin/destinationSkin flags so Maya restricts
    copySkinWeights strictly to the masked destination vertices.

    Args:
        srcs (list[str]): Source skinned transform node names.
        dsts (list[str]): Destination transform or component names.
        threshold (float): Maximum distance from a source surface to include
            a destination vertex.

    Returns:
        utils.Result: Result object recording any validation errors or
            per-target failures.
    """
    result: utils.Result = utils.Result()

    full_objects: list[str]
    points_by_shape: dict[str, list[str]]
    full_objects, points_by_shape = _split_transfer_destinations(dsts)
    if not full_objects and not points_by_shape:
        result.set_error("No valid destination objects or components found.")
        return result

    original_selection: list[str] = cmds.ls(selection=True)
    targets: list[tuple[str, set[int] | None]] = []
    for dst in full_objects:
        dst_shapes: list[str] = (
            cmds.listRelatives(dst, shapes=True, noIntermediate=True, path=True)
            or []
        )
        if not dst_shapes or cmds.nodeType(dst_shapes[0]) != "mesh":
            result.add_failure(dst, "Destination has no mesh shape.")
            continue

        targets.append((dst, None))

    for shape, points in points_by_shape.items():
        if cmds.nodeType(shape) != "mesh":
            result.add_failure(shape, "Proximity transfer requires a mesh.")
            continue

        parents: list[str] = (
            cmds.listRelatives(shape, parent=True, fullPath=True) or []
        )
        if not parents:
            continue

        point_indices: set[int] = _extract_vertex_indices(points)
        if point_indices:
            targets.append((parents[0], point_indices))

    if not targets:
        return result

    try:
        cmds.select(clear=True)
        for src in srcs:
            src_shapes: list[str] = (
                cmds.listRelatives(
                    src, shapes=True, noIntermediate=True, path=True
                )
                or []
            )
            if not src_shapes or cmds.nodeType(src_shapes[0]) != "mesh":
                continue

            src_skin_cluster: str = find_related_skin_cluster(src_shapes[0])
            if not src_skin_cluster:
                result.add_failure(src, "Source object has no skinCluster")
                continue

            for dst_node, allowed_indices in targets:
                masked_vertices: list[str] = closest_vertex_ids(
                    src, dst_node, threshold
                )
                if allowed_indices is not None:
                    masked_vertices = [
                        vtx
                        for vtx in masked_vertices
                        if get_index(vtx) in allowed_indices
                    ]

                if not masked_vertices:
                    result.add_failure(dst_node, "No vertices within threshold")
                    continue

                dst_skin_cluster: str = ensure_destination_skin_cluster(
                    src_skin_cluster, dst_node
                )
                if not dst_skin_cluster:
                    continue

                cmds.select(src, *masked_vertices, replace=True)
                cmds.copySkinWeights(
                    surfaceAssociation="closestPoint",
                    influenceAssociation=["name", "closestJoint", "oneToOne"],
                    normalize=True,
                    noMirror=True,
                )

    finally:
        if original_selection:
            cmds.select(*original_selection, replace=True)
        else:
            cmds.select(clear=True)

    return result


def masked_transfer_vertices(
    srcs: list[str],
    dsts: list[str],
    threshold: float,
) -> utils.DataResult[list[str]]:
    """Finds destination vertices that fall within the proximity threshold.

    Supports both full object and component destinations. When components are
    specified, restricts matches to vertices within those components.

    Args:
        srcs (list[str]): Source transform node names.
        dsts (list[str]): Destination transform or component names.
        threshold (float): Maximum world-space distance to include a vertex.

    Returns:
        utils.DataResult[list[str]]: DataResult containing deduplicated
            destination vertex component names within the threshold, or an
            empty list with an error or failure record.
    """
    result: utils.DataResult[list[str]] = utils.DataResult([])

    full_objects: list[str]
    points_by_shape: dict[str, list[str]]
    full_objects, points_by_shape = _split_transfer_destinations(dsts)
    if not full_objects and not points_by_shape:
        result.set_error("No valid destination objects or components found.")
        return result

    valid_srcs: list[str] = []
    for src in srcs:
        src_shapes: list[str] = (
            cmds.listRelatives(src, shapes=True, noIntermediate=True, path=True)
            or []
        )
        if src_shapes and cmds.nodeType(src_shapes[0]) == "mesh":
            valid_srcs.append(src)

    matched_vertices: list[str] = []
    for dst in full_objects:
        dst_shapes: list[str] = (
            cmds.listRelatives(dst, shapes=True, noIntermediate=True, path=True)
            or []
        )
        if not dst_shapes or cmds.nodeType(dst_shapes[0]) != "mesh":
            result.add_failure(dst, "Destination has no mesh shape.")
            continue

        for src in valid_srcs:
            matched_vertices.extend(closest_vertex_ids(src, dst, threshold))

    for shape, points in points_by_shape.items():
        if cmds.nodeType(shape) != "mesh":
            result.add_failure(shape, "Proximity transfer requires a mesh.")
            continue

        parents: list[str] = (
            cmds.listRelatives(shape, parent=True, fullPath=True) or []
        )
        if not parents:
            continue

        allowed_indices: set[int] = _extract_vertex_indices(points)
        if not allowed_indices:
            continue

        for src in valid_srcs:
            for vtx in closest_vertex_ids(src, parents[0], threshold):
                if get_index(vtx) in allowed_indices:
                    matched_vertices.append(vtx)

    unique_vertices: list[str] = list(dict.fromkeys(matched_vertices))
    if not unique_vertices:
        result.set_error("No vertices within threshold.")
        return result

    result.set_value(unique_vertices)
    return result
