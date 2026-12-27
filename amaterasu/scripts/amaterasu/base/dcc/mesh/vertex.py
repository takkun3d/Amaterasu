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
"""Provides vertex-related utilities for Maya meshes."""

from __future__ import annotations

from maya.api import OpenMaya

from amaterasu.base.dcc.node.dag import to_dag_path, to_shape_dag_path


def closest_vertex_ids(
    src_geo: str,
    dst_geo: str,
    threshold: float,
) -> list[str]:
    """Returns destination vertices within a distance threshold of a source.

    Args:
        src_geo (str): The source mesh transform or shape node name.
        dst_geo (str): The destination mesh transform or shape node name.
        threshold (float): Maximum world-space distance to include a vertex.

    Returns:
        list[str]: Component names of destination vertices within threshold.
    """
    result: list[str] = []

    src_dag: OpenMaya.MDagPath = to_dag_path(src_geo)
    dst_dag: OpenMaya.MDagPath = to_dag_path(dst_geo)
    src_mesh_dag: OpenMaya.MDagPath = to_shape_dag_path(src_dag)
    dst_mesh_dag: OpenMaya.MDagPath = to_shape_dag_path(dst_dag)
    dst_full_path: str = dst_dag.fullPathName()

    world_matrix: OpenMaya.MMatrix = src_mesh_dag.inclusiveMatrix()
    world_matrix_inv: OpenMaya.MMatrix = world_matrix.inverse()

    dst_fn_mesh: OpenMaya.MFnMesh = OpenMaya.MFnMesh(dst_mesh_dag)
    dst_points: OpenMaya.MPointArray = dst_fn_mesh.getPoints(
        OpenMaya.MSpace.kWorld
    )

    intersector: OpenMaya.MMeshIntersector = OpenMaya.MMeshIntersector()
    intersector.create(src_mesh_dag.node())

    for i, point in enumerate(dst_points):  # type: ignore
        point_in_src_local: OpenMaya.MPoint = point * world_matrix_inv
        point_info: OpenMaya.MPointOnMesh = intersector.getClosestPoint(
            point_in_src_local
        )
        closest_pt_local: OpenMaya.MPoint = OpenMaya.MPoint(point_info.point)
        closest_pt_world: OpenMaya.MPoint = closest_pt_local * world_matrix
        if point.distanceTo(closest_pt_world) < threshold:
            result.append(f"{dst_full_path}.vtx[{i}]")

    return result
