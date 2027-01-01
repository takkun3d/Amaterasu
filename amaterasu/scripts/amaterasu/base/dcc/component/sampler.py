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
"""Provides unified sampling and orientation resolution for Maya components."""

from __future__ import annotations

from amaterasu.base.dcc.component.mesh import (
    sample_mesh_edges,
    sample_mesh_faces,
    sample_mesh_vertices,
)
from amaterasu.base.dcc.component.nurbs import (
    PARAM_COMP_PATTERN,
    sample_curve_cvs,
    sample_param_component,
    sample_surface_cvs,
)
from amaterasu.base.dcc.component.types import ComponentSample
from amaterasu.base.dcc.node.dag import to_shape_dag_path
from amaterasu.base.dcc.space.matrix import (
    AXIS_X,
    AXIS_Y,
    aim_matrix,
    axis_vector,
    canonicalize_vector,
    extract_rotation,
    pca_frame,
)
from maya.api import OpenMaya


def collect_samples(targets: list[str]) -> list[ComponentSample]:
    """Collects world-space position and orientation samples from targets.

    Supports polygon vertices, edges, faces, NURBS curve CVs/EPs/curve points,
    NURBS surface CVs/surface points/isoparms/patches, and transform nodes.

    Args:
        targets (list[str]): Component or object path strings.

    Returns:
        list[ComponentSample]: Sampled frames for all supported targets.
    """
    samples: list[ComponentSample] = []
    param_items: list[str] = []
    sel_list: OpenMaya.MSelectionList = OpenMaya.MSelectionList()

    for item in targets:
        if "." in item and PARAM_COMP_PATTERN.match(item.split(".", 1)[1]):
            param_items.append(item)

        else:
            try:
                sel_list.add(item)

            except RuntimeError:
                continue

    for idx in range(sel_list.length()):
        try:
            dag_path: OpenMaya.MDagPath
            component: OpenMaya.MObject
            dag_path, component = sel_list.getComponent(idx)

        except TypeError:
            continue

        if component.isNull():
            if not dag_path.node().hasFn(OpenMaya.MFn.kTransform):
                continue

            world_mat: OpenMaya.MMatrix = dag_path.inclusiveMatrix()
            rot_mat: OpenMaya.MMatrix = extract_rotation(world_mat)
            samples.append(
                ComponentSample(
                    position=OpenMaya.MVector(
                        world_mat[12], world_mat[13], world_mat[14]
                    ),
                    aim_vec=axis_vector(rot_mat, AXIS_X),
                    up_vec=axis_vector(rot_mat, AXIS_Y),
                    is_surface=False,
                )
            )
            continue

        try:
            dag_path = to_shape_dag_path(dag_path)

        except RuntimeError:
            continue

        api_type: int = component.apiType()
        if api_type == OpenMaya.MFn.kMeshVertComponent:
            samples.extend(sample_mesh_vertices(dag_path, component))

        elif api_type == OpenMaya.MFn.kMeshEdgeComponent:
            samples.extend(sample_mesh_edges(dag_path, component))

        elif api_type == OpenMaya.MFn.kMeshPolygonComponent:
            samples.extend(sample_mesh_faces(dag_path, component))

        elif api_type == OpenMaya.MFn.kCurveCVComponent:
            samples.extend(sample_curve_cvs(dag_path, component))

        elif api_type == OpenMaya.MFn.kSurfaceCVComponent:
            samples.extend(sample_surface_cvs(dag_path, component))

    for item in param_items:
        sample: ComponentSample | None = sample_param_component(item)
        if sample is not None:
            samples.append(sample)

    return samples


def resolve_center_orientation(
    samples: list[ComponentSample],
) -> OpenMaya.MMatrix:
    """Computes a representative world rotation matrix for grouped samples.

    For planar closed mesh loops (such as limb rings where radial normals lie
    in the loop plane), aligns the primary axis to the loop plane normal via
    PCA. Otherwise averages the sampled aim and up directions.

    Args:
        samples (list[ComponentSample]): Non-empty list of component samples.

    Returns:
        OpenMaya.MMatrix: World-space orthonormal rotation matrix.
    """
    if len(samples) == 1:
        return aim_matrix(samples[0].aim_vec, samples[0].up_vec)

    aim_avg: OpenMaya.MVector = OpenMaya.MVector(0.0, 0.0, 0.0)
    up_avg: OpenMaya.MVector = OpenMaya.MVector(0.0, 0.0, 0.0)
    for sample in samples:
        if sample.aim_vec.length() >= 1e-6:
            aim_avg += sample.aim_vec.normal()

        if sample.up_vec.length() >= 1e-6:
            up_avg += sample.up_vec.normal()

    count_f: float = float(len(samples))
    aim_avg /= count_f
    up_avg /= count_f

    if len(samples) >= 3:
        eigen_pairs: list[tuple[float, OpenMaya.MVector]] = pca_frame(
            [sample.position for sample in samples]
        )
        l0, v0 = eigen_pairs[0]
        l1, v1 = eigen_pairs[1]
        l2, v2 = eigen_pairs[2]

        is_planar: bool = l1 > 1e-6 and l2 < l1 * 0.25
        if all(sample.is_surface for sample in samples) and is_planar:
            mean_axial: float = (
                sum(
                    abs(sample.aim_vec.normal() * v2)  # type: ignore
                    for sample in samples
                )
                / count_f
            )
            if mean_axial < 0.35:
                return aim_matrix(
                    canonicalize_vector(v2),
                    canonicalize_vector(v0),
                )

        if aim_avg.length() < 1e-4:
            if is_planar:
                return aim_matrix(
                    canonicalize_vector(v2),
                    canonicalize_vector(v0),
                )

            if l0 > 1e-6:
                return aim_matrix(
                    canonicalize_vector(v0),
                    canonicalize_vector(v1),
                )

            return OpenMaya.MMatrix()

        if up_avg.length() < 1e-4 and l0 > 1e-6:
            up_avg = canonicalize_vector(v0)

    if aim_avg.length() < 1e-4:
        return OpenMaya.MMatrix()

    if up_avg.length() < 1e-4:
        up_avg = OpenMaya.MVector(0.0, 1.0, 0.0)

    return aim_matrix(aim_avg, up_avg)
