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
"""Constrains nodes to geometry using follicles and matrix calculations."""

from __future__ import annotations

from enum import IntEnum

from maya import cmds
from maya.api import OpenMaya

from amaterasu.base import dcc, framework, utils, widgets
from amaterasu.base.qt import QtCore, QtWidgets

__product__: str = "Geometry Constraint"
__version__: str = "1.20"
_logger: utils.Logger = utils.get_logger(__product__)

PLUGIN_NAME: str = "quatNodes.mll"
SUPPORTED_SHAPE_TYPES: tuple[str, ...] = ("mesh", "nurbsSurface")


class ConstraintMode(IntEnum):
    """Constraint types supported by the geometry constraint rig."""

    PARENT = 0
    POINT = 1


class Settings(framework.ToolSettings):
    """Settings for the Geometry Constraint tool.

    Attributes:
        window_geo (framework.Variant[str]): The saved window geometry.
        mode (framework.Variant[int]): The constraint mode
            (0: Parent, 1: Point).
    """

    window_geo: framework.Variant[str] = framework.Variant("")
    mode: framework.Variant[int] = framework.Variant(0)  # 0:Parent 1:Point


class MainWindow(framework.ToolWindow[Settings]):
    """Main window for the Geometry Constraint tool."""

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
        self.resize(400, 160)

        self.__geometry: widgets.NodePicker
        self.__markers: widgets.NodePicker

    def create_ui(self, parent: QtWidgets.QWidget) -> None:
        """Creates the tool-specific user interface elements.

        Args:
            parent (QtWidgets.QWidget): The parent widget for UI containment.
        """
        main_layout: QtWidgets.QVBoxLayout = QtWidgets.QVBoxLayout(parent)
        main_layout.setContentsMargins(0, 0, 0, 0)

        form_layout: widgets.FormLayout = widgets.FormLayout(parent)
        main_layout.addLayout(form_layout)

        mode: QtWidgets.QComboBox = QtWidgets.QComboBox(parent)
        mode.addItem("Parent")
        mode.addItem("Point")
        form_layout.addRow(widgets.FormLabel("Mode"), mode)

        form_layout.addRow(widgets.HorizontalLine(parent))

        self.__geometry = widgets.NodePicker(parent, multi_select=False)
        self.__geometry.set_placeholder_text("Select a mesh or NURBS surface.")
        form_layout.addRow(widgets.FormLabel("Geometry"), self.__geometry)

        self.__markers = widgets.NodePicker(parent, multi_select=True)
        self.__markers.set_placeholder_text(
            "Select transform nodes to constrain."
        )
        form_layout.addRow(widgets.FormLabel("Markers"), self.__markers)

        main_layout.addStretch(True)

        button: QtWidgets.QPushButton = QtWidgets.QPushButton("Build", parent)
        button.clicked.connect(self.apply)
        main_layout.addWidget(button)

        settings: Settings = self.tool_settings()
        settings.window_geo.bind(
            setter=self.restoreGeometry,
            getter=self.saveGeometry,
            encoder=utils.qt_to_ascii,
            decoder=utils.ascii_to_qt,
        )
        settings.mode.bind(
            setter=mode.setCurrentIndex,
            getter=mode.currentIndex,
        )

    @dcc.undo
    def apply(self) -> None:
        """Validates inputs and builds the geometry constraint rig."""
        self.save_settings()

        geometry: str = self.__geometry.text()
        markers: list[str] = self.__markers.text_as_list()
        if not geometry or not markers:
            _logger.error(
                "Geometry and Marker nodes are required to apply Geometry Constraint."
            )
            return

        settings: Settings = self.tool_settings()
        result: bool = apply(
            geometry,
            markers,
            mode=ConstraintMode(settings.mode.value()),
        )
        if result:
            cmds.select(*markers)
            _logger.info("Done.")


# TODO: Consider moving to amaterasu.base (e.g., dcc.node).
def get_short_name(node: str) -> str:
    """Extracts the short node name without DAG paths or namespaces.

    Args:
        node (str): The full or partial node name.

    Returns:
        str: The short node name without namespaces.
    """
    return node.split("|")[-1].split(":")[-1]


