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
"""Generates nodes along NURBS curves using matrix constraints."""

from __future__ import annotations

from maya import cmds
from maya.api import OpenMaya

from amaterasu.base import dcc, framework, utils, widgets
from amaterasu.base.qt import QtCore, QtWidgets

__product__: str = "Curve Rivet"
__version__: str = "1.20"
_logger: utils.Logger = utils.get_logger(__product__)

NODE_TYPE_TRANSFORM: int = 0
NODE_TYPE_LOCATOR: int = 1
NODE_TYPE_JOINT: int = 2


class Settings(framework.ToolSettings):
    """Settings for the Curve Rivet tool.

    Attributes:
        window_geo (framework.Variant[str]): The saved window geometry.
        node_type (framework.Variant[int]): The type of node to create
            (0: Transform, 1: Locator, 2: Joint).
        divisions (framework.Variant[int]): The number of rivet nodes to
            generate along each curve.
        use_up_vector (framework.Variant[bool]): Whether to use a custom up
            vector for orientation calculations.
        up_vector (framework.Variant[list[float]]): The custom up vector axis
            used when use_up_vector is enabled.
    """

    window_geo: framework.Variant[str] = framework.Variant("")
    node_type: framework.Variant[int] = framework.Variant(NODE_TYPE_TRANSFORM)
    divisions: framework.Variant[int] = framework.Variant(4)
    use_up_vector: framework.Variant[bool] = framework.Variant(False)
    up_vector: framework.Variant[list[float]] = framework.Variant(
        [0.0, 1.0, 0.0]
    )


class MainWindow(framework.StandardToolWindow[Settings]):
    """Main window for the Curve Rivet tool."""

    def __init__(
        self,
        parent: QtWidgets.QWidget | None = None,
        flag: QtCore.Qt.WindowType = QtCore.Qt.WindowType.Window,
        unique_id: str = "",
    ) -> None:
        """Initializes the main window.

        Args:
            parent (QtWidgets.QWidget | None, optional): The parent widget.
                Defaults to None.
            flag (QtCore.Qt.WindowType, optional): The Qt window flags.
                Defaults to Window.
            unique_id (str, optional): A unique identifier for restoring
                window states. Defaults to "".
        """
        super().__init__(parent, flag, unique_id)
        self.setWindowTitle(__product__)
        self.resize(400, 200)

        self.__form_layout: widgets.FormLayout
        self.__use_up_vector: QtWidgets.QCheckBox
        self.__up_vector_idx: int

    def create_ui(self, parent: QtWidgets.QWidget) -> None:
        """Creates the tool-specific user interface elements.

        Args:
            parent (QtWidgets.QWidget): The parent widget for UI containment.
        """
        self.__form_layout = widgets.FormLayout(parent)

        node_type = QtWidgets.QComboBox(parent)
        node_type.addItems(["Transform", "Locator", "Joint"])
        node_type.setMinimumWidth(70)
        self.__form_layout.addRow(widgets.FormLabel("Node Type"), node_type)

        divisions = QtWidgets.QSpinBox(parent)
        divisions.setRange(2, 999)
        divisions.setMinimumWidth(70)
        self.__form_layout.addRow(widgets.FormLabel("Divisions"), divisions)

        self.__form_layout.addRow(widgets.HorizontalLine(parent))

        self.__use_up_vector = QtWidgets.QCheckBox("Use Up Vector", parent)
        self.__use_up_vector.toggled.connect(self.set_valid_options)
        self.__form_layout.addRow("", self.__use_up_vector)

        up_vector = widgets.ThreeDoubleSpinBox(parent)
        up_vector.set_decimals(4)
        self.__form_layout.addRow(widgets.FormLabel("Up Vector"), up_vector)
        self.__up_vector_idx = self.__form_layout.row_id()

        settings: Settings = self.tool_settings()
        settings.window_geo.bind(
            setter=self.restoreGeometry,
            getter=self.saveGeometry,
            encoder=utils.qt_to_ascii,
            decoder=utils.ascii_to_qt,
        )
        settings.node_type.bind(
            setter=node_type.setCurrentIndex,
            getter=node_type.currentIndex,
        )
        settings.divisions.bind(
            setter=divisions.setValue,
            getter=divisions.value,
        )
        settings.use_up_vector.bind(
            setter=self.__use_up_vector.setChecked,
            getter=self.__use_up_vector.isChecked,
        )
        settings.up_vector.bind(
            setter=up_vector.set_value,
            getter=up_vector.value,
        )
        self.set_valid_options()

    @QtCore.Slot()
    def set_valid_options(self) -> None:
        """Synchronizes UI option states based on the up vector toggle."""
        self.__form_layout.set_row_enabled(
            self.__up_vector_idx, self.__use_up_vector.isChecked()
        )

    @dcc.undo
    def apply(self) -> None:
        """Saves settings and executes the curve rivet creation."""
        self.save_settings()
        main(self.tool_settings())


