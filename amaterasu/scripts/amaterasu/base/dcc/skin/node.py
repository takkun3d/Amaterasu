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
"""Provides skinCluster node and deformable point utilities for Maya."""

from __future__ import annotations

from maya import cmds

from amaterasu.base.dcc.mesh.component import to_vertex


def find_related_skin_cluster(skin_object: str) -> str:
    """Finds the skinCluster node bound to the specified object.

    Args:
        skin_object (str): The transform or shape node name.

    Returns:
        str: The related skinCluster node name, or an empty string if none is
            found.
    """
    skin_shape: str = ""
    hidden_shape: str = ""

    cp_test: list[str] = (
        cmds.ls(skin_object, type="controlPoint", long=True) or []
    )
    if cp_test:
        skin_shape = cp_test[0]
    else:
        relatives: list[str] = (
            cmds.listRelatives(skin_object, shapes=True, fullPath=True) or []
        )
        for rel in relatives:
            if not cmds.ls(rel, type="controlPoint"):
                continue

            if cmds.getAttr(f"{rel}.intermediateObject"):
                continue

            if not cmds.getAttr(f"{rel}.visibility"):
                hidden_shape = rel
                continue

            skin_shape = rel
            break

    if not skin_shape:
        if not hidden_shape:
            return ""
        skin_shape = hidden_shape

    clusters: list[str] = cmds.ls(type="skinCluster")
    for cluster in clusters:
        geometries: list[str] = (
            cmds.skinCluster(cluster, query=True, geometry=True) or []  # type: ignore
        )
        if not geometries:
            continue

        long_geometries: list[str] = cmds.ls(*geometries, long=True)
        if skin_shape in long_geometries:
            return cluster

    return ""


def ensure_destination_skin_cluster(src_skin_cluster: str, dst: str) -> str:
    """Ensures the destination node has a skinCluster with matching influences.

    Creates a new skinCluster matching the source settings if none exists, and
    adds any missing influences from the source skinCluster.

    Args:
        src_skin_cluster (str): The source skinCluster node name.
        dst (str): The destination transform node name.

    Returns:
        str: The destination skinCluster node name, or an empty string if the
            destination has no shape node.
    """
    shapes: list[str] = (
        cmds.listRelatives(dst, shapes=True, noIntermediate=True, path=True)
        or []
    )
    if not shapes:
        return ""

    src_influences: list[str] = (
        cmds.skinCluster(src_skin_cluster, query=True, influence=True) or []  # type: ignore
    )
    dst_skin_cluster: str = find_related_skin_cluster(shapes[0])
    if not dst_skin_cluster:
        skinning_method: int = cmds.getAttr(f"{src_skin_cluster}.skm")
        dropoff_rate: float = cmds.getAttr(f"{src_skin_cluster}.dr")
        maintain_max_influences: int = cmds.getAttr(f"{src_skin_cluster}.mmi")
        max_influences: int = cmds.getAttr(f"{src_skin_cluster}.mi")
        normalize_weights: int = cmds.getAttr(f"{src_skin_cluster}.nw")

        temp: list[str] = cmds.skinCluster(
            dst,  # type: ignore
            src_influences,  # type: ignore
            obeyMaxInfluences=maintain_max_influences,  # type: ignore
            maximumInfluences=max_influences,
            dropoffRate=dropoff_rate,
            skinMethod=skinning_method,
            normalizeWeights=normalize_weights,
            toSelectedBones=True,
        )
        dst_skin_cluster = temp[0]

    dst_influences: list[str] = (
        cmds.skinCluster(dst_skin_cluster, query=True, influence=True) or []  # type: ignore
    )
    src_long: set[str] = (
        set(cmds.ls(*src_influences, long=True)) if src_influences else set()
    )
    dst_long: set[str] = (
        set(cmds.ls(*dst_influences, long=True)) if dst_influences else set()
    )
    diff_influences: list[str] = list(src_long - dst_long)
    if diff_influences:
        cmds.skinCluster(
            dst_skin_cluster,
            edit=True,
            dropoffRate=4.0,
            useGeometry=True,
            polySmoothness=0,
            nurbsSamples=10,
            lockWeights=False,
            weight=0.0,
            addInfluence=diff_influences,
        )

    return dst_skin_cluster


def get_deformable_points(shape: str) -> list[str]:
    """Returns flattened component names for a supported deformable shape.

    Args:
        shape (str): The shape node name.

    Returns:
        list[str]: Flattened list of component names, or an empty list if
            unsupported.
    """
    object_type: str = cmds.objectType(shape)  # type: ignore
    component_map: dict[str, str] = {
        "mesh": f"{shape}.vtx[*]",
        "nurbsSurface": f"{shape}.cv[*][*]",
        "nurbsCurve": f"{shape}.cv[*]",
        "lattice": f"{shape}.pt[*][*][*]",
    }
    pattern: str | None = component_map.get(object_type)
    if not pattern:
        return []

    return cmds.ls(pattern, flatten=True)


def collect_points_by_shape(nodes: list[str]) -> dict[str, list[str]]:
    """Groups deformable points by shape node from objects or components.

    Args:
        nodes (list[str]): Transform, shape, or component names.

    Returns:
        dict[str, list[str]]: Mapping of full shape paths to deduplicated
            component lists.
    """
    grouped: dict[str, list[str]] = {}
    poly_components: list[str] = []
    direct_components: list[str] = []
    objects: list[str] = []

    for item in nodes:
        if "." not in item:
            objects.append(item)
        elif any(tag in item for tag in (".e[", ".f[", ".map[", ".vtxFace[")):
            poly_components.append(item)
        else:
            direct_components.append(item)

    if poly_components:
        converted: list[str] = to_vertex(poly_components)
        direct_components.extend(converted)

    for comp in direct_components:
        owner: str = comp.split(".")[0]
        shapes: list[str] = cmds.listRelatives(
            owner, shapes=True, noIntermediate=True, fullPath=True
        ) or cmds.ls(owner, long=True)
        if not shapes:
            continue

        grouped.setdefault(shapes[0], []).append(comp)

    for obj in objects:
        shapes = cmds.listRelatives(
            obj, shapes=True, noIntermediate=True, fullPath=True
        ) or cmds.ls(obj, type="controlPoint", long=True)
        if not shapes:
            continue

        points: list[str] = get_deformable_points(shapes[0])
        if points:
            grouped.setdefault(shapes[0], []).extend(points)

    return {
        shape: list(dict.fromkeys(points)) for shape, points in grouped.items()
    }