# TODO: Consider moving to amaterasu.base (e.g., dcc.node).
def get_geometry_shape(geometry: str) -> tuple[str, str] | None:
    """Retrieves the first non-intermediate supported shape node.

    Args:
        geometry (str): The transform node name of the target geometry.

    Returns:
        tuple[str, str] | None: A tuple of (shape_name, shape_type), or None
            if no supported shape is found.
    """
    shapes: list[str] = (
        cmds.listRelatives(
            geometry, shapes=True, path=True, noIntermediate=True
        )
        or []
    )
    if not shapes:
        _logger.error(
            f"Failed to get a shape node from the target geometry: {geometry}"
        )
        return None

    shape: str = shapes[0]
    shape_type: str = cmds.objectType(shape)  # type: ignore
    if shape_type not in SUPPORTED_SHAPE_TYPES:
        _logger.error(
            f"Unsupported geometry type '{shape_type}'. "
            "Select a mesh or NURBS surface."
        )
        return None

    return shape, shape_type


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
def connect_matrix_constraint(
    prefix: str,
    source: str,
    target: str,
    mode: int = ConstraintMode.PARENT,
) -> None:
    """Connects a source node to a target node using matrix nodes.

    Maintains the initial transform offset between the source and target.

    Args:
        prefix (str): The naming prefix for created utility nodes.
        source (str): The driving transform node name.
        target (str): The constrained target transform node name.
        mode (int, optional): Constraint mode (0: Parent, 1: Point).
            Defaults to ConstraintMode.PARENT.
    """
    source_plug: str = f"{source}.worldMatrix[0]"
    if mode == ConstraintMode.POINT:
        pick_mtx: str = cmds.createNode("pickMatrix", name=f"{prefix}_pickMtx")
        cmds.setAttr(f"{pick_mtx}.useRotate", False)
        cmds.setAttr(f"{pick_mtx}.useScale", False)
        cmds.setAttr(f"{pick_mtx}.useShear", False)
        cmds.connectAttr(source_plug, f"{pick_mtx}.inputMatrix")
        source_plug = f"{pick_mtx}.outputMatrix"

    source_mtx: OpenMaya.MMatrix = OpenMaya.MMatrix(cmds.getAttr(source_plug))
    target_mtx: OpenMaya.MMatrix = OpenMaya.MMatrix(
        cmds.getAttr(f"{target}.worldMatrix[0]")
    )
    offset_mtx: OpenMaya.MMatrix = target_mtx * source_mtx.inverse()

    mult_mtx: str = cmds.createNode("multMatrix", name=f"{prefix}_multMtx")
    offset_mtx_list: list[float] = list(offset_mtx)  # type: ignore
    cmds.setAttr(f"{mult_mtx}.matrixIn[0]", offset_mtx_list, type="matrix")
    cmds.connectAttr(source_plug, f"{mult_mtx}.matrixIn[1]")
    cmds.connectAttr(
        f"{target}.parentInverseMatrix[0]", f"{mult_mtx}.matrixIn[2]"
    )

    decompose_mtx: str = cmds.createNode(
        "decomposeMatrix", name=f"{prefix}_decomposeMtx"
    )
    cmds.connectAttr(f"{mult_mtx}.matrixSum", f"{decompose_mtx}.inputMatrix")
    cmds.connectAttr(
        f"{target}.rotateOrder", f"{decompose_mtx}.inputRotateOrder"
    )

    cmds.connectAttr(
        f"{decompose_mtx}.outputTranslate", f"{target}.translate", force=True
    )

    if mode == ConstraintMode.PARENT:
        rotate_plug: str = f"{decompose_mtx}.outputRotate"
        if cmds.objectType(target) == "joint":
            rotate_plug = cancel_joint_orient(prefix, target, decompose_mtx)

        cmds.connectAttr(rotate_plug, f"{target}.rotate", force=True)


# TODO: Consider moving to amaterasu.base (e.g., dcc.rig).
def create_follicle(
    name: str,
    geometry: str,
    geo_shape: str,
    shape_type: str,
    u_param: float,
    v_param: float,
) -> tuple[str, str]:
    """Creates and connects a follicle node attached to a geometry.

    Args:
        name (str): The base name for the follicle nodes.
        geometry (str): The transform node of the target geometry.
        geo_shape (str): The shape node of the target geometry.
        shape_type (str): The Maya node type ("mesh" or "nurbsSurface").
        u_param (float): Normalized U parameter in the range [0.0, 1.0].
        v_param (float): Normalized V parameter in the range [0.0, 1.0].

    Returns:
        tuple[str, str]: A tuple of (follicle_transform, follicle_shape).
    """
    follicle_transform: str = cmds.createNode(
        "transform", name=f"{name}_follicle"
    )
    cmds.setAttr(f"{follicle_transform}.visibility", False)
    cmds.setAttr(f"{follicle_transform}.inheritsTransform", False)

    follicle_shape: str = cmds.createNode(
        "follicle",
        name=f"{name}_follicleShape",
        parent=follicle_transform,
    )
    cmds.setAttr(f"{follicle_shape}.parameterU", u_param)
    cmds.setAttr(f"{follicle_shape}.parameterV", v_param)

    if shape_type == "mesh":
        cmds.connectAttr(f"{geo_shape}.outMesh", f"{follicle_shape}.inputMesh")
    else:
        cmds.connectAttr(f"{geo_shape}.local", f"{follicle_shape}.inputSurface")

    cmds.connectAttr(
        f"{geometry}.worldMatrix[0]", f"{follicle_shape}.inputWorldMatrix"
    )
    cmds.connectAttr(
        f"{follicle_shape}.outTranslate", f"{follicle_transform}.translate"
    )
    cmds.connectAttr(
        f"{follicle_shape}.outRotate", f"{follicle_transform}.rotate"
    )
    return follicle_transform, follicle_shape


