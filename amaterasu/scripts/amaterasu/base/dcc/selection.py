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
"""Provides utilities for managing Maya node selections and filtering."""

from __future__ import annotations

from itertools import product

from maya import cmds, mel
from maya.api import OpenMaya

from amaterasu.base import utils
from amaterasu.base.dcc.animation import ANIM_CURVES_TYPE
from amaterasu.base.dcc.mesh.component import to_vertex
from amaterasu.base.dcc.node.dag import to_shape_dag_path

POLY_COMPONENT_TAGS: tuple[str, ...] = (".e[", ".f[", ".map[", ".vtxFace[")


def filter_animated(nodes: list[str] | None = None) -> utils.Result:
    """Selects nodes that are driven by animation curves.

    If a list of nodes is provided, it filters the list to only include
    animated nodes. Otherwise, it selects all animated nodes in the scene.

    Args:
        nodes (list[str] | None, optional): A list of nodes to filter.
            Defaults to None.

    Returns:
        utils.Result: The result of the operation.
    """
    result: utils.Result = utils.Result()

    anim_curves: list[str] = cmds.ls(type=ANIM_CURVES_TYPE)

    animated_set: set[str] = set()
    for curve in anim_curves:
        connections: list[str] = cmds.listConnections(curve) or []
        animated_set.update(connections)

    final_nodes: list[str]
    if nodes:
        final_nodes = list(set(nodes) & animated_set)

    else:
        final_nodes = list(animated_set)

    if not final_nodes:
        result.set_error("No animated nodes found.")
        return result

    cmds.select(*final_nodes, replace=True)
    return result


def get_selected_channel_box_plugs(
    is_attribute_only: bool = False,
) -> list[str]:
    """Gets a list of selected plugs (node.attribute) from the Channel Box.

    Returns:
        list[str]: A list of combined plug strings
            (e.g., ['pCube1.tx', 'pCube1.ty']).
    """
    cb_name: str = mel.eval("$gChannelBoxName=$gChannelBoxName;")
    if not cb_name:
        return []

    def _get_plugs(
        nodes: list[str] | None,
        attrs: list[str] | None,
    ) -> list[str]:
        """Creates a list of full plug names from nodes and attributes.

        Args:
            nodes (list[str] | None): A list of node names.
            attrs (list[str] | None): A list of attribute names.

        Returns:
            list[str]: A list of combined plug strings (e.g., ['node.attr']).
        """
        _plugs: list[str] = []
        for n, attr in product(nodes or [], attrs or []):
            long_attr: str = cmds.attributeName(f"{n}.{attr}", long=True)
            if is_attribute_only:
                _plugs.append(long_attr)
            else:
                _plugs.append(f"{n}.{long_attr}")

        return _plugs

    plugs: list[str] = []
    plugs.extend(
        _get_plugs(
            cmds.channelBox(cb_name, query=True, mainObjectList=True),  # type: ignore
            cmds.channelBox(cb_name, query=True, selectedMainAttributes=True),  # type: ignore
        )
    )

    plugs.extend(
        _get_plugs(
            cmds.channelBox(cb_name, query=True, shapeObjectList=True),  # type: ignore
            cmds.channelBox(cb_name, query=True, selectedShapeAttributes=True),  # type: ignore
        )
    )

    plugs.extend(
        _get_plugs(
            cmds.channelBox(cb_name, query=True, historyObjectList=True),  # type: ignore
            cmds.channelBox(
                cb_name, query=True, selectedHistoryAttributes=True
            ),  # type: ignore
        )
    )

    plugs.extend(
        _get_plugs(
            cmds.channelBox(cb_name, query=True, outputObjectList=True),  # type: ignore
            cmds.channelBox(cb_name, query=True, selectedOutputAttributes=True),  # type: ignore
        )
    )

    return plugs


def get_selected_display_layers() -> list[str]:
    """Gets a list of currently selected display layers from the Layer Editor.

    Retrieves the names of display layers that are currently highlighted
    in the Maya Layer Editor UI. The 'defaultLayer' is explicitly excluded
    from the results.

    Returns:
        list[str]: A list of selected display layer names. Returns an empty
            list if no layers are selected or if the UI cannot be found.
    """
    selected_layers: list[str] = []
    buttons: list[str] = (
        cmds.layout(
            "LayerEditorDisplayLayerLayout", query=True, childArray=True
        )
        or []  # type: ignore
    )
    for button in buttons:
        is_selected: bool = cmds.layerButton(button, query=True, select=True)  # type: ignore
        if not is_selected:
            continue

        layer_name: str = cmds.layerButton(button, query=True, name=True)  # type: ignore
        if layer_name == "defaultLayer":
            continue

        selected_layers.append(layer_name)

    return selected_layers


