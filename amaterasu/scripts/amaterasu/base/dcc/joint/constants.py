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
"""Defines constants for Maya joint attribute, mirror, and display options."""

from __future__ import annotations

JOINT_ORIENT_ATTRS: tuple[str, ...] = ("jo", "jox", "joy", "joz")

MIRROR_PLANES: tuple[str, ...] = ("XY", "YZ", "XZ")
MIRROR_PLANE_FLAGS: tuple[str, ...] = ("mirrorXY", "mirrorYZ", "mirrorXZ")
MIRROR_FUNCTIONS: tuple[str, ...] = ("Behavior", "Orientation")

DRAW_STYLE_BONE: int = 0
DRAW_STYLE_BOX: int = 1
DRAW_STYLE_NONE: int = 2
DRAW_STYLE_JOINT: int = 3
DRAW_STYLES: tuple[str, ...] = (
    "Bone",
    "Multi-child as Box",
    "None",
    "Joint",
)