def apply(
    geometry: str,
    markers: list[str],
    parent: str = "geometryConstraint_grp",
    mode: int = ConstraintMode.PARENT,
) -> bool:
    """Creates a follicle-based matrix geometry constraint rig.

    Args:
        geometry (str): The transform node of the target geometry (mesh or
            NURBS surface).
        markers (list[str]): Transform nodes to constrain to the geometry.
        parent (str, optional): Group node name to parent created follicles
            under. Defaults to "geometryConstraint_grp".
        mode (int, optional): Constraint mode (0: Parent, 1: Point).
            Defaults to ConstraintMode.PARENT.

    Returns:
        bool: True if the rig was created successfully, False otherwise.
    """
    if not markers:
        _logger.error("No marker nodes specified.")
        return False

    if mode not in (ConstraintMode.PARENT, ConstraintMode.POINT):
        _logger.error(f"Unsupported constraint mode: {mode}")
        return False

    shape_info: tuple[str, str] | None = get_geometry_shape(geometry)
    if shape_info is None:
        return False

    dcc.plugin.load(PLUGIN_NAME)

    geo_shape: str = shape_info[0]
    shape_type: str = shape_info[1]

    if parent and not cmds.objExists(parent):
        parent = cmds.createNode("transform", name=parent)

    min_u: float = 0.0
    min_v: float = 0.0
    max_u: float = 1.0
    max_v: float = 1.0
    span_u: float = 1.0
    span_v: float = 1.0

    if shape_type == "mesh":
        closest_point: str = cmds.createNode("closestPointOnMesh")
        cmds.connectAttr(f"{geo_shape}.worldMesh[0]", f"{closest_point}.inMesh")

    else:
        closest_point = cmds.createNode("closestPointOnSurface")
        cmds.connectAttr(
            f"{geo_shape}.worldSpace[0]", f"{closest_point}.inputSurface"
        )
        min_u, max_u = cmds.getAttr(f"{geo_shape}.minMaxRangeU")[0]
        min_v, max_v = cmds.getAttr(f"{geo_shape}.minMaxRangeV")[0]
        span_u = max_u - min_u or 1.0
        span_v = max_v - min_v or 1.0

    try:
        for marker in markers:
            position: list[float] = cmds.xform(
                marker, query=True, worldSpace=True, rotatePivot=True
            )  # type: ignore
            cmds.setAttr(f"{closest_point}.inPosition", *position)
            raw_u: float = cmds.getAttr(f"{closest_point}.parameterU")
            raw_v: float = cmds.getAttr(f"{closest_point}.parameterV")

            u_param: float = (raw_u - min_u) / span_u
            v_param: float = (raw_v - min_v) / span_v

            marker_name: str = get_short_name(marker)

            follicle_transform: str
            follicle_shape: str
            follicle_transform, follicle_shape = create_follicle(
                marker_name,
                geometry,
                geo_shape,
                shape_type,
                u_param,
                v_param,
            )

            if parent:
                follicle_transform = cmds.parent(follicle_transform, parent)[0]

            dcc.attribute.add_float(
                marker,
                "paramU",
                default_val=u_param,
                keyable=True,
            )
            dcc.attribute.add_float(
                marker,
                "paramV",
                default_val=v_param,
                keyable=True,
            )
            cmds.connectAttr(f"{marker}.paramU", f"{follicle_shape}.parameterU")
            cmds.connectAttr(f"{marker}.paramV", f"{follicle_shape}.parameterV")

            connect_matrix_constraint(
                marker_name,
                follicle_transform,
                marker,
                mode=mode,
            )

    finally:
        if cmds.objExists(closest_point):
            cmds.delete(closest_point)

    dcc.node.hide_history(markers)
    return True


def main(unique_id: str = "") -> None:
    """Initializes and displays the main application window.

    Args:
        unique_id (str, optional): A unique identifier for restoring
            window states. Defaults to "".
    """
    window: MainWindow = MainWindow(unique_id=unique_id)
    window.show()
