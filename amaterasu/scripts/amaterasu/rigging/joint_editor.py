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
"""Provides tools to orient, mirror, lock, and manage Maya joints."""

from __future__ import annotations

import math
from collections.abc import Generator
from contextlib import contextmanager
from functools import partial
from itertools import pairwise, product
from typing import Any

from maya import cmds
from maya.api import OpenMaya

from amaterasu.base import dcc, framework, utils, widgets
from amaterasu.base.qt import QtCore, QtWidgets

__product__: str = "Joint Editor"
__version__: str = "1.40"
_logger: utils.Logger = utils.get_logger(__product__)

ICON_SIZE: QtCore.QSize = QtCore.QSize(24, 24)

# TODO: Move joint constants and helpers to amaterasu.base.dcc.joint.
AXIS_X: int = 0
AXIS_Y: int = 1
AXIS_Z: int = 2
AXIS_VECTORS: tuple[tuple[float, float, float], ...] = (
    (1.0, 0.0, 0.0),
    (0.0, 1.0, 0.0),
    (0.0, 0.0, 1.0),
)
MIRROR_PLANES: tuple[str, ...] = ("XY", "YZ", "XZ")
MIRROR_PLANE_FLAGS: tuple[str, ...] = ("mirrorXY", "mirrorYZ", "mirrorXZ")
MIRROR_FUNCTIONS: tuple[str, ...] = ("Behavior", "Orientation")
TRANSFORM_ATTRS: tuple[str, ...] = (
    *(
        f"{attr}{axis}"
        for attr, axis in product(("t", "r", "s"), ("", "x", "y", "z"))
    ),
    "v",
)
JOINT_ORIENT_ATTRS: tuple[str, ...] = ("jo", "jox", "joy", "joz")


class Settings(framework.ToolSettings):
    """Settings for the Joint Editor tool.

    Attributes:
        window_geo (framework.Variant[str]): The saved window geometry.
        current_tab (framework.Variant[int]): The index of the active tab.
        across (framework.Variant[int]): The mirror plane index
            (0: XY, 1: YZ, 2: XZ).
        function (framework.Variant[int]): The mirror function index
            (0: Behavior, 1: Orientation).
        search (framework.Variant[str]): The substring to search for when
            renaming mirrored joints.
        replace (framework.Variant[str]): The replacement substring when
            renaming mirrored joints.
    """

    window_geo: framework.Variant[str] = framework.Variant("")
    current_tab: framework.Variant[int] = framework.Variant(0)
    across: framework.Variant[int] = framework.Variant(1)
    function: framework.Variant[int] = framework.Variant(0)
    search: framework.Variant[str] = framework.Variant("_L_")
    replace: framework.Variant[str] = framework.Variant("_R_")


class CreateJointWidget(QtWidgets.QWidget):
    """Placeholder widget for joint creation controls pending redesign."""

    def __init__(
        self,
        parent: QtWidgets.QWidget | None = None,
        flag: QtCore.Qt.WindowType = QtCore.Qt.WindowType.Widget,
    ) -> None:
        """Initializes the create joint placeholder widget.

        Args:
            parent (QtWidgets.QWidget | None, optional): The parent widget.
                Defaults to None.
            flag (QtCore.Qt.WindowType, optional): The Qt window flags.
                Defaults to Widget.
        """
        super().__init__(parent, flag)

        layout: QtWidgets.QVBoxLayout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)


class MirrorJointWidget(QtWidgets.QWidget):
    """Widget for mirroring joint hierarchies across a plane.

    Attributes:
        apply_requested (QtCore.Signal): Emitted when the mirror button is
            clicked.
    """

    apply_requested: QtCore.Signal = QtCore.Signal()

    def __init__(
        self,
        parent: QtWidgets.QWidget | None = None,
        flag: QtCore.Qt.WindowType = QtCore.Qt.WindowType.Widget,
    ) -> None:
        """Initializes the mirror joint widget.

        Args:
            parent (QtWidgets.QWidget | None, optional): The parent widget.
                Defaults to None.
            flag (QtCore.Qt.WindowType, optional): The Qt window flags.
                Defaults to Widget.
        """
        super().__init__(parent, flag)

        main_layout: QtWidgets.QVBoxLayout = QtWidgets.QVBoxLayout(self)
        main_layout.setContentsMargins(0, 0, 0, 0)

        form_layout: widgets.FormLayout = widgets.FormLayout(self)
        form_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.addLayout(form_layout)

        self.__across: QtWidgets.QComboBox = QtWidgets.QComboBox(self)
        self.__across.addItems(MIRROR_PLANES)
        form_layout.addRow(widgets.FormLabel("Across"), self.__across)

        self.__function: QtWidgets.QComboBox = QtWidgets.QComboBox(self)
        self.__function.addItems(MIRROR_FUNCTIONS)
        form_layout.addRow(widgets.FormLabel("Function"), self.__function)

        self.__search: QtWidgets.QLineEdit = QtWidgets.QLineEdit(self)
        form_layout.addRow(widgets.FormLabel("Search"), self.__search)

        self.__replace: QtWidgets.QLineEdit = QtWidgets.QLineEdit(self)
        form_layout.addRow(widgets.FormLabel("Replace"), self.__replace)

        button: QtWidgets.QPushButton = QtWidgets.QPushButton(
            "Mirror Joint", self
        )
        button.clicked.connect(self.apply_requested.emit)
        main_layout.addWidget(button)

    def across(self) -> int:
        """Returns the selected mirror plane index.

        Returns:
            int: The mirror plane index (0: XY, 1: YZ, 2: XZ).
        """
        return self.__across.currentIndex()

    def set_across(self, value: int) -> None:
        """Sets the mirror plane index.

        Args:
            value (int): The mirror plane index to select.
        """
        self.__across.setCurrentIndex(value)

    def function(self) -> int:
        """Returns the selected mirror function index.

        Returns:
            int: The mirror function index (0: Behavior, 1: Orientation).
        """
        return self.__function.currentIndex()

    def set_function(self, value: int) -> None:
        """Sets the mirror function index.

        Args:
            value (int): The mirror function index to select.
        """
        self.__function.setCurrentIndex(value)

    def search(self) -> str:
        """Returns the search text used for renaming mirrored joints.

        Returns:
            str: The search substring.
        """
        return self.__search.text()

    def set_search(self, value: str) -> None:
        """Sets the search text used for renaming mirrored joints.

        Args:
            value (str): The search substring to set.
        """
        self.__search.setText(value)

    def replace(self) -> str:
        """Returns the replacement text used for renaming mirrored joints.

        Returns:
            str: The replacement substring.
        """
        return self.__replace.text()

    def set_replace(self, value: str) -> None:
        """Sets the replacement text used for renaming mirrored joints.

        Args:
            value (str): The replacement substring to set.
        """
        self.__replace.setText(value)