# TODO: Consider moving to amaterasu.base (e.g., dcc.rig or dcc.node).
def extract_base_name(node: str) -> str:
    """Extracts the short base name from a DAG path or namespaced node.

    Args:
        node (str): The full or partial node name.

    Returns:
        str: The extracted base name prefix.
    """
    short_name: str = node.split("|")[-1].split(":")[-1]
    return short_name.split("_")[0]


# TODO: Consider moving to amaterasu.base (e.g., dcc.rig).
def connect_mult_matrix(
    base_name: str,
    source_plugs: list[str],
    target_plug: str,
) -> str:
    """Creates a multMatrix node and connects the specified matrix plugs.

    Args:
        base_name (str): The naming prefix for the multMatrix node.
        source_plugs (list[str]): Ordered list of source matrix plugs.
        target_plug (str): The destination plug to connect the matrix sum to.

    Returns:
        str: The name of the created multMatrix node.
    """
    mult_matrix: str = cmds.createNode(
        "multMatrix", name=f"{base_name}_multMtx"
    )
    for i, plug in enumerate(source_plugs):
        cmds.connectAttr(plug, f"{mult_matrix}.matrixIn[{i}]")

    cmds.connectAttr(f"{mult_matrix}.matrixSum", target_plug)
    return mult_matrix


# TODO: Consider moving to amaterasu.base (e.g., dcc.rig).
def connect_decompose_matrix(
    prefix: str,
    matrix_plug: str,
    target: str,
) -> str:
    """Creates a decomposeMatrix node and connects it to a target transform.

    Args:
        prefix (str): The naming prefix for the decomposeMatrix node.
        matrix_plug (str): The source matrix plug to decompose.
        target (str): The destination transform node name.

    Returns:
        str: The name of the created decomposeMatrix node.
    """
    decompose_mtx: str = cmds.createNode(
        "decomposeMatrix", name=f"{prefix}_decomposeMtx"
    )
    cmds.connectAttr(matrix_plug, f"{decompose_mtx}.inputMatrix")
    cmds.connectAttr(
        f"{target}.rotateOrder", f"{decompose_mtx}.inputRotateOrder"
    )
    cmds.connectAttr(f"{decompose_mtx}.outputTranslate", f"{target}.translate")
    cmds.connectAttr(f"{decompose_mtx}.outputRotate", f"{target}.rotate")
    cmds.connectAttr(f"{decompose_mtx}.outputScale", f"{target}.scale")
    cmds.connectAttr(f"{decompose_mtx}.outputShear", f"{target}.shear")
    # TODO: Cancel joint orient.
    return decompose_mtx


# TODO: Consider moving to amaterasu.base (e.g., dcc.node or dcc.api).
def _get_curve_fn(node: str) -> OpenMaya.MFnNurbsCurve:
    """Returns an MFnNurbsCurve function set for the specified curve node.

    Args:
        node (str): The curve transform or shape node name.

    Returns:
        OpenMaya.MFnNurbsCurve: The NURBS curve function set.
    """
    selection_list: OpenMaya.MSelectionList = OpenMaya.MSelectionList()
    selection_list.add(node)
    return OpenMaya.MFnNurbsCurve(selection_list.getDagPath(0))


def _create_space_node(curve: str, base_name: str) -> str:
    """Creates a space transform that tracks the specified curve transform.

    Args:
        curve (str): The source curve transform node name.
        base_name (str): The naming prefix for created nodes.

    Returns:
        str: The name of the created space transform node.
    """
    curve_parents: list[str] = (
        cmds.listRelatives(curve, parent=True, path=True) or []
    )
    if curve_parents:
        curve_space: str = cmds.createNode(
            "transform", name=f"{base_name}Space_null", parent=curve_parents[0]
        )
    else:
        curve_space = cmds.createNode(
            "transform", name=f"{base_name}Space_null"
        )

    space_decompose: str = cmds.createNode(
        "decomposeMatrix", name=f"{base_name}Space_decomposeMtx"
    )
    connect_mult_matrix(
        f"{base_name}Space",
        [
            f"{curve}.matrix",
            f"{curve}.parentMatrix[0]",
            f"{curve_space}.parentInverseMatrix[0]",
        ],
        f"{space_decompose}.inputMatrix",
    )
    cmds.connectAttr(
        f"{curve_space}.rotateOrder", f"{space_decompose}.inputRotateOrder"
    )
    cmds.connectAttr(
        f"{space_decompose}.outputTranslate", f"{curve_space}.translate"
    )
    cmds.connectAttr(f"{space_decompose}.outputRotate", f"{curve_space}.rotate")
    cmds.connectAttr(f"{space_decompose}.outputScale", f"{curve_space}.scale")
    cmds.connectAttr(f"{space_decompose}.outputShear", f"{curve_space}.shear")
    return curve_space


