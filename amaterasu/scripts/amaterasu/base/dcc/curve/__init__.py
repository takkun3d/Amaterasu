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
"""Provides utilities and presets for generating NURBS curves in Maya.

This package contains data structures, predefined curve presets, and functions
to create complex NURBS curve shapes used for rigging and UI elements.
"""

from __future__ import annotations

from amaterasu.base.dcc.curve.create import (
    DEFAULT_CONTROLLER_NAME,
    create_controller,
    create_controllers_from_selection,
    create_curve,
    create_from_preset,
    create_spherical_grid,
    replace_shapes,
)
from amaterasu.base.dcc.curve.edit import (
    rotate_cvs,
    scale_cvs,
    set_line_width,
)
from amaterasu.base.dcc.curve.icon import generate_curve_icon
from amaterasu.base.dcc.curve.mirror import (
    mirror_controller,
    mirror_controllers,
    mirror_cvs,
)
from amaterasu.base.dcc.curve.preset import (
    AIM_TARGET,
    BODY,
    CAMERA,
    CLIP_PLANE,
    FILM_AREA,
    FILM_OFFSET,
    FRUSTUM,
    GRID,
    LOCAL,
    ROOT,
    SETTING,
    CurveData,
    CurvePreset,
    get_system_preset_dir,
    make_preset_id,
)
from amaterasu.base.dcc.curve.query import (
    initial_up_vector,
    normal_at_param,
    resolve_curves,
)
from amaterasu.base.dcc.curve.serialize import (
    delete_curve_preset,
    extract_curve_data,
    is_valid_preset_name,
    list_curve_presets,
    load_curve_preset,
    rename_curve_preset,
    save_curve_preset,
)

__all__: list[str] = [
    "AIM_TARGET",
    "BODY",
    "CAMERA",
    "CLIP_PLANE",
    "DEFAULT_CONTROLLER_NAME",
    "FILM_AREA",
    "FILM_OFFSET",
    "FRUSTUM",
    "GRID",
    "LOCAL",
    "ROOT",
    "SETTING",
    "CurveData",
    "CurvePreset",
    "create_controller",
    "create_controllers_from_selection",
    "create_curve",
    "create_from_preset",
    "create_spherical_grid",
    "delete_curve_preset",
    "extract_curve_data",
    "generate_curve_icon",
    "get_system_preset_dir",
    "initial_up_vector",
    "is_valid_preset_name",
    "list_curve_presets",
    "load_curve_preset",
    "make_preset_id",
    "mirror_controller",
    "mirror_controllers",
    "mirror_cvs",
    "normal_at_param",
    "rename_curve_preset",
    "replace_shapes",
    "resolve_curves",
    "rotate_cvs",
    "save_curve_preset",
    "scale_cvs",
    "set_line_width",
]