class UtilitiesWidget(QtWidgets.QWidget):
    """Widget providing quick-access joint editing utility buttons."""

    def __init__(
        self,
        parent: QtWidgets.QWidget | None = None,
        flag: QtCore.Qt.WindowType = QtCore.Qt.WindowType.Widget,
    ) -> None:
        """Initializes the utilities widget.

        Args:
            parent (QtWidgets.QWidget | None, optional): The parent widget.
                Defaults to None.
            flag (QtCore.Qt.WindowType, optional): The Qt window flags.
                Defaults to Widget.
        """
        super().__init__(parent, flag)

        layout: QtWidgets.QVBoxLayout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        # Row 1: Primary axis, secondary axis, and general joint utilities
        row_1: QtWidgets.QHBoxLayout = QtWidgets.QHBoxLayout()
        layout.addLayout(row_1)
        self._add_icon_button(
            row_1,
            "a_aim.png",
            "Aim at Child",
            self.aim_at_child,
        )
        self._add_icon_button(
            row_1,
            "a_reverse_aim.png",
            "Reverse Primary Axis",
            self.reverse_primary_axis,
        )
        self._add_icon_button(
            row_1,
            "a_aim2.png",
            "Same Orient as Parent",
            self.set_same_as_parent,
        )
        self._add_icon_button(
            row_1,
            "a_rotate_right.png",
            "Twist +90 Degrees",
            partial(self.twist_joints, 90.0),
        )
        self._add_icon_button(
            row_1,
            "a_rotate_left.png",
            "Twist -90 Degrees",
            partial(self.twist_joints, -90.0),
        )
        self._add_icon_button(
            row_1,
            "a_rotate_180.png",
            "Twist 180 Degrees",
            partial(self.twist_joints, 180.0),
        )
        self._add_icon_button(
            row_1,
            "a_align_v.png",
            "Straighten Joint Chain (Select start and end joints)",
            self.straighten_joint_chain,
        )
        self._add_icon_button(
            row_1,
            "a_scale.png",
            "Fix Segment Scale Compensate",
            self.fix_segment_scale_compensate,
        )
        self._add_icon_button(
            row_1,
            "a_one.png",
            "Reset Radius to 1 (Selected hierarchy, or all if none selected)",
            self.set_radius_to_one,
        )
        self._add_icon_button(
            row_1,
            "a_remove_color.png",
            "Remove Object Color (Selected hierarchy, or all if none selected)",
            self.remove_color,
        )
        row_1.addStretch(True)

        # Row 2: Selection and attribute lock utilities
        row_2: QtWidgets.QHBoxLayout = QtWidgets.QHBoxLayout()
        layout.addLayout(row_2)
        self._add_icon_button(
            row_2,
            "a_select.png",
            "Select End Joints (Selected hierarchy, or all if none selected)",
            self.select_end_joints,
        )
        self._add_icon_button(
            row_2,
            "a_lock_joint.png",
            "Lock Transform",
            self.lock_transform,
        )
        self._add_icon_button(
            row_2,
            "a_unlock_joint.png",
            "Unlock Transform",
            self.unlock_transform,
        )
        self._add_icon_button(
            row_2,
            "a_lock_joint_orient.png",
            "Lock Joint Orient",
            self.lock_joint_orient,
        )
        self._add_icon_button(
            row_2,
            "a_unlock_joint_orient.png",
            "Unlock Joint Orient",
            self.unlock_joint_orient,
        )
        self._add_icon_button(
            row_2,
            "a_lock.png",
            "Lock and Hide Joints",
            self.lock_and_hide,
        )
        self._add_icon_button(
            row_2,
            "a_unlock.png",
            "Unlock and Show Joints",
            self.unlock_and_show,
        )
        row_2.addStretch(True)

    def _add_icon_button(
        self,
        layout: QtWidgets.QHBoxLayout,
        icon_name: str,
        tooltip: str,
        clicked_slot: Any,
        right_clicked_slot: Any | None = None,
    ) -> widgets.IconButton:
        """Creates and appends an icon button to the specified layout.

        Args:
            layout (QtWidgets.QHBoxLayout): The target layout.
            icon_name (str): The icon filename to apply.
            tooltip (str): The tooltip text for the button.
            clicked_slot (Any): The slot connected to left-click.
            right_clicked_slot (Any | None, optional): The slot connected to
                right-click. Defaults to None.

        Returns:
            widgets.IconButton: The created icon button widget.
        """
        button: widgets.IconButton = widgets.IconButton(self)
        button.set_icon(icon_name)
        button.setIconSize(ICON_SIZE)
        button.setToolTip(tooltip)
        button.clicked.connect(clicked_slot)
        if right_clicked_slot is not None:
            button.right_clicked.connect(right_clicked_slot)

        layout.addWidget(button)
        return button

    @dcc.undo
    def aim_at_child(self) -> None:
        """Aims selected joints toward their first child transform."""
        joints: list[str] = cmds.ls(selection=True, type="joint", long=True)
        if not joints:
            _logger.error("Select at least one joint to aim.")
            return

        aim_at_child(joints)
        cmds.select(*joints, replace=True)

    @dcc.undo
    def reverse_primary_axis(self) -> None:
        """Reverses the primary axis orientation of selected joints."""
        joints: list[str] = cmds.ls(selection=True, type="joint", long=True)
        if not joints:
            _logger.error("Select at least one joint to reverse.")
            return

        reverse_primary_axis(joints)
        cmds.select(*joints, replace=True)

    @dcc.undo
    def set_same_as_parent(self) -> None:
        """Aligns selected joints to match their parent's orientation."""
        joints: list[str] = cmds.ls(selection=True, type="joint", long=True)
        if not joints:
            _logger.error("Select at least one joint.")
            return

        set_same_as_parent(joints)
        cmds.select(*joints, replace=True)

    @dcc.undo
    def twist_joints(self, degree: float) -> None:
        """Rotates selected joints around their primary axis.

        Args:
            degree (float): The twist angle in degrees.
        """
        joints: list[str] = cmds.ls(selection=True, type="joint", long=True)
        if not joints:
            _logger.error("Select at least one joint to twist.")
            return

        twist_joints(joints, degree)
        cmds.select(*joints, replace=True)

    @dcc.undo
    def lock_transform(self) -> None:
        """Locks transform and visibility attributes on selected joints."""
        joints: list[str] = cmds.ls(selection=True, type="joint", long=True)
        if not joints:
            _logger.error("Select at least one joint to lock.")
            return

        set_attributes_locked(joints, TRANSFORM_ATTRS, True, keyable=False)

    @dcc.undo
    def unlock_transform(self) -> None:
        """Unlocks transform and visibility attributes on selected joints."""
        joints: list[str] = cmds.ls(selection=True, type="joint", long=True)
        if not joints:
            _logger.error("Select at least one joint to unlock.")
            return

        set_attributes_locked(joints, TRANSFORM_ATTRS, False, keyable=True)

    @dcc.undo
    def lock_joint_orient(self) -> None:
        """Locks jointOrient attributes on selected joints."""
        joints: list[str] = cmds.ls(selection=True, type="joint", long=True)
        if not joints:
            _logger.error("Select at least one joint to lock.")
            return

        set_attributes_locked(joints, JOINT_ORIENT_ATTRS, True, keyable=False)

    @dcc.undo
    def unlock_joint_orient(self) -> None:
        """Unlocks jointOrient attributes on selected joints."""
        joints: list[str] = cmds.ls(selection=True, type="joint", long=True)
        if not joints:
            _logger.error("Select at least one joint to unlock.")
            return

        set_attributes_locked(joints, JOINT_ORIENT_ATTRS, False, keyable=False)

    @dcc.undo
    def lock_and_hide(self) -> None:
        """Locks transforms and joint orient, and hides selected joints."""
        joints: list[str] = cmds.ls(selection=True, type="joint", long=True)
        if not joints:
            _logger.error("Select at least one joint to lock and hide.")
            return

        set_attributes_locked(joints, TRANSFORM_ATTRS, True, keyable=False)
        set_attributes_locked(joints, JOINT_ORIENT_ATTRS, True, keyable=False)
        for joint in joints:
            safe_set_attr(f"{joint}.v", False)

    @dcc.undo
    def unlock_and_show(self) -> None:
        """Unlocks transforms and joint orient, and shows selected joints."""
        joints: list[str] = cmds.ls(selection=True, type="joint", long=True)
        if not joints:
            _logger.error("Select at least one joint to unlock and show.")
            return

        set_attributes_locked(joints, TRANSFORM_ATTRS, False, keyable=True)
        set_attributes_locked(joints, JOINT_ORIENT_ATTRS, False, keyable=False)
        for joint in joints:
            safe_set_attr(f"{joint}.v", True)

    @dcc.undo
    def straighten_joint_chain(self) -> None:
        """Aligns intermediate joints in a straight line between two joints."""
        selection: list[str] = cmds.ls(selection=True, type="joint", long=True)
        if len(selection) != 2:
            _logger.error(
                "Select exactly two joints: the start joint and the end joint."
            )
            return

        if not straighten_joint_chain(selection[0], selection[1]):
            _logger.error(
                "Could not find a valid hierarchy between the selected joints."
            )
            return

        cmds.select(*selection, replace=True)

    @dcc.undo
    def fix_segment_scale_compensate(self) -> None:
        """Disables segmentScaleCompensate and links parent scale plugs."""
        joints: list[str] = cmds.ls(selection=True, type="joint", long=True)
        if not joints:
            _logger.error("Select at least one joint.")
            return

        fix_segment_scale_compensate(joints)

    @dcc.undo
    def set_radius_to_one(self) -> None:
        """Sets display radius to 1.0 for target joints or all scene joints."""
        selection: list[str] = cmds.ls(selection=True, long=True)
        joints: list[str] = resolve_target_joints(selection or None)
        if not joints:
            _logger.warning("No joints found.")
            return

        for joint in joints:
            safe_set_attr(f"{joint}.radius", 1.0)

    @dcc.undo
    def remove_color(self) -> None:
        """Disables object wireframe color for target or all scene joints."""
        selection: list[str] = cmds.ls(selection=True, long=True)
        joints: list[str] = resolve_target_joints(selection or None)
        if not joints:
            _logger.warning("No joints found.")
            return

        for joint in joints:
            safe_set_attr(f"{joint}.useObjectColor", 0)

    @dcc.undo
    def select_end_joints(self) -> None:
        """Selects leaf joints under selection or across the entire scene."""
        selection: list[str] = cmds.ls(selection=True, long=True)
        end_joints: list[str] = find_end_joints(selection or None)
        if not end_joints:
            _logger.warning("No end joints found.")
            cmds.select(clear=True)
            return

        cmds.select(*end_joints, replace=True)


