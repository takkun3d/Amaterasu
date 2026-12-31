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
"""Provides world-space frame sampling utilities for polygon mesh components."""

from __future__ import annotations

from typing import Any

from amaterasu.base.dcc.component.types import ComponentSample
from amaterasu.base.dcc.space.matrix import transform_normal
from maya.api import OpenMaya


def _mesh_vertex_tangent(
    mesh_fn: OpenMaya.MFnMesh,
    vtx_id: int,
    face_ids: Any,
    pos: OpenMaya.MVector,
    normal: OpenMaya.MVector,
    connected_verts: Any,
    has_uvs: bool,
) -> OpenMaya.MVector:
    """Computes a world-space tangent vector at a mesh vertex.

    Uses averaged UV tangents when available, falling back to a connected
    edge direction when UVs are missing or degenerate.

    Args:
        mesh_fn (OpenMaya.MFnMesh): Source mesh function set.
        vtx_id (int): Vertex index.
        face_ids (Any): Iterable of adjacent face indices.
        pos (OpenMaya.MVector): World-space vertex position.
        normal (OpenMaya.MVector): World-space vertex normal.
        connected_verts (Any): Iterable of connected vertex indices.
        has_uvs (bool): Whether the mesh has UV coordinates.

    Returns:
        OpenMaya.MVector: World-space tangent vector.
    """
    if has_uvs:
        tangent_sum: OpenMaya.MVector = OpenMaya.MVector(0.0, 0.0, 0.0)
        for face_id in face_ids:
            try:
                tan: OpenMaya.MVector = mesh_fn.getFaceVertexTangent(
                    face_id, vtx_id, OpenMaya.MSpace.kWorld
                )
            except RuntimeError:
                continue

            if tan.length() >= 1e-6:
                tangent_sum += tan.normal()

        if tangent_sum.length() >= 1e-6:
            return tangent_sum.normal()  # type: ignore

    norm_unit: OpenMaya.MVector = normal.normal()
    for other_id in connected_verts:
        other_pos: OpenMaya.MVector = OpenMaya.MVector(
            mesh_fn.getPoint(other_id, OpenMaya.MSpace.kWorld)
        )
        edge_vec: OpenMaya.MVector = other_pos - pos
        if edge_vec.length() < 1e-6:
            continue

        if (norm_unit ^ edge_vec.normal()).length() >= 1e-4:
            return edge_vec.normal()  # type: ignore

    return OpenMaya.MVector(0.0, 1.0, 0.0)


def sample_mesh_vertices(
    dag_path: OpenMaya.MDagPath,
    component: OpenMaya.MObject,
) -> list[ComponentSample]:
    """Samples positions and normal/tangent frames for mesh vertices.

    Args:
        dag_path (OpenMaya.MDagPath): Mesh shape DAG path.
        component (OpenMaya.MObject): Mesh vertex component object.

    Returns:
        list[ComponentSample]: Sampled vertex frames.
    """
    mesh_fn: OpenMaya.MFnMesh = OpenMaya.MFnMesh(dag_path)
    inv_world: OpenMaya.MMatrix = dag_path.inclusiveMatrixInverse()
    has_uvs: bool = mesh_fn.numUVs() > 0
    samples: list[ComponentSample] = []

    it: OpenMaya.MItMeshVertex = OpenMaya.MItMeshVertex(dag_path, component)
    while not it.isDone():
        vtx_id: int = it.index()
        pos: OpenMaya.MVector = OpenMaya.MVector(
            it.position(OpenMaya.MSpace.kWorld)
        )
        normal_obj: OpenMaya.MVector = mesh_fn.getVertexNormal(
            vtx_id, False, OpenMaya.MSpace.kObject
        )
        normal: OpenMaya.MVector = transform_normal(normal_obj, inv_world)
        if normal.length() < 1e-6:
            normal = OpenMaya.MVector(0.0, 1.0, 0.0)

        else:
            normal = normal.normal()

        tangent: OpenMaya.MVector = _mesh_vertex_tangent(
            mesh_fn,
            vtx_id,
            it.getConnectedFaces(),
            pos,
            normal,
            it.getConnectedVertices(),
            has_uvs,
        )
        samples.append(
            ComponentSample(
                position=pos,
                aim_vec=normal,
                up_vec=tangent,
                is_surface=True,
            )
        )
        it.next()

    return samples