def _extract_weighted_points(
    sel_list: OpenMaya.MSelectionList,
    weights_by_shape: dict[str, dict[str, float]],
) -> None:
    """Extracts deformable components and soft selection weights from a list.

    Args:
        sel_list (OpenMaya.MSelectionList): Selection list from MRichSelection.
        weights_by_shape (dict[str, dict[str, float]]): Output mapping of
            full shape paths to ``{component_name: soft_weight}``.
    """
    for i in range(sel_list.length()):
        dag_path: OpenMaya.MDagPath
        comp: OpenMaya.MObject
        dag_path, comp = sel_list.getComponent(i)
        if comp.isNull():
            continue

        shape_dag: OpenMaya.MDagPath = to_shape_dag_path(dag_path)
        shape_path: str = shape_dag.fullPathName()
        shape_weights: dict[str, float] = weights_by_shape.setdefault(
            shape_path, {}
        )
        api_type: int = comp.apiType()

        if api_type in (
            OpenMaya.MFn.kMeshVertComponent,
            OpenMaya.MFn.kCurveCVComponent,
        ):
            tag: str = (
                "vtx" if api_type == OpenMaya.MFn.kMeshVertComponent else "cv"
            )
            fn_single: OpenMaya.MFnSingleIndexedComponent = (
                OpenMaya.MFnSingleIndexedComponent(comp)
            )
            has_weights: bool = fn_single.hasWeights
            for j in range(fn_single.elementCount):
                idx: int = fn_single.element(j)
                soft_w: float = (
                    fn_single.weight(j).influence if has_weights else 1.0
                )
                if soft_w <= 0.0:
                    continue

                point: str = f"{shape_path}.{tag}[{idx}]"
                shape_weights[point] = max(
                    shape_weights.get(point, 0.0), soft_w
                )

        elif api_type == OpenMaya.MFn.kSurfaceCVComponent:
            fn_double: OpenMaya.MFnDoubleIndexedComponent = (
                OpenMaya.MFnDoubleIndexedComponent(comp)
            )
            has_weights = fn_double.hasWeights
            for j in range(fn_double.elementCount):
                cv_u: int
                cv_v: int
                cv_u, cv_v = fn_double.getElement(j)
                soft_w = fn_double.weight(j).influence if has_weights else 1.0
                if soft_w <= 0.0:
                    continue

                point = f"{shape_path}.cv[{cv_u}][{cv_v}]"
                shape_weights[point] = max(
                    shape_weights.get(point, 0.0), soft_w
                )

        elif api_type == OpenMaya.MFn.kLatticeComponent:
            fn_triple: OpenMaya.MFnTripleIndexedComponent = (
                OpenMaya.MFnTripleIndexedComponent(comp)
            )
            has_weights = fn_triple.hasWeights
            for j in range(fn_triple.elementCount):
                lat_s: int
                lat_t: int
                lat_u: int
                lat_s, lat_t, lat_u = fn_triple.getElement(j)
                soft_w = fn_triple.weight(j).influence if has_weights else 1.0
                if soft_w <= 0.0:
                    continue

                point = f"{shape_path}.pt[{lat_s}][{lat_t}][{lat_u}]"
                shape_weights[point] = max(
                    shape_weights.get(point, 0.0), soft_w
                )


def get_soft_selection_weights(
    include_symmetry: bool = True,
) -> dict[str, dict[str, float]]:
    """Collects deformable points and their soft selection weights per shape.

    Converts polygon edges, faces, UVs, and vertex-faces to vertices
    temporarily so Maya evaluates soft selection falloff identically to a
    vertex selection, then restores the original selection. When soft
    selection is disabled, selected components are returned with weight 1.0.

    Args:
        include_symmetry (bool, optional): Whether to include Maya's symmetry
            selection. Defaults to True.

    Returns:
        dict[str, dict[str, float]]: Mapping of full shape paths to
            ``{component_name: soft_weight}``.
    """
    original_selection: list[str] = cmds.ls(selection=True)
    if not original_selection:
        return {}

    flat_selection: list[str] = cmds.ls(selection=True, flatten=True)
    poly_components: list[str] = []
    other_components: list[str] = []
    for item in flat_selection:
        if "." not in item:
            continue

        if any(tag in item for tag in POLY_COMPONENT_TAGS):
            poly_components.append(item)
        else:
            other_components.append(item)

    switched_selection: bool = False
    weights_by_shape: dict[str, dict[str, float]] = {}

    try:
        if poly_components:
            converted: list[str] = to_vertex(poly_components)
            targets: list[str] = list(
                dict.fromkeys(converted + other_components)
            )
            if not targets:
                return {}

            cmds.select(*targets, replace=True)
            switched_selection = True

        rich_sel: OpenMaya.MRichSelection = OpenMaya.MGlobal.getRichSelection()
        _extract_weighted_points(rich_sel.getSelection(), weights_by_shape)
        if include_symmetry:
            _extract_weighted_points(rich_sel.getSymmetry(), weights_by_shape)

    finally:
        if switched_selection:
            cmds.select(*original_selection, replace=True)

    return {
        shape: point_map
        for shape, point_map in weights_by_shape.items()
        if point_map
    }