class MainWindow(framework.ToolWindow[Settings]):
    """Main window for the Joint Editor tool."""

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

        self.__utilities: UtilitiesWidget
        self.__tab_widget: QtWidgets.QTabWidget
        self.__create_joint: CreateJointWidget
        self.__mirror_joint: MirrorJointWidget

    def _create_tab_page(
        self, *tab_widgets: QtWidgets.QWidget
    ) -> QtWidgets.QWidget:
        """Creates a tab page containing widgets separated by horizontal lines.

        Args:
            *tab_widgets (QtWidgets.QWidget): Child widgets to stack
                vertically.

        Returns:
            QtWidgets.QWidget: The constructed tab page widget.
        """
        page: QtWidgets.QWidget = QtWidgets.QWidget(self.__tab_widget)
        page_layout: QtWidgets.QVBoxLayout = QtWidgets.QVBoxLayout(page)
        page_layout.setContentsMargins(6, 6, 6, 6)

        for idx, widget in enumerate(tab_widgets):
            if idx > 0:
                page_layout.addWidget(widgets.HorizontalLine(page))
            page_layout.addWidget(widget)

        page_layout.addStretch(True)
        return page

    def create_ui(self, parent: QtWidgets.QWidget) -> None:
        """Creates the tool-specific user interface elements.

        Args:
            parent (QtWidgets.QWidget): The parent widget for UI containment.
        """
        layout: QtWidgets.QVBoxLayout = QtWidgets.QVBoxLayout(parent)
        layout.setContentsMargins(0, 0, 0, 0)

        self.__utilities = UtilitiesWidget(parent)
        layout.addWidget(self.__utilities)

        self.__tab_widget = QtWidgets.QTabWidget(parent)
        layout.addWidget(self.__tab_widget)

        self.__create_joint = CreateJointWidget(parent)

        self.__mirror_joint = MirrorJointWidget(parent)
        self.__mirror_joint.apply_requested.connect(self.apply_mirror)

        self.__tab_widget.addTab(
            self._create_tab_page(self.__create_joint),
            "Create",
        )
        self.__tab_widget.addTab(
            self._create_tab_page(self.__mirror_joint),
            "Mirror",
        )

        settings: Settings = self.tool_settings()
        settings.window_geo.bind(
            setter=self.restoreGeometry,
            getter=self.saveGeometry,
            encoder=utils.qt_to_ascii,
            decoder=utils.ascii_to_qt,
        )
        settings.current_tab.bind(
            setter=self.__tab_widget.setCurrentIndex,
            getter=self.__tab_widget.currentIndex,
        )
        settings.across.bind(
            setter=self.__mirror_joint.set_across,
            getter=self.__mirror_joint.across,
        )
        settings.function.bind(
            setter=self.__mirror_joint.set_function,
            getter=self.__mirror_joint.function,
        )
        settings.search.bind(
            setter=self.__mirror_joint.set_search,
            getter=self.__mirror_joint.search,
        )
        settings.replace.bind(
            setter=self.__mirror_joint.set_replace,
            getter=self.__mirror_joint.replace,
        )

    @dcc.undo
    def apply_mirror(self) -> None:
        """Validates selection and executes joint mirroring."""
        self.save_settings()

        joints: list[str] = cmds.ls(selection=True, type="joint", long=True)
        if not joints:
            _logger.error("Select at least one joint to mirror.")
            return

        settings: Settings = self.tool_settings()
        for joint in joints:
            mirror_joint(
                joint,
                across=settings.across.value(),
                function=settings.function.value(),
                search=settings.search.value(),
                replace=settings.replace.value(),
            )


