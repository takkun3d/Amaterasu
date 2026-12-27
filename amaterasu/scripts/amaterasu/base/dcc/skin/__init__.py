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
"""Provides a hub for skinCluster and skin weight operations in Maya.

This subpackage acts as a facade, exposing skinCluster queries, influence
management, weight editing, transfer, mirroring, and file I/O utilities
from its internal modules for convenient access.
"""

from __future__ import annotations

from amaterasu.base.dcc.skin.influence import (
    bound_influences,
    collect_target_influences,
    go_to_bind_pose,
    invert_influences_lock,
    remove_unused_influences,
    replace_influences,
    set_influences_locked,
    unused_influences,
)
from amaterasu.base.dcc.skin.io import (
    export_skin_weights,
    import_skin_weights,
)
from amaterasu.base.dcc.skin.mirror import (
    MIRROR_MODES,
    mirror_component_skin_weights,
    mirror_skin_weight,
)
from amaterasu.base.dcc.skin.node import (
    collect_points_by_shape,
    ensure_destination_skin_cluster,
    find_related_skin_cluster,
    get_deformable_points,
)
from amaterasu.base.dcc.skin.transfer import (
    masked_transfer_skin_weight,
    masked_transfer_vertices,
    transfer_skin_weight,
)
from amaterasu.base.dcc.skin.weight import (
    assign_soft_selection_weights,
    average_skin_weights,
    exceeding_max_influences,
    limit_max_influences,
    round_skin_weights,
)

__all__: list[str] = [
    "MIRROR_MODES",
    "assign_soft_selection_weights",
    "average_skin_weights",
    "bound_influences",
    "collect_points_by_shape",
    "collect_target_influences",
    "ensure_destination_skin_cluster",
    "exceeding_max_influences",
    "export_skin_weights",
    "find_related_skin_cluster",
    "get_deformable_points",
    "go_to_bind_pose",
    "import_skin_weights",
    "invert_influences_lock",
    "limit_max_influences",
    "masked_transfer_skin_weight",
    "masked_transfer_vertices",
    "mirror_component_skin_weights",
    "mirror_skin_weight",
    "remove_unused_influences",
    "replace_influences",
    "round_skin_weights",
    "set_influences_locked",
    "transfer_skin_weight",
    "unused_influences",
]
