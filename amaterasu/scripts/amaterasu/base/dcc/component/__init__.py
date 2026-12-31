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
"""Provides cross-geometry component sampling and orientation utilities in Maya.

This subpackage acts as a facade, exposing unified position and orientation
frame sampling across polygon meshes, NURBS curves, NURBS surfaces, and
transform nodes.
"""

from __future__ import annotations

from amaterasu.base.dcc.component.mesh import (
    sample_mesh_edges,
    sample_mesh_faces,
    sample_mesh_vertices,
)
from amaterasu.base.dcc.component.nurbs import (
    sample_curve_cvs,
    sample_param_component,
    sample_surface_cvs,
)
from amaterasu.base.dcc.component.sampler import (
    collect_samples,
    resolve_center_orientation,
)
from amaterasu.base.dcc.component.types import ComponentSample

__all__: list[str] = [
    "ComponentSample",
    "collect_samples",
    "resolve_center_orientation",
    "sample_curve_cvs",
    "sample_mesh_edges",
    "sample_mesh_faces",
    "sample_mesh_vertices",
    "sample_param_component",
    "sample_surface_cvs",
]