# ==============================================================================
#
# Functions (TODO: Move reusable helpers to amaterasu.base.dcc)
#
# ==============================================================================
def _iter_by_uuid(nodes: list[str]) -> Generator[str, None, None]:
    """Yields current full DAG paths for nodes tracked by UUID.

    Args:
        nodes (list[str]): Node names or DAG paths to iterate over.

    Yields:
        Generator[str, None, None]: Resolved full DAG path for each existing
            node.
    """
    uuids: list[str] = [
        cmds.ls(node, uuid=True)[0] for node in nodes if cmds.objExists(node)
    ]
    for uuid in uuids:
        resolved: list[str] = cmds.ls(uuid, long=True) or []
        if resolved:
            yield resolved[0]


def _rotation_matrix(matrix: OpenMaya.MMatrix) -> OpenMaya.MMatrix:
    """Extracts a pure rotation matrix without translation, scale, or shear.

    Args:
        matrix (OpenMaya.MMatrix): Source transformation matrix.

    Returns:
        OpenMaya.MMatrix: Orthonormal rotation matrix.
    """
    quat: OpenMaya.MQuaternion = OpenMaya.MTransformationMatrix(
        matrix
    ).rotation(asQuaternion=True)
    return quat.asMatrix()  # type: ignore


def _matrix_axis(matrix: OpenMaya.MMatrix, axis: int) -> OpenMaya.MVector:
    """Returns the unit basis vector for the specified row of a matrix.

    Args:
        matrix (OpenMaya.MMatrix): Source matrix in Maya row-vector layout.
        axis (int): Axis index (0: X, 1: Y, 2: Z).

    Returns:
        OpenMaya.MVector: Normalized basis vector for the given axis.
    """
    offset: int = axis * 4
    return OpenMaya.MVector(
        matrix[offset], matrix[offset + 1], matrix[offset + 2]
    ).normal()  # type: ignore