def sample_mesh_edges(
    dag_path: OpenMaya.MDagPath,
    component: OpenMaya.MObject,
) -> list[ComponentSample]:
    """Samples midpoints and normal/edge-tangent frames for mesh edges.

    Args:
        dag_path (OpenMaya.MDagPath): Mesh shape DAG path.
        component (OpenMaya.MObject): Mesh edge component object.

    Returns:
        list[ComponentSample]: Sampled edge frames.
    """
    mesh_fn: OpenMaya.MFnMesh = OpenMaya.MFnMesh(dag_path)
    inv_world: OpenMaya.MMatrix = dag_path.inclusiveMatrixInverse()
    samples: list[ComponentSample] = []

    it: OpenMaya.MItMeshEdge = OpenMaya.MItMeshEdge(dag_path, component)
    while not it.isDone():
        p0: OpenMaya.MVector = OpenMaya.MVector(
            it.point(0, OpenMaya.MSpace.kWorld)
        )
        p1: OpenMaya.MVector = OpenMaya.MVector(
            it.point(1, OpenMaya.MSpace.kWorld)
        )
        pos: OpenMaya.MVector = (p0 + p1) * 0.5
        tangent: OpenMaya.MVector = p1 - p0
        if tangent.length() < 1e-6:
            tangent = OpenMaya.MVector(0.0, 1.0, 0.0)

        else:
            tangent = tangent.normal()

        normal_sum: OpenMaya.MVector = OpenMaya.MVector(0.0, 0.0, 0.0)
        for face_id in it.getConnectedFaces():
            face_norm_obj: OpenMaya.MVector = mesh_fn.getPolygonNormal(
                face_id, OpenMaya.MSpace.kObject
            )
            face_norm: OpenMaya.MVector = transform_normal(
                face_norm_obj, inv_world
            )
            if face_norm.length() >= 1e-6:
                normal_sum += face_norm.normal()

        if normal_sum.length() < 1e-6:
            normal_sum = OpenMaya.MVector(0.0, 1.0, 0.0)

        else:
            normal_sum = normal_sum.normal()

        samples.append(
            ComponentSample(
                position=pos,
                aim_vec=normal_sum,
                up_vec=tangent,
                is_surface=True,
            )
        )
        it.next()

    return samples


def sample_mesh_faces(
    dag_path: OpenMaya.MDagPath,
    component: OpenMaya.MObject,
) -> list[ComponentSample]:
    """Samples centers and normal/tangent frames for mesh faces.

    Args:
        dag_path (OpenMaya.MDagPath): Mesh shape DAG path.
        component (OpenMaya.MObject): Mesh polygon component object.

    Returns:
        list[ComponentSample]: Sampled face frames.
    """
    mesh_fn: OpenMaya.MFnMesh = OpenMaya.MFnMesh(dag_path)
    inv_world: OpenMaya.MMatrix = dag_path.inclusiveMatrixInverse()
    has_uvs: bool = mesh_fn.numUVs() > 0
    samples: list[ComponentSample] = []

    it: OpenMaya.MItMeshPolygon = OpenMaya.MItMeshPolygon(dag_path, component)
    while not it.isDone():
        face_id: int = it.index()
        pos: OpenMaya.MVector = OpenMaya.MVector(
            it.center(OpenMaya.MSpace.kWorld)
        )
        normal_obj: OpenMaya.MVector = mesh_fn.getPolygonNormal(
            face_id, OpenMaya.MSpace.kObject
        )
        normal: OpenMaya.MVector = transform_normal(normal_obj, inv_world)
        if normal.length() < 1e-6:
            normal = OpenMaya.MVector(0.0, 1.0, 0.0)

        else:
            normal = normal.normal()

        tangent: OpenMaya.MVector = OpenMaya.MVector(0.0, 0.0, 0.0)
        if has_uvs:
            for vtx_id in it.getVertices():
                try:
                    tan: OpenMaya.MVector = mesh_fn.getFaceVertexTangent(
                        face_id, vtx_id, OpenMaya.MSpace.kWorld
                    )

                except RuntimeError:
                    continue

                if tan.length() >= 1e-6:
                    tangent += tan.normal()

        if tangent.length() < 1e-6:
            pts: OpenMaya.MPointArray = it.getPoints(OpenMaya.MSpace.kWorld)
            pt_count: int = len(pts)
            for idx in range(pt_count):
                edge_vec: OpenMaya.MVector = OpenMaya.MVector(
                    pts[(idx + 1) % pt_count] - pts[idx]
                )
                if edge_vec.length() < 1e-6:
                    continue

                if (normal ^ edge_vec.normal()).length() >= 1e-4:
                    tangent = edge_vec.normal()
                    break

            else:
                tangent = OpenMaya.MVector(0.0, 1.0, 0.0)

        else:
            tangent = tangent.normal()

        samples.append(
            ComponentSample(
                position=pos,
                aim_vec=normal,
                up_vec=tangent,
                is_surface=True,
            )
        )
        it.next()

    return samples
