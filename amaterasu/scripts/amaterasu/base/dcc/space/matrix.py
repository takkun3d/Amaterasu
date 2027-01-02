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
"""Provides pure matrix, vector, and geometric math utilities using OpenMaya."""

from __future__ import annotations

import math

from maya.api import OpenMaya

AXIS_X: int = 0
AXIS_Y: int = 1
AXIS_Z: int = 2
AXIS_VECTORS: tuple[tuple[float, float, float], ...] = (
    (1.0, 0.0, 0.0),
    (0.0, 1.0, 0.0),
    (0.0, 0.0, 1.0),
)

MIRROR_PLANE_XY: int = 0
MIRROR_PLANE_YZ: int = 1
MIRROR_PLANE_XZ: int = 2
MIRROR_PLANES: tuple[str, ...] = ("XY", "YZ", "XZ")

MIRROR_FUNCTION_BEHAVIOR: int = 0
MIRROR_FUNCTION_ORIENTATION: int = 1
MIRROR_FUNCTIONS: tuple[str, ...] = ("Behavior", "Orientation")


def extract_rotation(matrix: OpenMaya.MMatrix) -> OpenMaya.MMatrix:
    """Extracts a pure rotation matrix without translation, scale, or shear.

    Args:
        matrix (OpenMaya.MMatrix): Source transformation matrix.

    Returns:
        OpenMaya.MMatrix: Orthonormal rotation matrix.
    """
    quat: OpenMaya.MQuaternion = OpenMaya.MTransformationMatrix(
        matrix
    ).rotation(asQuaternion=True)
    return quat.asMatrix()  # type: ignore


def axis_vector(matrix: OpenMaya.MMatrix, axis: int) -> OpenMaya.MVector:
    """Returns the unit basis vector for the specified row of a matrix.

    Args:
        matrix (OpenMaya.MMatrix): Source matrix in Maya row-vector layout.
        axis (int): Axis index (0: X, 1: Y, 2: Z).

    Returns:
        OpenMaya.MVector: Normalized basis vector for the given axis.
    """
    offset: int = axis * 4
    result: OpenMaya.MVector = OpenMaya.MVector(
        matrix[offset], matrix[offset + 1], matrix[offset + 2]
    )
    return result.normal()  # type: ignore


def aim_matrix(
    aim_vec: OpenMaya.MVector,
    up_vec: OpenMaya.MVector,
    primary_axis: int = AXIS_X,
    secondary_axis: int = AXIS_Y,
) -> OpenMaya.MMatrix:
    """Builds a right-handed rotation matrix aligned to aim and up vectors.

    Args:
        aim_vec (OpenMaya.MVector): Target direction for the primary axis.
        up_vec (OpenMaya.MVector): Reference direction for the secondary axis.
        primary_axis (int, optional): Primary aim axis index.
            Defaults to AXIS_X.
        secondary_axis (int, optional): Secondary up axis index.
            Defaults to AXIS_Y.

    Returns:
        OpenMaya.MMatrix: Right-handed orthonormal rotation matrix.

    Raises:
        ValueError: If primary_axis and secondary_axis are identical.
    """
    if primary_axis == secondary_axis:
        raise ValueError("primary_axis and secondary_axis must be different.")

    primary: OpenMaya.MVector = aim_vec.normal()
    tertiary_axis: int = 3 - primary_axis - secondary_axis
    is_cyclic: bool = (primary_axis + 1) % 3 == secondary_axis

    ref_up: OpenMaya.MVector = up_vec
    cross: OpenMaya.MVector = (
        (primary ^ ref_up) if is_cyclic else (ref_up ^ primary)
    )
    if cross.length() < 1e-6:
        # Fallback when aim_vec and up_vec are nearly collinear
        fallback: OpenMaya.MVector = (
            OpenMaya.MVector(0.0, 1.0, 0.0)
            if abs(primary.y) < 0.9
            else OpenMaya.MVector(1.0, 0.0, 0.0)
        )
        cross = (primary ^ fallback) if is_cyclic else (fallback ^ primary)

    tertiary: OpenMaya.MVector = cross.normal()
    secondary: OpenMaya.MVector = (
        (tertiary ^ primary) if is_cyclic else (primary ^ tertiary)
    ).normal()

    rows: list[OpenMaya.MVector] = [OpenMaya.MVector()] * 3
    rows[primary_axis] = primary
    rows[secondary_axis] = secondary
    rows[tertiary_axis] = tertiary

    return OpenMaya.MMatrix(
        (
            rows[0].x,
            rows[0].y,
            rows[0].z,
            0.0,
            rows[1].x,
            rows[1].y,
            rows[1].z,
            0.0,
            rows[2].x,
            rows[2].y,
            rows[2].z,
            0.0,
            0.0,
            0.0,
            0.0,
            1.0,
        )
    )