def _build_aim_matrix(
    aim_vec: OpenMaya.MVector,
    up_vec: OpenMaya.MVector,
    primary_axis: int = AXIS_X,
    secondary_axis: int = AXIS_Y,
) -> OpenMaya.MMatrix:
    """Builds a right-handed rotation matrix aligned to aim and up vectors.

    Args:
        aim_vec (OpenMaya.MVector): Target direction for the primary axis.
        up_vec (OpenMaya.MVector): Reference direction for the secondary axis.
        primary_axis (int, optional): Primary aim axis index.
            Defaults to AXIS_X.
        secondary_axis (int, optional): Secondary up axis index.
            Defaults to AXIS_Y.

    Returns:
        OpenMaya.MMatrix: Right-handed orthonormal rotation matrix.

    Raises:
        ValueError: If primary_axis and secondary_axis are identical.
    """
    if primary_axis == secondary_axis:
        raise ValueError("primary_axis and secondary_axis must be different.")

    primary: OpenMaya.MVector = aim_vec.normal()
    tertiary_axis: int = 3 - primary_axis - secondary_axis
    is_cyclic: bool = (primary_axis + 1) % 3 == secondary_axis

    ref_up: OpenMaya.MVector = up_vec
    cross: OpenMaya.MVector = (
        (primary ^ ref_up) if is_cyclic else (ref_up ^ primary)
    )
    if cross.length() < 1e-6:
        # Fallback when aim_vec and up_vec are nearly collinear
        fallback: OpenMaya.MVector = (
            OpenMaya.MVector(0.0, 1.0, 0.0)
            if abs(primary.y) < 0.9
            else OpenMaya.MVector(1.0, 0.0, 0.0)
        )
        cross = (primary ^ fallback) if is_cyclic else (fallback ^ primary)

    tertiary: OpenMaya.MVector = cross.normal()
    secondary: OpenMaya.MVector = (
        (tertiary ^ primary) if is_cyclic else (primary ^ tertiary)
    ).normal()

    rows: list[OpenMaya.MVector] = [OpenMaya.MVector()] * 3
    rows[primary_axis] = primary
    rows[secondary_axis] = secondary
    rows[tertiary_axis] = tertiary

    return OpenMaya.MMatrix(
        (
            rows[0].x,
            rows[0].y,
            rows[0].z,
            0.0,
            rows[1].x,
            rows[1].y,
            rows[1].z,
            0.0,
            rows[2].x,
            rows[2].y,
            rows[2].z,
            0.0,
            0.0,
            0.0,
            0.0,
            1.0,
        )
    )


def _apply_world_rotation_to_orient(
    joint: str,
    world_rot_matrix: OpenMaya.MMatrix,
) -> None:
    """Applies a world-space rotation matrix directly to a joint's jointOrient.

    Resets rotate and rotateAxis to zero so the orientation lives solely in
    jointOrient.

    Args:
        joint (str): Target joint name or DAG path.
        world_rot_matrix (OpenMaya.MMatrix): Desired world-space rotation
            matrix.
    """
    parent_rot: OpenMaya.MMatrix = _rotation_matrix(
        dcc.node.to_dag_path(joint).exclusiveMatrix()
    )
    local_rot: OpenMaya.MMatrix = world_rot_matrix * parent_rot.inverse()
    euler: OpenMaya.MEulerRotation = OpenMaya.MEulerRotation.decompose(
        local_rot, OpenMaya.MEulerRotation.kXYZ
    )

    cmds.setAttr(f"{joint}.r", 0.0, 0.0, 0.0)
    cmds.setAttr(f"{joint}.ra", 0.0, 0.0, 0.0)
    cmds.setAttr(
        f"{joint}.jo",
        math.degrees(euler.x),
        math.degrees(euler.y),
        math.degrees(euler.z),
    )


def _rotate_joints_around_local_axis(
    joints: list[str],
    axis: int,
    degree: float,
) -> None:
    """Rotates joints around a local axis and bakes the result to jointOrient.

    Args:
        joints (list[str]): Target joint names or DAG paths.
        axis (int): Local axis index to rotate around (0: X, 1: Y, 2: Z).
        degree (float): Rotation angle in degrees.
    """
    axis_vec: OpenMaya.MVector = OpenMaya.MVector(*AXIS_VECTORS[axis])
    delta_mat: OpenMaya.MMatrix = OpenMaya.MQuaternion(
        math.radians(degree), axis_vec
    ).asMatrix()

    for joint in _iter_by_uuid(joints):
        curr_world_rot: OpenMaya.MMatrix = _rotation_matrix(
            dcc.node.to_dag_path(joint).inclusiveMatrix()
        )
        target_world_rot: OpenMaya.MMatrix = delta_mat * curr_world_rot
        with _unparented_children(joint), _unlocked_attributes([joint]):
            _apply_world_rotation_to_orient(joint, target_world_rot)


