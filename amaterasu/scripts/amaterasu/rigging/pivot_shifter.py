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
"""Creates a controller with an adjustable pivot to drive target nodes."""

from __future__ import annotations

from maya import cmds

from amaterasu.base import dcc, framework, utils, widgets
from amaterasu.base.qt import QtCore, QtWidgets

from . import create_controller

__product__: str = "Pivot Shifter"
__version__: str = "1.20"
_logger: utils.Logger = utils.get_logger(__product__)

PLUGIN_NAME: str = "quatNodes.mll"


class Settings(framework.ToolSettings):
    """Settings for the Pivot Shifter tool.

    Attributes:
        window_geo (framework.Variant[str]): The saved window geometry.
        delete_guide (framework.Variant[bool]): Whether to delete the guide
            node after building the rig.
    """

    window_geo: framework.Variant[str] = framework.Variant("")
    delete_guide: framework.Variant[bool] = framework.Variant(True)


class MainWindow(framework.ToolWindow[Settings]):
    """Main window for the Pivot Shifter tool."""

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

        self.__guide: widgets.NodePicker
        self.__targets: widgets.NodePicker

    def create_ui(self, parent: QtWidgets.QWidget) -> None:
        """Creates the tool-specific user interface elements.

        Args:
            parent (QtWidgets.QWidget): The parent widget for UI containment.
        """
        main_layout: QtWidgets.QVBoxLayout = QtWidgets.QVBoxLayout(parent)
        main_layout.setContentsMargins(0, 0, 0, 0)

        form_layout: widgets.FormLayout = widgets.FormLayout(parent)
        main_layout.addLayout(form_layout)

        self.__guide = widgets.NodePicker(parent, multi_select=False)
        form_layout.addRow(widgets.FormLabel("Guide"), self.__guide)

        self.__targets = widgets.NodePicker(parent, multi_select=True)
        form_layout.addRow(widgets.FormLabel("Targets"), self.__targets)

        delete_guide = QtWidgets.QCheckBox("Delete Guide", parent)
        form_layout.addRow("", delete_guide)

        button: QtWidgets.QPushButton = QtWidgets.QPushButton("Build", parent)
        button.clicked.connect(self.apply)
        main_layout.addStretch(True)
        main_layout.addWidget(button)

        settings: Settings = self.tool_settings()
        settings.window_geo.bind(
            setter=self.restoreGeometry,
            getter=self.saveGeometry,
            encoder=utils.qt_to_ascii,
            decoder=utils.ascii_to_qt,
        )
        settings.delete_guide.bind(
            setter=delete_guide.setChecked,
            getter=delete_guide.isChecked,
        )

    @dcc.undo
    def apply(self) -> None:
        """Validates inputs and builds the pivot shifter rig."""
        self.save_settings()

        guide: str = self.__guide.text()
        if not guide:
            _logger.error(
                "A guide node is required to build the Pivot Shifter rig."
            )
            return

        targets: list[str] = self.__targets.text_as_list()
        if not targets:
            _logger.error(
                "At least one target node is required to build the Pivot "
                "Shifter rig."
            )
            return

        settings: Settings = self.tool_settings()
        apply(guide, targets, settings.delete_guide.value())
        _logger.info("Done.")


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
def cancel_joint_orient(prefix: str, target: str, decompose_mtx: str) -> str:
    """Creates quaternion nodes to cancel out joint orientation.

    Args:
        prefix (str): The naming prefix for created nodes.
        target (str): The target joint node name.
        decompose_mtx (str): The decomposeMatrix node driving the target.

    Returns:
        str: The output rotate plug name after canceling joint orient.
    """
    joint_orient_quat: str = cmds.createNode(
        "eulerToQuat", name=f"{prefix}_etq"
    )
    cmds.connectAttr(
        f"{target}.jointOrient", f"{joint_orient_quat}.inputRotate"
    )

    invert_joint_orient_quat: str = cmds.createNode(
        "quatInvert", name=f"{prefix}_qi"
    )
    cmds.connectAttr(
        f"{joint_orient_quat}.outputQuat",
        f"{invert_joint_orient_quat}.inputQuat",
    )

    remove_orient_prod: str = cmds.createNode("quatProd", name=f"{prefix}_qp")
    cmds.connectAttr(
        f"{decompose_mtx}.outputQuat",
        f"{remove_orient_prod}.input1Quat",
    )
    cmds.connectAttr(
        f"{invert_joint_orient_quat}.outputQuat",
        f"{remove_orient_prod}.input2Quat",
    )

    joint_orient_euler: str = cmds.createNode(
        "quatToEuler", name=f"{prefix}_qte"
    )
    cmds.connectAttr(
        f"{remove_orient_prod}.outputQuat",
        f"{joint_orient_euler}.inputQuat",
    )
    cmds.connectAttr(
        f"{target}.rotateOrder",
        f"{joint_orient_euler}.inputRotateOrder",
    )
    return f"{joint_orient_euler}.outputRotate"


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