def transform_normal(
    normal: OpenMaya.MVector,
    inv_world_matrix: OpenMaya.MMatrix,
) -> OpenMaya.MVector:
    """Transforms an object-space normal to world space via (M^-1)^T.

    Using the inverse-transpose matrix preserves perpendicularity to the
    surface even when the transform has non-uniform scale or shear.

    Args:
        normal (OpenMaya.MVector): Object-space normal vector.
        inv_world_matrix (OpenMaya.MMatrix): Inverse world matrix of the
            geometry shape (dag_path.inclusiveMatrixInverse()).

    Returns:
        OpenMaya.MVector: World-space normal vector (unnormalized).
    """
    return OpenMaya.MVector(
        normal.x * inv_world_matrix[0]
        + normal.y * inv_world_matrix[1]
        + normal.z * inv_world_matrix[2],
        normal.x * inv_world_matrix[4]
        + normal.y * inv_world_matrix[5]
        + normal.z * inv_world_matrix[6],
        normal.x * inv_world_matrix[8]
        + normal.y * inv_world_matrix[9]
        + normal.z * inv_world_matrix[10],
    )


def canonicalize_vector(vec: OpenMaya.MVector) -> OpenMaya.MVector:
    """Flips a vector so its dominant component is positive.

    Args:
        vec (OpenMaya.MVector): Input vector.

    Returns:
        OpenMaya.MVector: Vector with a deterministic sign.
    """
    components: tuple[float, float, float] = (vec.x, vec.y, vec.z)
    dominant: float = max(components, key=abs)
    return -vec if dominant < 0.0 else vec


def _jacobi_eigen_3x3(
    matrix: list[list[float]],
) -> list[tuple[float, OpenMaya.MVector]]:
    """Computes eigenvalues and eigenvectors of a 3x3 symmetric matrix.

    Args:
        matrix (list[list[float]]): A 3x3 symmetric matrix.

    Returns:
        list[tuple[float, OpenMaya.MVector]]: Pairs of (eigenvalue, unit
            eigenvector) sorted in descending order of eigenvalue.
    """
    a: list[list[float]] = [row[:] for row in matrix]
    v: list[list[float]] = [
        [1.0, 0.0, 0.0],
        [0.0, 1.0, 0.0],
        [0.0, 0.0, 1.0],
    ]

    for _ in range(30):
        p: int = 0
        q: int = 1
        max_off: float = abs(a[0][1])
        for i, j in ((0, 2), (1, 2)):
            val: float = abs(a[i][j])
            if val > max_off:
                max_off = val
                p, q = i, j

        if max_off < 1e-10:
            break

        diff: float = a[q][q] - a[p][p]
        if abs(a[p][q]) < 1e-15 * abs(diff):
            t: float = a[p][q] / diff
        else:
            phi: float = diff / (2.0 * a[p][q])
            t = 1.0 / (abs(phi) + math.sqrt(phi * phi + 1.0))
            if phi < 0.0:
                t = -t

        c: float = 1.0 / math.sqrt(1.0 + t * t)
        s: float = t * c

        a_pq: float = a[p][q]
        a[p][p] -= t * a_pq
        a[q][q] += t * a_pq
        a[p][q] = 0.0
        a[q][p] = 0.0

        r: int = 3 - p - q
        a_rp: float = a[r][p]
        a_rq: float = a[r][q]
        a[r][p] = c * a_rp - s * a_rq
        a[p][r] = a[r][p]
        a[r][q] = s * a_rp + c * a_rq
        a[q][r] = a[r][q]

        for k in range(3):
            v_kp: float = v[k][p]
            v_kq: float = v[k][q]
            v[k][p] = c * v_kp - s * v_kq
            v[k][q] = s * v_kp + c * v_kq

    pairs: list[tuple[float, OpenMaya.MVector]] = [
        (a[i][i], OpenMaya.MVector(v[0][i], v[1][i], v[2][i]).normal())
        for i in range(3)
    ]
    pairs.sort(key=lambda item: item[0], reverse=True)
    return pairs