def _world_position(node: str) -> OpenMaya.MVector:
    """Returns the world-space translation of a DAG node.

    Args:
        node (str): Node name or DAG path.

    Returns:
        OpenMaya.MVector: World-space position vector.
    """
    matrix: OpenMaya.MMatrix = dcc.node.to_dag_path(node).inclusiveMatrix()
    return OpenMaya.MVector(matrix[12], matrix[13], matrix[14])


def _apply_world_position(node: str, world_pos: OpenMaya.MVector) -> None:
    """Moves a DAG node to the specified world-space position.

    Args:
        node (str): Target node name or DAG path.
        world_pos (OpenMaya.MVector): Desired world-space position.
    """
    parent_inv: OpenMaya.MMatrix = (
        dcc.node.to_dag_path(node).exclusiveMatrix().inverse()
    )
    local_pos: OpenMaya.MPoint = (
        OpenMaya.MPoint(world_pos.x, world_pos.y, world_pos.z) * parent_inv
    )
    cmds.setAttr(f"{node}.t", local_pos.x, local_pos.y, local_pos.z)


def _find_joint_chain(start_joint: str, end_joint: str) -> list[str]:
    """Finds the ordered joint hierarchy between two joints.

    Args:
        start_joint (str): Start joint DAG path.
        end_joint (str): End joint DAG path.

    Returns:
        list[str]: Ordered full DAG paths from start_joint to end_joint,
            or an empty list if end_joint is not a descendant of start_joint.
    """
    chain: list[str] = [end_joint]
    curr: str = end_joint
    while curr != start_joint:
        parents: list[str] = (
            cmds.listRelatives(curr, parent=True, fullPath=True, type="joint")
            or []
        )
        if not parents:
            return []
        curr = parents[0]
        chain.append(curr)

    chain.reverse()
    return chain


@contextmanager
def _unlocked_attributes(nodes: list[str]) -> Generator[None, None, None]:
    """Temporarily unlocks all locked attributes on the given nodes.

    Nodes are tracked by UUID so attributes are safely restored even if DAG
    paths change within the context.

    Args:
        nodes (list[str]): Node names or DAG paths to unlock.

    Yields:
        Generator[None, None, None]: Control back to the wrapped block.
    """
    locked_map: list[tuple[str, list[str]]] = []
    for node in nodes:
        if not cmds.objExists(node):
            continue
        locked: list[str] = cmds.listAttr(node, locked=True) or []
        if not locked:
            continue
        uuid: str = cmds.ls(node, uuid=True)[0]
        locked_map.append((uuid, locked))
        for attr in locked:
            cmds.setAttr(f"{node}.{attr}", lock=False)

    try:
        yield
    finally:
        for uuid, attrs in locked_map:
            resolved: list[str] = cmds.ls(uuid, long=True) or []
            if not resolved:
                continue
            node_path: str = resolved[0]
            for attr in attrs:
                plug: str = f"{node_path}.{attr}"
                if cmds.objExists(plug):
                    cmds.setAttr(plug, lock=True)


@contextmanager
def _unparented_children(node: str) -> Generator[list[str], None, None]:
    """Temporarily moves direct child transforms into a temporary world group.

    Using an empty temporary transform at the world origin prevents Maya from
    auto-renaming children when identically named nodes exist under the world.
    Children are tracked by UUID and re-parented after the context exits,
    preserving their original attribute lock states.

    Args:
        node (str): The parent DAG node path.

    Yields:
        Generator[list[str], None, None]: Current full paths of the detached
            children.
    """
    children: list[str] = (
        cmds.listRelatives(node, children=True, fullPath=True, type="transform")
        or []
    )
    if not children:
        yield []
        return

    node_uuid: str = cmds.ls(node, uuid=True)[0]
    child_uuids: list[str] = [
        cmds.ls(child, uuid=True)[0] for child in children
    ]
    temp_grp: str = cmds.createNode(
        "transform",
        name="__amaterasu_unparent_temp__#",
        skipSelect=True,
    )
    temp_grp_uuid: str = cmds.ls(temp_grp, uuid=True)[0]

    try:
        with _unlocked_attributes(children):
            detached: list[str] = []
            for child_uuid in child_uuids:
                curr: str = cmds.ls(child_uuid, long=True)[0]
                cmds.parent(curr, temp_grp)
                detached.append(cmds.ls(child_uuid, long=True)[0])

            try:
                yield detached
            finally:
                parent_paths: list[str] = cmds.ls(node_uuid, long=True) or []
                if parent_paths:
                    parent_path: str = parent_paths[0]
                    for child_uuid in child_uuids:
                        child_paths: list[str] = (
                            cmds.ls(child_uuid, long=True) or []
                        )
                        if child_paths:
                            cmds.parent(child_paths[0], parent_path)
    finally:
        temp_paths: list[str] = cmds.ls(temp_grp_uuid, long=True) or []
        if temp_paths and not cmds.listRelatives(temp_paths[0], children=True):
            cmds.delete(temp_paths[0])