def _create_rivet_matrix(
    curve_shape: str,
    prefix: str,
    parameter: float,
    use_up_vector: bool,
    up_vector: list[float],
) -> str:
    """Builds a fourByFourMatrix node evaluated at a curve parameter.

    Args:
        curve_shape (str): The NURBS curve shape node name.
        prefix (str): The naming prefix for created nodes.
        parameter (float): The curve parameter value to evaluate.
        use_up_vector (bool): Whether to calculate orientation using a custom
            up vector instead of the curve normal.
        up_vector (list[float]): The custom up vector axis.

    Returns:
        str: The name of the created fourByFourMatrix node.
    """
    curve_info: str = cmds.createNode("pointOnCurveInfo", name=f"{prefix}_poci")
    cmds.setAttr(f"{curve_info}.parameter", parameter)
    cmds.connectAttr(f"{curve_shape}.local", f"{curve_info}.inputCurve")

    mtx_4x4: str = cmds.createNode("fourByFourMatrix", name=f"{prefix}_4x4mtx")

    # Position
    cmds.connectAttr(f"{curve_info}.positionX", f"{mtx_4x4}.in30")
    cmds.connectAttr(f"{curve_info}.positionY", f"{mtx_4x4}.in31")
    cmds.connectAttr(f"{curve_info}.positionZ", f"{mtx_4x4}.in32")

    # Tangent (X-Axis)
    cmds.connectAttr(f"{curve_info}.normalizedTangentX", f"{mtx_4x4}.in00")
    cmds.connectAttr(f"{curve_info}.normalizedTangentY", f"{mtx_4x4}.in01")
    cmds.connectAttr(f"{curve_info}.normalizedTangentZ", f"{mtx_4x4}.in02")

    # Binormal (Z-Axis) = Tangent x UpVector (or Normal)
    binormal_vp: str = cmds.createNode(
        "vectorProduct", name=f"{prefix}Binormal_vp"
    )
    cmds.setAttr(f"{binormal_vp}.operation", 2)
    cmds.setAttr(f"{binormal_vp}.normalizeOutput", True)
    cmds.connectAttr(f"{curve_info}.normalizedTangent", f"{binormal_vp}.input1")
    cmds.connectAttr(f"{binormal_vp}.outputX", f"{mtx_4x4}.in20")
    cmds.connectAttr(f"{binormal_vp}.outputY", f"{mtx_4x4}.in21")
    cmds.connectAttr(f"{binormal_vp}.outputZ", f"{mtx_4x4}.in22")

    if use_up_vector:
        cmds.setAttr(f"{binormal_vp}.input2", *up_vector)

        # Normal (Y-Axis) = Binormal x Tangent
        normal_vp: str = cmds.createNode(
            "vectorProduct", name=f"{prefix}Normal_vp"
        )
        cmds.setAttr(f"{normal_vp}.operation", 2)
        cmds.setAttr(f"{normal_vp}.normalizeOutput", True)
        cmds.connectAttr(f"{binormal_vp}.output", f"{normal_vp}.input1")
        cmds.connectAttr(
            f"{curve_info}.normalizedTangent", f"{normal_vp}.input2"
        )
        cmds.connectAttr(f"{normal_vp}.outputX", f"{mtx_4x4}.in10")
        cmds.connectAttr(f"{normal_vp}.outputY", f"{mtx_4x4}.in11")
        cmds.connectAttr(f"{normal_vp}.outputZ", f"{mtx_4x4}.in12")

    else:
        cmds.connectAttr(
            f"{curve_info}.normalizedNormal", f"{binormal_vp}.input2"
        )

        # Normal (Y-Axis)
        cmds.connectAttr(f"{curve_info}.normalizedNormalX", f"{mtx_4x4}.in10")
        cmds.connectAttr(f"{curve_info}.normalizedNormalY", f"{mtx_4x4}.in11")
        cmds.connectAttr(f"{curve_info}.normalizedNormalZ", f"{mtx_4x4}.in12")

    return mtx_4x4


