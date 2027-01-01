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
"""Defines data structures for cross-geometry component sampling."""

from __future__ import annotations

from typing import NamedTuple

from maya.api import OpenMaya


class ComponentSample(NamedTuple):
    """Sampled world-space position and orientation vectors for a target.

    Attributes:
        position (OpenMaya.MVector): World-space position of the sample.
        aim_vec (OpenMaya.MVector): Primary axis direction vector.
        up_vec (OpenMaya.MVector): Secondary axis reference vector.
        is_surface (bool): True if sampled from a mesh or NURBS surface.
    """

    position: OpenMaya.MVector
    aim_vec: OpenMaya.MVector
    up_vec: OpenMaya.MVector
    is_surface: bool
