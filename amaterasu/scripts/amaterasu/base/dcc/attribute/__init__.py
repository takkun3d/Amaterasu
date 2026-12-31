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
"""Attribute manipulation utilities for Maya nodes.

This sub-package provides a collection of functions to handle Maya node
attributes safely and efficiently. It acts as a centralized facade,
aggregating various attribute operations (such as locking, hiding, and
future additions like connecting or querying) to keep tool logic clean
and decoupled from direct DCC API calls.
"""

from __future__ import annotations

from amaterasu.base.dcc.attribute.connection import (
    break_transform_connections,
    promote_attribute,
)
from amaterasu.base.dcc.attribute.lock import (
    TRANSFORM_ATTRS,
    lock,
    lock_all_attributes,
    lock_and_hide,
    safe_set_attr,
    set_locked,
    unlock,
    unlock_and_show,
    unlocked_attributes,
)
from amaterasu.base.dcc.attribute.query import (
    get_default_value,
    get_range,
    is_default_value,
)
from amaterasu.base.dcc.attribute.sort import reorder_user_attributes
from amaterasu.base.dcc.attribute.transfer import (
    TransferBuffer,
    apply_transfer_buffer,
    extract_transfer_buffers,
)
from amaterasu.base.dcc.attribute.user_defined import (
    add_boolean,
    add_color,
    add_enum,
    add_float,
    add_integer,
    add_separator,
    add_string,
    add_vector,
    delete_user_defined,
)

__all__: list[str] = [
    "TRANSFORM_ATTRS",
    "TransferBuffer",
    "add_boolean",
    "add_color",
    "add_enum",
    "add_float",
    "add_integer",
    "add_separator",
    "add_string",
    "add_vector",
    "apply_transfer_buffer",
    "break_transform_connections",
    "delete_user_defined",
    "extract_transfer_buffers",
    "get_default_value",
    "get_range",
    "is_default_value",
    "lock",
    "lock_all_attributes",
    "lock_and_hide",
    "promote_attribute",
    "reorder_user_attributes",
    "safe_set_attr",
    "set_locked",
    "unlock",
    "unlock_and_show",
    "unlocked_attributes",
]