def pca_frame(
    positions: list[OpenMaya.MVector],
) -> list[tuple[float, OpenMaya.MVector]]:
    """Computes principal axes of a 3D point cloud via covariance PCA.

    Args:
        positions (list[OpenMaya.MVector]): World-space sample positions.

    Returns:
        list[tuple[float, OpenMaya.MVector]]: Eigenvalue and unit eigenvector
            pairs sorted from largest to smallest variance.
    """
    count: int = len(positions)
    center: OpenMaya.MVector = OpenMaya.MVector(0.0, 0.0, 0.0)
    for pos in positions:
        center += pos
    center /= float(count)

    cov: list[list[float]] = [
        [0.0, 0.0, 0.0],
        [0.0, 0.0, 0.0],
        [0.0, 0.0, 0.0],
    ]
    for pos in positions:
        d: OpenMaya.MVector = pos - center
        cov[0][0] += d.x * d.x
        cov[0][1] += d.x * d.y
        cov[0][2] += d.x * d.z
        cov[1][1] += d.y * d.y
        cov[1][2] += d.y * d.z
        cov[2][2] += d.z * d.z

    inv_n: float = 1.0 / float(count)
    for i in range(3):
        for j in range(i, 3):
            cov[i][j] *= inv_n
            cov[j][i] = cov[i][j]

    return _jacobi_eigen_3x3(cov)


def transport_up_vector(
    prev_aim: OpenMaya.MVector,
    prev_up: OpenMaya.MVector,
    curr_aim: OpenMaya.MVector,
) -> OpenMaya.MVector:
    """Transports an up vector smoothly from prev_aim to curr_aim.

    Uses minimal-rotation quaternion transport, keeping prev_up unchanged when
    the two aim vectors are nearly opposite to avoid arbitrary 180-degree
    flipping.

    Args:
        prev_aim (OpenMaya.MVector): Previous unit primary axis vector.
        prev_up (OpenMaya.MVector): Previous unit secondary axis vector.
        curr_aim (OpenMaya.MVector): Target unit primary axis vector.

    Returns:
        OpenMaya.MVector: Transported reference up vector.
    """
    dot: float = float(prev_aim * curr_aim)  # type: ignore
    if dot < -1.0 + 1e-5:
        return prev_up

    transport: OpenMaya.MQuaternion = prev_aim.rotateTo(curr_aim)
    return prev_up.rotateBy(transport)  # type: ignore


def plane_normal_from_axis(
    span_vec: OpenMaya.MVector,
    ref_axis: OpenMaya.MVector,
    fallback_axis: OpenMaya.MVector,
) -> OpenMaya.MVector:
    """Computes a unit plane normal perpendicular to span_vec near ref_axis.

    Orthogonalizes ref_axis against span_vec so the resulting plane contains
    both endpoints while matching ref_axis as closely as possible.

    Args:
        span_vec (OpenMaya.MVector): Vector from the start point to the end
            point.
        ref_axis (OpenMaya.MVector): Preferred plane normal direction.
        fallback_axis (OpenMaya.MVector): Secondary fallback direction if
            ref_axis is collinear with span_vec.

    Returns:
        OpenMaya.MVector: Unit normal vector of the plane.
    """
    if span_vec.length() < 1e-6:
        return (
            ref_axis.normal()
            if ref_axis.length() >= 1e-6
            else OpenMaya.MVector(0.0, 1.0, 0.0)
        )

    span_dir: OpenMaya.MVector = span_vec.normal()
    for candidate in (
        ref_axis,
        fallback_axis,
        OpenMaya.MVector(0.0, 1.0, 0.0),
        OpenMaya.MVector(1.0, 0.0, 0.0),
    ):
        if candidate.length() < 1e-6:
            continue
        unit: OpenMaya.MVector = candidate.normal()
        proj: OpenMaya.MVector = unit - (
            span_dir * float(unit * span_dir)  # type: ignore
        )
        if proj.length() >= 1e-6:
            return proj.normal()  # type: ignore

    return OpenMaya.MVector(0.0, 1.0, 0.0)