def resolve_target_joints(
    nodes: list[str] | None = None,
    include_hierarchy: bool = True,
) -> list[str]:
    """Resolves target joints from given nodes or the entire scene.

    If no nodes are provided, returns all joints in the scene. Otherwise,
    collects joints from the given nodes and optionally their descendants.

    Args:
        nodes (list[str] | None, optional): Source node names or DAG paths.
            Defaults to None.
        include_hierarchy (bool, optional): Whether to include descendant
            joints under the given nodes. Defaults to True.

    Returns:
        list[str]: Unique full DAG paths of resolved target joints.
    """
    if not nodes:
        return cmds.ls(type="joint", long=True) or []

    resolved: list[str] = []
    seen: set[str] = set()

    for node in cmds.ls(*nodes, long=True) or []:
        if cmds.nodeType(node) == "joint" and node not in seen:
            seen.add(node)
            resolved.append(node)

        if include_hierarchy:
            descendants: list[str] = (
                cmds.listRelatives(
                    node, allDescendents=True, fullPath=True, type="joint"
                )
                or []
            )
            for child in descendants:
                if child not in seen:
                    seen.add(child)
                    resolved.append(child)

    return resolved


def aim_at_child(
    joints: list[str],
    primary_axis: int = AXIS_X,
    secondary_axis: int = AXIS_Y,
) -> None:
    """Aims each joint's primary axis toward its first child transform.

    Args:
        joints (list[str]): Target joint names or DAG paths.
        primary_axis (int, optional): Primary aim axis index.
            Defaults to AXIS_X.
        secondary_axis (int, optional): Secondary up axis index.
            Defaults to AXIS_Y.
    """
    for joint in _iter_by_uuid(joints):
        with _unparented_children(joint) as children:
            if not children:
                continue

            aim_vec: OpenMaya.MVector = _world_position(
                children[0]
            ) - _world_position(joint)
            if aim_vec.length() < 1e-6:
                continue

            curr_world_rot: OpenMaya.MMatrix = _rotation_matrix(
                dcc.node.to_dag_path(joint).inclusiveMatrix()
            )
            up_vec: OpenMaya.MVector = _matrix_axis(
                curr_world_rot, secondary_axis
            )
            target_world_rot: OpenMaya.MMatrix = _build_aim_matrix(
                aim_vec, up_vec, primary_axis, secondary_axis
            )

            with _unlocked_attributes([joint]):
                _apply_world_rotation_to_orient(joint, target_world_rot)


def reverse_primary_axis(
    joints: list[str],
    primary_axis: int = AXIS_X,
    secondary_axis: int = AXIS_Y,
) -> None:
    """Reverses the primary axis orientation while preserving the up axis.

    Args:
        joints (list[str]): Target joint names or DAG paths.
        primary_axis (int, optional): Primary axis index to reverse.
            Defaults to AXIS_X.
        secondary_axis (int, optional): Secondary up axis index to preserve.
            Defaults to AXIS_Y.

    Raises:
        ValueError: If primary_axis and secondary_axis are identical.
    """
    if primary_axis == secondary_axis:
        raise ValueError("primary_axis and secondary_axis must be different.")

    _rotate_joints_around_local_axis(joints, secondary_axis, 180.0)


def set_same_as_parent(joints: list[str]) -> None:
    """Resets joint orientation to match its parent node.

    Args:
        joints (list[str]): Target joint names or DAG paths.
    """
    for joint in _iter_by_uuid(joints):
        parent: list[str] = (
            cmds.listRelatives(joint, parent=True, fullPath=True) or []
        )
        if not parent:
            continue

        with _unparented_children(joint), _unlocked_attributes([joint]):
            cmds.setAttr(f"{joint}.r", 0.0, 0.0, 0.0)
            cmds.setAttr(f"{joint}.ra", 0.0, 0.0, 0.0)
            cmds.setAttr(f"{joint}.jo", 0.0, 0.0, 0.0)


def twist_joints(
    joints: list[str],
    degree: float,
    primary_axis: int = AXIS_X,
) -> None:
    """Twists joints around their local primary axis and bakes to jointOrient.

    Args:
        joints (list[str]): Target joint names or DAG paths.
        degree (float): The twist angle in degrees.
        primary_axis (int, optional): Primary axis index to rotate around.
            Defaults to AXIS_X.
    """
    _rotate_joints_around_local_axis(joints, primary_axis, degree)


def mirror_joint(
    joint: str,
    across: int = 1,
    function: int = 0,
    search: str = "",
    replace: str = "",
) -> list[str]:
    """Mirrors a joint hierarchy across the specified plane.

    Args:
        joint (str): Root joint name or DAG path to mirror.
        across (int, optional): Mirror plane index (0: XY, 1: YZ, 2: XZ).
            Defaults to 1.
        function (int, optional): Mirror function index
            (0: Behavior, 1: Orientation). Defaults to 0.
        search (str, optional): Substring to search in joint names.
            Defaults to "".
        replace (str, optional): Replacement substring for mirrored names.
            Defaults to "".

    Returns:
        list[str]: Names of the newly created mirrored joints.
    """
    descendants: list[str] = (
        cmds.listRelatives(
            joint, allDescendents=True, fullPath=True, type="transform"
        )
        or []
    )
    kwargs: dict[str, Any] = {
        MIRROR_PLANE_FLAGS[across]: True,
        "mirrorBehavior": function == 0,
        "searchReplace": (search, replace),
    }

    with _unlocked_attributes([joint, *descendants]):
        return cmds.mirrorJoint(joint, **kwargs) or []