def _create_rivet_node(prefix: str, node_type: int, parent: str) -> str:
    """Creates a rivet node of the specified type under the parent transform.

    Args:
        prefix (str): The naming prefix for the created node.
        node_type (int): The node type to create
            (0: Transform, 1: Locator, 2: Joint).
        parent (str): The parent transform node name.

    Returns:
        str: The name of the created rivet node.
    """
    if node_type == NODE_TYPE_TRANSFORM:
        rivet: str = cmds.createNode(
            "transform", name=f"{prefix}_null", parent=parent
        )
        cmds.setAttr(f"{rivet}.displayLocalAxis", True)
        return rivet

    if node_type == NODE_TYPE_LOCATOR:
        rivet = cmds.spaceLocator(name=f"{prefix}_loc")[0]  # type: ignore
        return cmds.parent(rivet, parent)[0]

    rivet = cmds.createNode("joint", name=f"{prefix}_jnt", parent=parent)
    cmds.setAttr(f"{rivet}.jointOrient", 0.0, 0.0, 0.0, type="double3")
    end_joint: str = cmds.createNode(
        "joint", name=f"{prefix}End_jnt", parent=rivet
    )
    cmds.setAttr(f"{end_joint}.translateX", 10.0)
    cmds.setAttr(f"{end_joint}.visibility", False)
    return rivet


def apply(
    curves: list[str],
    node_type: int = NODE_TYPE_TRANSFORM,
    divisions: int = 4,
    use_up_vector: bool = False,
    up_vector: list[float] | None = None,
) -> bool:
    """Generates nodes along NURBS curves using matrix constraints.

    Args:
        curves (list[str]): List of NURBS curve transform node names.
        node_type (int, optional): The type of node to create
            (0: Transform, 1: Locator, 2: Joint). Defaults to
            NODE_TYPE_TRANSFORM.
        divisions (int, optional): The number of nodes to generate along each
            curve. Must be at least 2. Defaults to 4.
        use_up_vector (bool, optional): Whether to use a custom up vector for
            orientation calculations. Defaults to False.
        up_vector (list[float] | None, optional): The custom up vector axis.
            Defaults to None ([0.0, 1.0, 0.0]).

    Returns:
        bool: True if rivets were created for at least one curve, False
            otherwise.
    """
    if divisions < 2:
        _logger.error("Divisions must be at least 2.")
        return False

    if not up_vector:
        up_vector = [0.0, 1.0, 0.0]

    processed: bool = False
    for curve in curves:
        curve_shapes: list[str] = (
            cmds.listRelatives(
                curve,
                shapes=True,
                type="nurbsCurve",
                noIntermediate=True,
                path=True,
            )
            or []
        )
        if not curve_shapes:
            _logger.warning(
                "%s has no valid NURBS curve shape. Skipped.", curve
            )
            continue

        curve_shape: str = curve_shapes[0]
        base_name: str = extract_base_name(curve)
        curve_space: str = _create_space_node(curve, base_name)

        curve_fn: OpenMaya.MFnNurbsCurve = _get_curve_fn(curve_shape)
        length: float = curve_fn.length()
        rivets: list[str] = []
        for i in range(divisions):
            prefix: str = f"{base_name}P{i}"
            distance: float = (
                length if i == divisions - 1 else length / (divisions - 1) * i
            )
            parameter: float = curve_fn.findParamFromLength(distance)

            mtx_4x4: str = _create_rivet_matrix(
                curve_shape,
                prefix,
                parameter,
                use_up_vector,
                up_vector,
            )
            rivet: str = _create_rivet_node(prefix, node_type, curve_space)
            connect_decompose_matrix(prefix, f"{mtx_4x4}.output", rivet)
            rivets.append(rivet)

        dcc.node.hide_history([curve_space, *rivets])
        processed = True

    return processed


def option(unique_id: str = "") -> None:
    """Initializes and displays the tool option window.

    Args:
        unique_id (str, optional): A unique identifier for restoring
            window states. Defaults to "".
    """
    window: MainWindow = MainWindow(unique_id=unique_id)
    window.show()


def main(settings: Settings | None = None) -> None:
    """Executes the curve rivet creation on currently selected curves.

    Args:
        settings (Settings | None, optional): The tool settings instance.
            Loads the default settings if None. Defaults to None.
    """
    nodes: list[str] = cmds.ls(selection=True)
    if not nodes:
        _logger.error("Select NURBS curves to create curve rivets.")
        return

    if settings is None:
        settings = Settings.instance(__name__, True)

    result: bool = apply(
        nodes,
        settings.node_type.value(),
        settings.divisions.value(),
        settings.use_up_vector.value(),
        settings.up_vector.value(),
    )
    if result:
        cmds.select(*nodes)
        _logger.info("Done.")