def compose_matrix(
    position: OpenMaya.MVector,
    rotation: OpenMaya.MMatrix | None = None,
) -> OpenMaya.MMatrix:
    """Combines a translation vector and optional rotation into a matrix.

    Args:
        position (OpenMaya.MVector): Translation vector.
        rotation (OpenMaya.MMatrix | None, optional): Orthonormal rotation
            matrix, or None for identity rotation. Defaults to None.

    Returns:
        OpenMaya.MMatrix: Combined 4x4 transformation matrix.
    """
    matrix: OpenMaya.MMatrix = (
        OpenMaya.MMatrix(rotation)
        if rotation is not None
        else OpenMaya.MMatrix()
    )
    matrix[12] = position.x
    matrix[13] = position.y
    matrix[14] = position.z
    return matrix


def mirror_signs(
    across: int = MIRROR_PLANE_YZ,
) -> tuple[float, float, float]:
    """Returns axis reflection multipliers for the specified mirror plane.

    Args:
        across (int, optional): Mirror plane index (0: XY, 1: YZ, 2: XZ).
            Defaults to MIRROR_PLANE_YZ.

    Returns:
        tuple[float, float, float]: Reflection signs (sx, sy, sz).
    """
    if across == MIRROR_PLANE_XY:
        return (1.0, 1.0, -1.0)

    if across == MIRROR_PLANE_XZ:
        return (1.0, -1.0, 1.0)

    return (-1.0, 1.0, 1.0)


def mirror_matrix(
    world_matrix: OpenMaya.MMatrix,
    across: int = MIRROR_PLANE_YZ,
    behavior: bool = True,
) -> OpenMaya.MMatrix:
    """Computes a right-handed mirrored world matrix without negative scale.

    Args:
        world_matrix (OpenMaya.MMatrix): Source world transformation matrix.
        across (int, optional): Mirror plane index (0: XY, 1: YZ, 2: XZ).
            Defaults to MIRROR_PLANE_YZ.
        behavior (bool, optional): True for Behavior mirroring (symmetric
            rotation preserving right-handedness), False for Orientation
            mirroring (world rotation preserved). Defaults to True.

    Returns:
        OpenMaya.MMatrix: Orthonormal mirrored world transformation matrix.
    """
    sx: float
    sy: float
    sz: float
    sx, sy, sz = mirror_signs(across)

    x_axis: OpenMaya.MVector = axis_vector(world_matrix, AXIS_X)
    y_axis: OpenMaya.MVector = axis_vector(world_matrix, AXIS_Y)
    z_axis: OpenMaya.MVector = (x_axis ^ y_axis).normal()
    y_axis = (z_axis ^ x_axis).normal()

    if behavior:
        rx: float = -sx
        ry: float = -sy
        rz: float = -sz
        x_axis = OpenMaya.MVector(x_axis.x * rx, x_axis.y * ry, x_axis.z * rz)
        y_axis = OpenMaya.MVector(y_axis.x * rx, y_axis.y * ry, y_axis.z * rz)
        z_axis = OpenMaya.MVector(z_axis.x * rx, z_axis.y * ry, z_axis.z * rz)

    px: float = world_matrix[12] * sx
    py: float = world_matrix[13] * sy
    pz: float = world_matrix[14] * sz

    return OpenMaya.MMatrix(
        (
            x_axis.x,
            x_axis.y,
            x_axis.z,
            0.0,
            y_axis.x,
            y_axis.y,
            y_axis.z,
            0.0,
            z_axis.x,
            z_axis.y,
            z_axis.z,
            0.0,
            px,
            py,
            pz,
            1.0,
        )
    )