def apply(
    guide: str,
    targets: list[str],
    delete_guide: bool = True,
) -> None:
    """Builds a pivot shifter rig based on a guide node to drive targets.

    Args:
        guide (str): The guide node used to position the controller space.
        targets (list[str]): Target transform or joint nodes to be driven.
        delete_guide (bool, optional): Whether to delete the guide node after
            building the rig. Defaults to True.
    """
    dcc.plugin.load(PLUGIN_NAME)

    base_name: str = extract_base_name(guide)
    guide_parents: list[str] = (
        cmds.listRelatives(guide, parent=True, path=True) or []
    )

    # Controller Space
    if guide_parents:
        controller_space: str = cmds.createNode(
            "transform",
            name=f"{base_name}Space_null",
            parent=guide_parents[0],
        )
    else:
        controller_space = cmds.createNode(
            "transform", name=f"{base_name}Space_null"
        )
    cmds.matchTransform(controller_space, guide)

    # Controller
    main_ctrl: str = create_controller.Cube().create(
        "", base_name, "ctrl", 1.0, None, None, 0, controller_space
    )

    # Pivot
    pivot_ctrl: str = create_controller.Locator().create(
        "", f"{base_name}Pivot", "ctrl", 1.5, None, None, 0, main_ctrl
    )
    cmds.connectAttr(f"{pivot_ctrl}.translate", f"{main_ctrl}.rotatePivot")
    cmds.connectAttr(f"{pivot_ctrl}.translate", f"{main_ctrl}.scalePivot")
    dcc.attribute.lock_and_hide([pivot_ctrl], False, True, True, True)

    # Setup per target
    target_spaces: list[str] = []
    for target in targets:
        target_base_name: str = extract_base_name(target)
        prefix: str = f"{base_name}{target_base_name}"

        target_space: str = cmds.createNode(
            "transform",
            name=f"{prefix}Space_null",
            parent=target,
        )
        cmds.setAttr(f"{target_space}.visibility", False)
        cmds.setAttr(f"{target_space}.hiddenInOutliner", True)
        target_space = cmds.parent(target_space, main_ctrl)[0]
        dcc.attribute.lock_and_hide([target_space], True, True, True, True)

        decompose_mtx: str = cmds.createNode(
            "decomposeMatrix",
            name=f"{prefix}_decomposeMtx",
        )
        cmds.connectAttr(
            f"{target}.rotateOrder", f"{decompose_mtx}.inputRotateOrder"
        )

        connect_mult_matrix(
            prefix,
            [
                f"{target_space}.matrix",
                f"{main_ctrl}.matrix",
                f"{controller_space}.matrix",
                f"{controller_space}.parentMatrix[0]",
                f"{target}.parentInverseMatrix[0]",
            ],
            f"{decompose_mtx}.inputMatrix",
        )

        rotate_plug: str = f"{decompose_mtx}.outputRotate"
        if cmds.objectType(target) == "joint":
            rotate_plug = cancel_joint_orient(prefix, target, decompose_mtx)

        cmds.connectAttr(
            f"{decompose_mtx}.outputTranslate",
            f"{target}.translate",
            force=True,
        )
        cmds.connectAttr(rotate_plug, f"{target}.rotate", force=True)
        cmds.connectAttr(
            f"{decompose_mtx}.outputScale", f"{target}.scale", force=True
        )
        cmds.connectAttr(
            f"{decompose_mtx}.outputShear", f"{target}.shear", force=True
        )
        target_spaces.append(target_space)

    # TODO: Consider moving outliner refresh to amaterasu.base (e.g., dcc.ui).
    for panel in cmds.getPanel(type="outlinerPanel") or []:
        cmds.outlinerEditor(panel, edit=True, refresh=True)

    dcc.node.hide_history(
        [controller_space, main_ctrl, pivot_ctrl, *target_spaces, *targets]
    )
    if delete_guide:
        cmds.delete(guide)


def main(unique_id: str = "") -> None:
    """Initializes and displays the main application window.

    Args:
        unique_id (str, optional): A unique identifier for restoring
            window states. Defaults to "".
    """
    window: MainWindow = MainWindow(unique_id=unique_id)
    window.show()
