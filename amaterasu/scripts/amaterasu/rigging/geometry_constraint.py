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
"""Constrains nodes to geometry using pin or follicle matrix rigs."""

from __future__ import annotations

from enum import IntEnum

from maya import cmds
from maya.api import OpenMaya

from amaterasu.base import dcc, framework, utils, widgets
from amaterasu.base.qt import QtCore, QtWidgets

__product__: str = "Geometry Constraint"
__version__: str = "1.30"
_logger: utils.Logger = utils.get_logger(__product__)

PLUGIN_NAME: str = "quatNodes.mll"
SUPPORTED_SHAPE_TYPES: tuple[str, ...] = ("mesh", "nurbsSurface")


class DriverType(IntEnum):
    """Driver node types supported by the geometry constraint rig."""

    UV_PIN = 0
    PROXIMITY_PIN = 1
    FOLLICLE = 2


class ConstraintMode(IntEnum):
    """Constraint types supported by the geometry constraint rig."""

    PARENT = 0
    POINT = 1


class ConstraintSpace(IntEnum):
    """Evaluation spaces supported by the geometry constraint rig."""

    WORLD = 0
    LOCAL = 1


class Settings(framework.ToolSettings):
    """Settings for the Geometry Constraint tool.

    Attributes:
        window_geo (framework.Variant[str]): The saved window geometry.
        driver (framework.Variant[int]): The driver node type
            (0: UV Pin, 1: Proximity Pin, 2: Follicle).
        mode (framework.Variant[int]): The constraint mode
            (0: Parent, 1: Point).
        space (framework.Variant[int]): The calculation space
            (0: World, 1: Local).
    """

    window_geo: framework.Variant[str] = framework.Variant("")
    driver: framework.Variant[int] = framework.Variant(0)
    mode: framework.Variant[int] = framework.Variant(0)
    space: framework.Variant[int] = framework.Variant(1)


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

        driver: QtWidgets.QComboBox = QtWidgets.QComboBox(parent)
        driver.addItem("UV Pin")
        driver.addItem("Proximity Pin")
        driver.addItem("Follicle (Legacy)")
        form_layout.addRow(widgets.FormLabel("Driver"), driver)

        mode: QtWidgets.QComboBox = QtWidgets.QComboBox(parent)
        mode.addItem("Parent")
        mode.addItem("Point")
        form_layout.addRow(widgets.FormLabel("Mode"), mode)

        space: QtWidgets.QComboBox = QtWidgets.QComboBox(parent)
        space.addItem("World")
        space.addItem("Local")
        form_layout.addRow(widgets.FormLabel("Space"), space)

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
        settings.driver.bind(
            setter=driver.setCurrentIndex,
            getter=driver.currentIndex,
        )
        settings.mode.bind(
            setter=mode.setCurrentIndex,
            getter=mode.currentIndex,
        )
        settings.space.bind(
            setter=space.setCurrentIndex,
            getter=space.currentIndex,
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
            driver=DriverType(settings.driver.value()),
            mode=ConstraintMode(settings.mode.value()),
            space=ConstraintSpace(settings.space.value()),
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


# TODO: Consider moving to amaterasu.base (e.g., dcc.node).
def find_orig_shape(geometry: str, shape_type: str) -> str | None:
    """Finds an existing intermediate original shape under a geometry.

    Prefers an intermediate shape with outgoing connections.

    Args:
        geometry (str): The transform node name of the target geometry.
        shape_type (str): Expected Maya shape node type.

    Returns:
        str | None: The intermediate shape path if found, otherwise None.
    """
    all_shapes: list[str] = (
        cmds.listRelatives(geometry, shapes=True, path=True) or []
    )
    fallback: str | None = None
    for shape in all_shapes:
        if cmds.objectType(shape) != shape_type:
            continue
        if not cmds.getAttr(f"{shape}.intermediateObject"):
            continue
        if cmds.listConnections(shape, source=False, destination=True):
            return shape
        if fallback is None:
            fallback = shape

    return fallback


# TODO: Consider moving to amaterasu.base (e.g., dcc.node).
def ensure_orig_shape(geometry: str, geo_shape: str, shape_type: str) -> str:
    """Retrieves or creates an intermediate original shape for pin nodes.

    Args:
        geometry (str): The transform node name of the target geometry.
        geo_shape (str): The deformed shape node path.
        shape_type (str): Expected Maya shape node type.

    Returns:
        str: The intermediate original shape path.
    """
    existing: str | None = find_orig_shape(geometry, shape_type)
    if existing:
        return existing

    dup_root: str = cmds.duplicate(geometry, returnRootsOnly=True)[0]
    dup_shapes: list[str] = (
        cmds.listRelatives(
            dup_root, shapes=True, path=True, noIntermediate=True
        )
        or []
    )
    orig_shape: str = cmds.parent(
        dup_shapes[0], geometry, shape=True, relative=True
    )[0]
    cmds.delete(dup_root)

    orig_name: str = f"{get_short_name(geo_shape)}Orig"
    orig_shape = cmds.rename(orig_shape, orig_name)
    cmds.setAttr(f"{orig_shape}.intermediateObject", True)
    return orig_shape


# TODO: Consider moving to amaterasu.base (e.g., dcc.rig).
def get_closest_uvs(
    geo_shape: str,
    shape_type: str,
    markers: list[str],
) -> list[tuple[float, float]]:
    """Computes closest normalized UV coordinates on a geometry for markers.

    Args:
        geo_shape (str): The target geometry shape node path.
        shape_type (str): The Maya node type ("mesh" or "nurbsSurface").
        markers (list[str]): Transform nodes to sample closest UV positions.

    Returns:
        list[tuple[float, float]]: List of (u, v) tuples corresponding to each
            marker.
    """
    selection_list: OpenMaya.MSelectionList = OpenMaya.MSelectionList()
    selection_list.add(geo_shape)
    dag_path: OpenMaya.MDagPath = selection_list.getDagPath(0)

    results: list[tuple[float, float]] = []
    if shape_type == "mesh":
        fn_mesh: OpenMaya.MFnMesh = OpenMaya.MFnMesh(dag_path)
        for marker in markers:
            position: list[float] = cmds.xform(
                marker, query=True, worldSpace=True, rotatePivot=True
            )  # type: ignore
            point: OpenMaya.MPoint = OpenMaya.MPoint(*position)
            u_param: float
            v_param: float
            u_param, v_param, _ = fn_mesh.getUVAtPoint(
                point, space=OpenMaya.MSpace.kWorld
            )
            results.append((u_param, v_param))

    else:
        fn_surface: OpenMaya.MFnNurbsSurface = OpenMaya.MFnNurbsSurface(
            dag_path
        )
        min_u: float
        max_u: float
        min_v: float
        max_v: float
        min_u, max_u = fn_surface.knotDomainInU
        min_v, max_v = fn_surface.knotDomainInV
        span_u: float = max_u - min_u or 1.0
        span_v: float = max_v - min_v or 1.0

        for marker in markers:
            position = cmds.xform(
                marker, query=True, worldSpace=True, rotatePivot=True
            )  # type: ignore
            point = OpenMaya.MPoint(*position)
            raw_u: float
            raw_v: float
            _, raw_u, raw_v = fn_surface.closestPoint(
                point, space=OpenMaya.MSpace.kWorld
            )
            u_param = (raw_u - min_u) / span_u
            v_param = (raw_v - min_v) / span_v
            results.append((u_param, v_param))

    return results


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


# TODO: Consider moving to amaterasu.base (e.g., dcc.rig).
def create_four_by_four_matrix(
    base_name: str,
    matrix: OpenMaya.MMatrix,
) -> str:
    """Creates a fourByFourMatrix node initialized with a matrix.

    Args:
        base_name (str): The naming prefix for the fourByFourMatrix node.
        matrix (OpenMaya.MMatrix): The 4x4 matrix values to set.

    Returns:
        str: The name of the created fourByFourMatrix node.
    """
    node: str = cmds.createNode("fourByFourMatrix", name=f"{base_name}_4x4Mtx")
    for row in range(4):
        for col in range(4):
            cmds.setAttr(f"{node}.in{row}{col}", matrix.getElement(row, col))
    return node


def constrain_marker(
    prefix: str,
    source_plug: str,
    target: str,
    geometry: str,
    mode: int = ConstraintMode.PARENT,
    space: int = ConstraintSpace.LOCAL,
) -> None:
    """Constrains a marker node to a driving matrix plug.

    Maintains the initial transform offset between the source plug and target.

    Args:
        prefix (str): The naming prefix for created utility nodes.
        source_plug (str): The driving matrix plug name (world space when
            space is WORLD, geometry local space when space is LOCAL).
        target (str): The constrained target transform node name.
        geometry (str): The driving geometry transform node name.
        mode (int, optional): Constraint mode (0: Parent, 1: Point).
            Defaults to ConstraintMode.PARENT.
        space (int, optional): Calculation space (0: World, 1: Local).
            Defaults to ConstraintSpace.LOCAL.
    """
    drive_plug: str = source_plug
    if mode == ConstraintMode.POINT:
        pick_mtx: str = cmds.createNode("pickMatrix", name=f"{prefix}_pickMtx")
        cmds.setAttr(f"{pick_mtx}.useRotate", False)
        cmds.setAttr(f"{pick_mtx}.useScale", False)
        cmds.setAttr(f"{pick_mtx}.useShear", False)
        cmds.connectAttr(drive_plug, f"{pick_mtx}.inputMatrix")
        drive_plug = f"{pick_mtx}.outputMatrix"

    source_mtx: OpenMaya.MMatrix = OpenMaya.MMatrix(cmds.getAttr(drive_plug))
    target_mtx: OpenMaya.MMatrix = OpenMaya.MMatrix(
        cmds.getAttr(f"{target}.worldMatrix[0]")
    )

    if space == ConstraintSpace.WORLD:
        offset_mtx: OpenMaya.MMatrix = target_mtx * source_mtx.inverse()
        parent_inv_plug: str = f"{target}.parentInverseMatrix[0]"

    else:
        geo_world_mtx: OpenMaya.MMatrix = OpenMaya.MMatrix(
            cmds.getAttr(f"{geometry}.worldMatrix[0]")
        )
        geo_world_inv: OpenMaya.MMatrix = OpenMaya.MMatrix(
            cmds.getAttr(f"{geometry}.worldInverseMatrix[0]")
        )
        target_parent_inv: OpenMaya.MMatrix = OpenMaya.MMatrix(
            cmds.getAttr(f"{target}.parentInverseMatrix[0]")
        )

        target_in_geo: OpenMaya.MMatrix = target_mtx * geo_world_inv
        offset_mtx = target_in_geo * source_mtx.inverse()
        parent_in_geo_inv: OpenMaya.MMatrix = geo_world_mtx * target_parent_inv

        parent_inv_node: str = create_four_by_four_matrix(
            f"{prefix}ParentInv", parent_in_geo_inv
        )
        parent_inv_plug = f"{parent_inv_node}.output"

    offset_node: str = create_four_by_four_matrix(f"{prefix}Offset", offset_mtx)

    decompose_mtx: str = cmds.createNode(
        "decomposeMatrix", name=f"{prefix}_decomposeMtx"
    )
    cmds.connectAttr(
        f"{target}.rotateOrder", f"{decompose_mtx}.inputRotateOrder"
    )
    connect_mult_matrix(
        prefix,
        [f"{offset_node}.output", drive_plug, parent_inv_plug],
        f"{decompose_mtx}.inputMatrix",
    )

    cmds.connectAttr(
        f"{decompose_mtx}.outputTranslate", f"{target}.translate", force=True
    )

    if mode == ConstraintMode.PARENT:
        rotate_plug: str = f"{decompose_mtx}.outputRotate"
        if cmds.objectType(target) == "joint":
            rotate_plug = cancel_joint_orient(prefix, target, decompose_mtx)

        cmds.connectAttr(rotate_plug, f"{target}.rotate", force=True)


def create_follicle(
    name: str,
    geometry: str,
    geo_shape: str,
    shape_type: str,
    u_param: float,
    v_param: float,
    space: int = ConstraintSpace.WORLD,
) -> tuple[str, str]:
    """Creates and connects a follicle node attached to a geometry.

    Args:
        name (str): The base name for the follicle nodes.
        geometry (str): The transform node of the target geometry.
        geo_shape (str): The shape node of the target geometry.
        shape_type (str): The Maya node type ("mesh" or "nurbsSurface").
        u_param (float): Normalized U parameter in the range [0.0, 1.0].
        v_param (float): Normalized V parameter in the range [0.0, 1.0].
        space (int, optional): Calculation space (0: World, 1: Local).
            Defaults to ConstraintSpace.WORLD.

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

    if space == ConstraintSpace.WORLD:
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


def build_uv_pin(
    geometry: str,
    geo_shape: str,
    shape_type: str,
    markers: list[str],
    mode: int,
    space: int = ConstraintSpace.WORLD,
) -> None:
    """Builds a uvPin-based matrix constraint rig.

    Args:
        geometry (str): The transform node of the target geometry.
        geo_shape (str): The shape node of the target geometry.
        shape_type (str): The Maya node type ("mesh" or "nurbsSurface").
        markers (list[str]): Transform nodes to constrain to the geometry.
        mode (int): Constraint mode (0: Parent, 1: Point).
        space (int, optional): Calculation space (0: World, 1: Local).
            Defaults to ConstraintSpace.WORLD.
    """
    uv_params: list[tuple[float, float]] = get_closest_uvs(
        geo_shape, shape_type, markers
    )
    geo_name: str = get_short_name(geometry)
    uv_pin: str = cmds.createNode("uvPin", name=f"{geo_name}_uvPin")
    cmds.setAttr(f"{uv_pin}.normalizedIsoParms", True)

    local_attr: str = "outMesh" if shape_type == "mesh" else "local"
    world_attr: str = (
        "worldMesh[0]" if shape_type == "mesh" else "worldSpace[0]"
    )
    deformed_attr: str = (
        world_attr if space == ConstraintSpace.WORLD else local_attr
    )
    cmds.connectAttr(
        f"{geo_shape}.{deformed_attr}", f"{uv_pin}.deformedGeometry"
    )

    orig_shape: str | None = find_orig_shape(geometry, shape_type)
    if orig_shape:
        cmds.connectAttr(
            f"{orig_shape}.{local_attr}", f"{uv_pin}.originalGeometry"
        )

    for index, (marker, (u_param, v_param)) in enumerate(
        zip(markers, uv_params)
    ):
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
        cmds.connectAttr(
            f"{marker}.paramU", f"{uv_pin}.coordinate[{index}].coordinateU"
        )
        cmds.connectAttr(
            f"{marker}.paramV", f"{uv_pin}.coordinate[{index}].coordinateV"
        )

        marker_name: str = get_short_name(marker)
        constrain_marker(
            marker_name,
            f"{uv_pin}.outputMatrix[{index}]",
            marker,
            geometry,
            mode=mode,
            space=space,
        )


def build_proximity_pin(
    geometry: str,
    geo_shape: str,
    shape_type: str,
    markers: list[str],
    mode: int,
    space: int = ConstraintSpace.WORLD,
) -> None:
    """Builds a proximityPin-based matrix constraint rig.

    Args:
        geometry (str): The transform node of the target geometry.
        geo_shape (str): The shape node of the target geometry.
        shape_type (str): The Maya node type ("mesh" or "nurbsSurface").
        markers (list[str]): Transform nodes to constrain to the geometry.
        mode (int): Constraint mode (0: Parent, 1: Point).
        space (int, optional): Calculation space (0: World, 1: Local).
            Defaults to ConstraintSpace.WORLD.
    """
    geo_name: str = get_short_name(geometry)
    proximity_pin: str = cmds.createNode(
        "proximityPin", name=f"{geo_name}_proximityPin"
    )
    cmds.setAttr(f"{proximity_pin}.offsetTranslation", 0.0)
    cmds.setAttr(f"{proximity_pin}.offsetOrientation", 0.0)

    local_attr: str = "outMesh" if shape_type == "mesh" else "local"
    world_attr: str = (
        "worldMesh[0]" if shape_type == "mesh" else "worldSpace[0]"
    )
    deformed_attr: str = (
        world_attr if space == ConstraintSpace.WORLD else local_attr
    )
    orig_shape: str = ensure_orig_shape(geometry, geo_shape, shape_type)

    cmds.connectAttr(
        f"{geo_shape}.{deformed_attr}", f"{proximity_pin}.deformedGeometry"
    )
    cmds.connectAttr(
        f"{orig_shape}.{local_attr}", f"{proximity_pin}.originalGeometry"
    )

    geo_world_inv: OpenMaya.MMatrix = OpenMaya.MMatrix(
        cmds.getAttr(f"{geometry}.worldInverseMatrix[0]")
    )

    for index, marker in enumerate(markers):
        marker_world_mtx: OpenMaya.MMatrix = OpenMaya.MMatrix(
            cmds.getAttr(f"{marker}.worldMatrix[0]")
        )
        local_mtx: OpenMaya.MMatrix = marker_world_mtx * geo_world_inv
        local_mtx_list: list[float] = list(local_mtx)  # type: ignore
        cmds.setAttr(
            f"{proximity_pin}.inputMatrix[{index}]",
            local_mtx_list,
            type="matrix",
        )

        marker_name: str = get_short_name(marker)
        constrain_marker(
            marker_name,
            f"{proximity_pin}.outputMatrix[{index}]",
            marker,
            geometry,
            mode=mode,
            space=space,
        )


def build_follicle(
    geometry: str,
    geo_shape: str,
    shape_type: str,
    markers: list[str],
    parent: str,
    mode: int,
    space: int = ConstraintSpace.WORLD,
) -> None:
    """Builds a legacy follicle-based matrix constraint rig.

    Args:
        geometry (str): The transform node of the target geometry.
        geo_shape (str): The shape node of the target geometry.
        shape_type (str): The Maya node type ("mesh" or "nurbsSurface").
        markers (list[str]): Transform nodes to constrain to the geometry.
        parent (str): Group node name to parent created follicles under.
        mode (int): Constraint mode (0: Parent, 1: Point).
        space (int, optional): Calculation space (0: World, 1: Local).
            Defaults to ConstraintSpace.WORLD.
    """
    uv_params: list[tuple[float, float]] = get_closest_uvs(
        geo_shape, shape_type, markers
    )
    if parent and not cmds.objExists(parent):
        parent = cmds.createNode("transform", name=parent)

    for marker, (u_param, v_param) in zip(markers, uv_params):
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
            space=space,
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

        source_attr: str = (
            "worldMatrix[0]" if space == ConstraintSpace.WORLD else "matrix"
        )
        constrain_marker(
            marker_name,
            f"{follicle_transform}.{source_attr}",
            marker,
            geometry,
            mode=mode,
            space=space,
        )


def apply(
    geometry: str,
    markers: list[str],
    parent: str = "geometryConstraint_grp",
    mode: int = ConstraintMode.PARENT,
    driver: int = DriverType.UV_PIN,
    space: int = ConstraintSpace.WORLD,
) -> bool:
    """Creates a matrix-based geometry constraint rig.

    Args:
        geometry (str): The transform node of the target geometry (mesh or
            NURBS surface).
        markers (list[str]): Transform nodes to constrain to the geometry.
        parent (str, optional): Group node name to parent created follicles
            under (used only in Follicle mode). Defaults to
            "geometryConstraint_grp".
        mode (int, optional): Constraint mode (0: Parent, 1: Point).
            Defaults to ConstraintMode.PARENT.
        driver (int, optional): Driver node type (0: UV Pin, 1: Proximity Pin,
            2: Follicle). Defaults to DriverType.UV_PIN.
        space (int, optional): Calculation space (0: World, 1: Local).
            Defaults to ConstraintSpace.WORLD.

    Returns:
        bool: True if the rig was created successfully, False otherwise.
    """
    if not markers:
        _logger.error("No marker nodes specified.")
        return False

    if mode not in (ConstraintMode.PARENT, ConstraintMode.POINT):
        _logger.error(f"Unsupported constraint mode: {mode}")
        return False

    if driver not in (
        DriverType.UV_PIN,
        DriverType.PROXIMITY_PIN,
        DriverType.FOLLICLE,
    ):
        _logger.error(f"Unsupported driver type: {driver}")
        return False

    if space not in (ConstraintSpace.WORLD, ConstraintSpace.LOCAL):
        _logger.error(f"Unsupported constraint space: {space}")
        return False

    shape_info: tuple[str, str] | None = get_geometry_shape(geometry)
    if shape_info is None:
        return False

    dcc.plugin.load(PLUGIN_NAME)

    geo_shape: str = shape_info[0]
    shape_type: str = shape_info[1]

    if driver == DriverType.UV_PIN:
        build_uv_pin(geometry, geo_shape, shape_type, markers, mode, space)

    elif driver == DriverType.PROXIMITY_PIN:
        build_proximity_pin(
            geometry, geo_shape, shape_type, markers, mode, space
        )

    else:
        build_follicle(
            geometry, geo_shape, shape_type, markers, parent, mode, space
        )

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
