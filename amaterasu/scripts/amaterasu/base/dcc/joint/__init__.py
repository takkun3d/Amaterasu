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
"""Provides a hub for joint creation, orientation, and editing in Maya.

This subpackage acts as a facade, exposing joint querying, attribute editing,
orientation alignment, chain operations, and creation utilities from its
internal modules for convenient access.
"""

from __future__ import annotations

from amaterasu.base.dcc.joint.attribute import (
    clear_object_color,
    set_draw_style,
    set_radius,
    set_segment_scale_compensate,
)
from amaterasu.base.dcc.joint.chain import (
    mirror,
    planarize_chain,
    straighten_chain,
)
from amaterasu.base.dcc.joint.constants import (
    DRAW_STYLE_BONE,
    DRAW_STYLE_BOX,
    DRAW_STYLE_JOINT,
    DRAW_STYLE_NONE,
    DRAW_STYLES,
    JOINT_ORIENT_ATTRS,
    MIRROR_FUNCTIONS,
    MIRROR_PLANE_FLAGS,
    MIRROR_PLANES,
)
from amaterasu.base.dcc.joint.create import (
    build_chain,
    create_from_curve,
    create_from_isoparm,
    create_from_selection,
    divide,
)
from amaterasu.base.dcc.joint.orient import (
    aim_at_child,
    apply_world_rotation_to_orient,
    copy_orient,
    get_local_orient,
    reverse_primary_axis,
    set_orient_local,
    set_orient_world,
    set_same_as_parent,
    twist,
    unify_chain_orient,
)
from amaterasu.base.dcc.joint.query import (
    find_chain,
    find_end_joints,
    ordered_uuids,
    resolve_chain_from_selection,
    resolve_targets,
)

__all__: list[str] = [
    "DRAW_STYLES",
    "DRAW_STYLE_BONE",
    "DRAW_STYLE_BOX",
    "DRAW_STYLE_JOINT",
    "DRAW_STYLE_NONE",
    "JOINT_ORIENT_ATTRS",
    "MIRROR_FUNCTIONS",
    "MIRROR_PLANES",
    "MIRROR_PLANE_FLAGS",
    "aim_at_child",
    "apply_world_rotation_to_orient",
    "build_chain",
    "clear_object_color",
    "copy_orient",
    "create_from_curve",
    "create_from_isoparm",
    "create_from_selection",
    "divide",
    "find_chain",
    "find_end_joints",
    "get_local_orient",
    "mirror",
    "ordered_uuids",
    "planarize_chain",
    "resolve_chain_from_selection",
    "resolve_targets",
    "reverse_primary_axis",
    "set_draw_style",
    "set_orient_local",
    "set_orient_world",
    "set_radius",
    "set_same_as_parent",
    "set_segment_scale_compensate",
    "straighten_chain",
    "twist",
    "unify_chain_orient",
]