def straighten_joint_chain(
    start_joint: str,
    end_joint: str,
    primary_axis: int = AXIS_X,
    secondary_axis: int = AXIS_Y,
    orient: bool = True,
) -> bool:
    """Aligns intermediate joints in a straight line while preserving lengths.

    Optionally aligns the primary axis of each joint in the chain along the
    straightened line using the start joint's secondary axis as the up vector.
    If the end joint has no child joints, its orientation is matched to its
    parent.

    Args:
        start_joint (str): Start joint name or DAG path.
        end_joint (str): End joint name or DAG path.
        primary_axis (int, optional): Primary aim axis index.
            Defaults to AXIS_X.
        secondary_axis (int, optional): Secondary up axis index.
            Defaults to AXIS_Y.
        orient (bool, optional): Whether to orient joints along the line.
            Defaults to True.

    Returns:
        bool: True if the chain was aligned, False if no valid chain was found.
    """
    start_path: str = cmds.ls(start_joint, long=True)[0]
    end_path: str = cmds.ls(end_joint, long=True)[0]

    chain: list[str] = _find_joint_chain(start_path, end_path)
    if not chain:
        chain = _find_joint_chain(end_path, start_path)
    if not chain:
        return False

    positions: list[OpenMaya.MVector] = [_world_position(jnt) for jnt in chain]
    start_pos: OpenMaya.MVector = positions[0]
    span_vec: OpenMaya.MVector = positions[-1] - start_pos
    if span_vec.length() < 1e-6:
        return True

    if len(chain) > 2:
        cumulative_lengths: list[float] = [0.0]
        for prev_pos, next_pos in pairwise(positions):
            seg_len: float = (next_pos - prev_pos).length()
            cumulative_lengths.append(cumulative_lengths[-1] + seg_len)

        total_length: float = cumulative_lengths[-1]
        if total_length > 1e-6:
            target_positions: list[OpenMaya.MVector] = [
                start_pos + (span_vec * (length / total_length))
                for length in cumulative_lengths[1:-1]
            ]
            for joint, target_pos in zip(
                chain[1:-1], target_positions, strict=True
            ):
                with (
                    _unparented_children(joint),
                    _unlocked_attributes([joint]),
                ):
                    _apply_world_position(joint, target_pos)

    if orient:
        start_world_rot: OpenMaya.MMatrix = _rotation_matrix(
            dcc.node.to_dag_path(chain[0]).inclusiveMatrix()
        )
        up_vec: OpenMaya.MVector = _matrix_axis(start_world_rot, secondary_axis)
        target_world_rot: OpenMaya.MMatrix = _build_aim_matrix(
            span_vec, up_vec, primary_axis, secondary_axis
        )
        for joint in chain[:-1]:
            with _unparented_children(joint), _unlocked_attributes([joint]):
                _apply_world_rotation_to_orient(joint, target_world_rot)

        end_jnt: str = chain[-1]
        child_joints: list[str] = (
            cmds.listRelatives(
                end_jnt, children=True, fullPath=True, type="joint"
            )
            or []
        )
        if not child_joints:
            set_same_as_parent([end_jnt])

    return True


def fix_segment_scale_compensate(joints: list[str]) -> None:
    """Disables segmentScaleCompensate and ensures parent scale connections.

    Args:
        joints (list[str]): Target joint names or DAG paths.
    """
    for joint in joints:
        safe_set_attr(f"{joint}.ssc", False)

        parents: list[str] = (
            cmds.listRelatives(joint, parent=True, fullPath=True) or []
        )
        if not parents:
            continue

        src_plug: str = f"{parents[0]}.s"
        dst_plug: str = f"{joint}.is"
        if not cmds.isConnected(src_plug, dst_plug):
            cmds.connectAttr(src_plug, dst_plug, force=True)


def find_end_joints(nodes: list[str] | None = None) -> list[str]:
    """Returns leaf joints under the given nodes or across the entire scene.

    Args:
        nodes (list[str] | None, optional): Target nodes or DAG paths to
            search. If None or empty, searches all joints in the scene.
            Defaults to None.

    Returns:
        list[str]: Full DAG paths of leaf joints.
    """
    target_joints: list[str] = resolve_target_joints(
        nodes, include_hierarchy=True
    )
    end_joints: list[str] = []
    for joint in target_joints:
        children: list[str] = (
            cmds.listRelatives(
                joint, children=True, fullPath=True, type="joint"
            )
            or []
        )
        if not children:
            end_joints.append(joint)

    return end_joints


def set_attributes_locked(
    nodes: list[str],
    attrs: tuple[str, ...],
    locked: bool,
    keyable: bool | None = None,
) -> None:
    """Sets lock and optional keyable states for attributes on given nodes.

    Args:
        nodes (list[str]): Target node names or DAG paths.
        attrs (tuple[str, ...]): Attribute names to modify.
        locked (bool): True to lock attributes, False to unlock.
        keyable (bool | None, optional): Keyable state to apply, or None to
            leave unchanged. Defaults to None.
    """
    kwargs: dict[str, Any] = {"lock": locked}
    if keyable is not None:
        kwargs["keyable"] = keyable

    for node in nodes:
        for attr in attrs:
            plug: str = f"{node}.{attr}"
            if cmds.objExists(plug):
                cmds.setAttr(plug, **kwargs)


def safe_set_attr(plug: str, value: Any) -> None:
    """Safely sets a plug value even if the plug is currently locked.

    Args:
        plug (str): Full attribute plug path (e.g., "joint1.v").
        value (Any): Value to assign to the plug.
    """
    is_locked: bool = bool(cmds.getAttr(plug, lock=True))
    if is_locked:
        cmds.setAttr(plug, lock=False)

    try:
        cmds.setAttr(plug, value)
    finally:
        if is_locked:
            cmds.setAttr(plug, lock=True)


def main(unique_id: str = "") -> None:
    """Initializes and displays the main application window.

    Args:
        unique_id (str, optional): A unique identifier for restoring
            window states. Defaults to "".
    """
    window: MainWindow = MainWindow(unique_id=unique_id)
    window.show()
