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
"""Provides a hub for spatial, matrix, and bounding-box operations in Maya.

This subpackage acts as a facade, exposing spatial utility functions
(such as bounding box evaluations, and future matrix/vector calculations)
from its internal modules for convenient access.
"""

from __future__ import annotations

from amaterasu.base.dcc.space.bounding_box import get_stacked_nodes
from amaterasu.base.dcc.space.matrix import (
    AXIS_VECTORS,
    AXIS_X,
    AXIS_Y,
    AXIS_Z,
    MIRROR_FUNCTION_BEHAVIOR,
    MIRROR_FUNCTION_ORIENTATION,
    MIRROR_FUNCTIONS,
    MIRROR_PLANE_XY,
    MIRROR_PLANE_XZ,
    MIRROR_PLANE_YZ,
    MIRROR_PLANES,
    aim_matrix,
    axis_vector,
    canonicalize_vector,
    compose_matrix,
    extract_rotation,
    mirror_matrix,
    mirror_signs,
    pca_frame,
    plane_normal_from_axis,
    transform_normal,
    transport_up_vector,
)
from amaterasu.base.dcc.space.sample import sample_arc_length
from amaterasu.base.dcc.space.transform import (
    get_world_matrix,
    get_world_position,
    get_world_rotation,
    reset_transform,
    set_world_matrix,
    set_world_position,
)
from amaterasu.base.dcc.space.unfreeze import (
    apply_affine_transformation,
    apply_align_to_components,
    apply_triangle_transformation,
)

__all__: list[str] = [
    "AXIS_VECTORS",
    "AXIS_X",
    "AXIS_Y",
    "AXIS_Z",
    "MIRROR_FUNCTIONS",
    "MIRROR_FUNCTION_BEHAVIOR",
    "MIRROR_FUNCTION_ORIENTATION",
    "MIRROR_PLANES",
    "MIRROR_PLANE_XY",
    "MIRROR_PLANE_XZ",
    "MIRROR_PLANE_YZ",
    "aim_matrix",
    "apply_affine_transformation",
    "apply_align_to_components",
    "apply_triangle_transformation",
    "axis_vector",
    "canonicalize_vector",
    "compose_matrix",
    "extract_rotation",
    "get_stacked_nodes",
    "get_world_matrix",
    "get_world_position",
    "get_world_rotation",
    "mirror_matrix",
    "mirror_signs",
    "pca_frame",
    "plane_normal_from_axis",
    "reset_transform",
    "sample_arc_length",
    "set_world_matrix",
    "set_world_position",
    "transform_normal",
    "transport_up_vector",
]
