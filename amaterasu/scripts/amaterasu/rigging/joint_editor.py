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
"""Provides tools to create, orient, mirror, lock, and manage Maya joints."""

from __future__ import annotations

from functools import partial
from typing import Any

from maya import cmds
from maya.api import OpenMaya

from amaterasu.base import dcc, framework, utils, widgets
from amaterasu.base.qt import QtCore, QtWidgets

__product__: str = "Joint Editor"
__version__: str = "1.40"
_logger: utils.Logger = utils.get_logger(__product__)

ICON_SIZE: QtCore.QSize = QtCore.QSize(24, 24)

PLACEMENT_CENTER: int = 0
PLACEMENT_EACH: int = 1
PLACEMENT_MODES: tuple[str, ...] = ("Center", "Each")

ORIENTATION_WORLD: int = 0
ORIENTATION_COMPONENT: int = 1
ORIENTATION_MODES: tuple[str, ...] = ("World", "Component")

HIERARCHY_CHAIN: int = 0
HIERARCHY_PARALLEL: int = 1
HIERARCHY_MODES: tuple[str, ...] = ("Chain", "Parallel")

SPACE_WORLD: int = 0
SPACE_LOCAL: int = 1
ORIENT_SPACES: tuple[str, ...] = ("World", "Local")


class Settings(framework.ToolSettings):
    """Settings for the Joint Editor tool.

    Attributes:
        window_geo (framework.Variant[str]): The saved window geometry.
        current_tab (framework.Variant[int]): The index of the active tab.
        create_placement (framework.Variant[int]): Placement mode for creating
            joints from selection (0: Center, 1: Each).
        create_orientation (framework.Variant[int]): Orientation mode for
            creating joints from selection (0: World, 1: Component).
        divide_count (framework.Variant[int]): Number of equal segments when
            dividing between start and end nodes.
        divide_hierarchy (framework.Variant[int]): Hierarchy layout for
            divided joints (0: Chain, 1: Parallel).
        curve_divisions (framework.Variant[int]): Number of equal segments
            when creating a joint chain along a curve.
        orient_copy_space (framework.Variant[int]): Coordinate space used when
            pasting copied joint orientation (0: World, 1: Local).
        radius (framework.Variant[float]): Display radius to apply to joints.
        segment_scale_compensate (framework.Variant[bool]): Whether to enable
            segmentScaleCompensate on target joints.
        draw_style (framework.Variant[int]): Display drawStyle mode to apply
            to joints (0: Bone, 1: Multi-child as Box, 2: None, 3: Joint).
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
    create_placement: framework.Variant[int] = framework.Variant(
        PLACEMENT_CENTER
    )
    create_orientation: framework.Variant[int] = framework.Variant(
        ORIENTATION_COMPONENT
    )
    divide_count: framework.Variant[int] = framework.Variant(2)
    divide_hierarchy: framework.Variant[int] = framework.Variant(
        HIERARCHY_CHAIN
    )
    curve_divisions: framework.Variant[int] = framework.Variant(4)
    orient_copy_space: framework.Variant[int] = framework.Variant(SPACE_WORLD)
    radius: framework.Variant[float] = framework.Variant(1.0)
    segment_scale_compensate: framework.Variant[bool] = framework.Variant(False)
    draw_style: framework.Variant[int] = framework.Variant(
        dcc.joint.DRAW_STYLE_BONE
    )
    across: framework.Variant[int] = framework.Variant(1)
    function: framework.Variant[int] = framework.Variant(0)
    search: framework.Variant[str] = framework.Variant("_L_")
    replace: framework.Variant[str] = framework.Variant("_R_")


class CreateFromSelectionWidget(QtWidgets.QWidget):
    """Widget for creating joints from selected components or objects.

    Attributes:
        apply_requested (QtCore.Signal): Emitted when the create button is
            clicked.
    """

    apply_requested: QtCore.Signal = QtCore.Signal()

    def __init__(
        self,
        parent: QtWidgets.QWidget | None = None,
        flag: QtCore.Qt.WindowType = QtCore.Qt.WindowType.Widget,
    ) -> None:
        """Initializes the create from selection widget.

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

        self.__placement: QtWidgets.QComboBox = QtWidgets.QComboBox(self)
        self.__placement.addItems(PLACEMENT_MODES)
        form_layout.addRow(widgets.FormLabel("Placement"), self.__placement)

        self.__orientation: QtWidgets.QComboBox = QtWidgets.QComboBox(self)
        self.__orientation.addItems(ORIENTATION_MODES)
        form_layout.addRow(widgets.FormLabel("Orientation"), self.__orientation)

        button: QtWidgets.QPushButton = QtWidgets.QPushButton(
            "Create from Selection", self
        )
        button.clicked.connect(self.apply_requested.emit)
        main_layout.addWidget(button)

    def placement(self) -> int:
        """Returns the selected placement mode index.

        Returns:
            int: The placement mode index (0: Center, 1: Each).
        """
        return self.__placement.currentIndex()

    def set_placement(self, value: int) -> None:
        """Sets the placement mode index.

        Args:
            value (int): The placement mode index to select.
        """
        self.__placement.setCurrentIndex(value)

    def orientation(self) -> int:
        """Returns the selected orientation mode index.

        Returns:
            int: The orientation mode index (0: World, 1: Component).
        """
        return self.__orientation.currentIndex()

    def set_orientation(self, value: int) -> None:
        """Sets the orientation mode index.

        Args:
            value (int): The orientation mode index to select.
        """
        self.__orientation.setCurrentIndex(value)


class DivideJointWidget(QtWidgets.QWidget):
    """Widget for creating evenly divided joints between two nodes.

    Attributes:
        apply_requested (QtCore.Signal): Emitted when the divide button is
            clicked.
    """

    apply_requested: QtCore.Signal = QtCore.Signal()

    def __init__(
        self,
        parent: QtWidgets.QWidget | None = None,
        flag: QtCore.Qt.WindowType = QtCore.Qt.WindowType.Widget,
    ) -> None:
        """Initializes the divide joint widget.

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

        self.__start: widgets.NodePicker = widgets.NodePicker(
            self, multi_select=False
        )
        self.__start.set_placeholder_text("Start node (selection if empty)")
        form_layout.addRow(widgets.FormLabel("Start"), self.__start)

        self.__end: widgets.NodePicker = widgets.NodePicker(
            self, multi_select=False
        )
        self.__end.set_placeholder_text("End node (selection if empty)")
        form_layout.addRow(widgets.FormLabel("End"), self.__end)

        self.__divisions: QtWidgets.QSpinBox = QtWidgets.QSpinBox(self)
        self.__divisions.setRange(2, 100)
        self.__divisions.setMinimumWidth(50)
        form_layout.addRow(widgets.FormLabel("Divisions"), self.__divisions)

        self.__hierarchy: QtWidgets.QComboBox = QtWidgets.QComboBox(self)
        self.__hierarchy.addItems(HIERARCHY_MODES)
        form_layout.addRow(widgets.FormLabel("Hierarchy"), self.__hierarchy)

        button: QtWidgets.QPushButton = QtWidgets.QPushButton(
            "Divide Joints", self
        )
        button.clicked.connect(self.apply_requested.emit)
        main_layout.addWidget(button)

    def start(self) -> str:
        """Returns the registered start node name.

        Returns:
            str: The start node name, or an empty string.
        """
        return self.__start.text().strip()

    def end(self) -> str:
        """Returns the registered end node name.

        Returns:
            str: The end node name, or an empty string.
        """
        return self.__end.text().strip()

    def divisions(self) -> int:
        """Returns the number of segments to divide into.

        Returns:
            int: The segment count.
        """
        return self.__divisions.value()

    def set_divisions(self, value: int) -> None:
        """Sets the number of segments to divide into.

        Args:
            value (int): The segment count to set.
        """
        self.__divisions.setValue(value)

    def hierarchy(self) -> int:
        """Returns the selected hierarchy mode index.

        Returns:
            int: The hierarchy mode index (0: Chain, 1: Parallel).
        """
        return self.__hierarchy.currentIndex()

    def set_hierarchy(self, value: int) -> None:
        """Sets the hierarchy mode index.

        Args:
            value (int): The hierarchy mode index to select.
        """
        self.__hierarchy.setCurrentIndex(value)


class CreateFromCurveWidget(QtWidgets.QWidget):
    """Widget for creating joint chains along curves or NURBS isoparms.

    Attributes:
        apply_requested (QtCore.Signal): Emitted when the create button is
            clicked.
    """

    apply_requested: QtCore.Signal = QtCore.Signal()

    def __init__(
        self,
        parent: QtWidgets.QWidget | None = None,
        flag: QtCore.Qt.WindowType = QtCore.Qt.WindowType.Widget,
    ) -> None:
        """Initializes the create from curve widget.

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

        self.__divisions: QtWidgets.QSpinBox = QtWidgets.QSpinBox(self)
        self.__divisions.setRange(1, 200)
        self.__divisions.setMinimumWidth(50)
        form_layout.addRow(widgets.FormLabel("Divisions"), self.__divisions)

        button: QtWidgets.QPushButton = QtWidgets.QPushButton(
            "Create from Curve / Isoparm", self
        )
        button.clicked.connect(self.apply_requested.emit)
        main_layout.addWidget(button)

    def divisions(self) -> int:
        """Returns the number of segments along the curve.

        Returns:
            int: The segment count.
        """
        return self.__divisions.value()

    def set_divisions(self, value: int) -> None:
        """Sets the number of segments along the curve.

        Args:
            value (int): The segment count to set.
        """
        self.__divisions.setValue(value)


class CopyJointOrientWidget(QtWidgets.QWidget):
    """Widget for copying and pasting joint orientations in World/Local space.

    Attributes:
        copy_requested (QtCore.Signal): Emitted when the copy button is
            clicked.
        paste_requested (QtCore.Signal): Emitted when the paste button is
            clicked.
    """

    copy_requested: QtCore.Signal = QtCore.Signal()
    paste_requested: QtCore.Signal = QtCore.Signal()

    def __init__(
        self,
        parent: QtWidgets.QWidget | None = None,
        flag: QtCore.Qt.WindowType = QtCore.Qt.WindowType.Widget,
    ) -> None:
        """Initializes the copy/paste joint orient widget.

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

        self.__space: QtWidgets.QComboBox = QtWidgets.QComboBox(self)
        self.__space.addItems(ORIENT_SPACES)
        form_layout.addRow(widgets.FormLabel("Space"), self.__space)

        button_layout: QtWidgets.QHBoxLayout = QtWidgets.QHBoxLayout()
        button_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.addLayout(button_layout)

        copy_button: QtWidgets.QPushButton = QtWidgets.QPushButton(
            "Copy Orient", self
        )
        copy_button.clicked.connect(self.copy_requested.emit)
        button_layout.addWidget(copy_button)

        self.__paste_button: QtWidgets.QPushButton = QtWidgets.QPushButton(
            "Paste Orient", self
        )
        self.__paste_button.setEnabled(False)
        self.__paste_button.clicked.connect(self.paste_requested.emit)
        button_layout.addWidget(self.__paste_button)

    def space(self) -> int:
        """Returns the selected coordinate space index.

        Returns:
            int: The space index (0: World, 1: Local).
        """
        return self.__space.currentIndex()

    def set_space(self, value: int) -> None:
        """Sets the coordinate space index.

        Args:
            value (int): The space index to select.
        """
        self.__space.setCurrentIndex(value)

    def set_copied_source(self, source_name: str) -> None:
        """Enables the paste button and updates its tooltip with source info.

        Args:
            source_name (str): Short name of the copied source node.
        """
        self.__paste_button.setEnabled(True)
        self.__paste_button.setToolTip(
            f"Paste orientation copied from {source_name}"
        )


class SetRadiusWidget(QtWidgets.QWidget):
    """Widget for setting the display radius of target joints.

    Attributes:
        apply_requested (QtCore.Signal): Emitted when the set radius button is
            clicked.
    """

    apply_requested: QtCore.Signal = QtCore.Signal()

    def __init__(
        self,
        parent: QtWidgets.QWidget | None = None,
        flag: QtCore.Qt.WindowType = QtCore.Qt.WindowType.Widget,
    ) -> None:
        """Initializes the set radius widget.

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

        self.__radius: QtWidgets.QDoubleSpinBox = QtWidgets.QDoubleSpinBox(self)
        self.__radius.setRange(0.0, 1000.0)
        self.__radius.setSingleStep(0.1)
        self.__radius.setDecimals(2)
        self.__radius.setMinimumWidth(60)
        form_layout.addRow(widgets.FormLabel("Radius"), self.__radius)

        button: QtWidgets.QPushButton = QtWidgets.QPushButton(
            "Set Radius", self
        )
        button.clicked.connect(self.apply_requested.emit)
        main_layout.addWidget(button)

    def radius(self) -> float:
        """Returns the target joint display radius.

        Returns:
            float: The joint display radius value.
        """
        return self.__radius.value()

    def set_radius(self, value: float) -> None:
        """Sets the target joint display radius.

        Args:
            value (float): The joint display radius value to set.
        """
        self.__radius.setValue(value)


class SegmentScaleWidget(QtWidgets.QWidget):
    """Widget for configuring segmentScaleCompensate on target joints.

    Attributes:
        apply_requested (QtCore.Signal): Emitted when the apply button is
            clicked.
    """

    apply_requested: QtCore.Signal = QtCore.Signal()

    def __init__(
        self,
        parent: QtWidgets.QWidget | None = None,
        flag: QtCore.Qt.WindowType = QtCore.Qt.WindowType.Widget,
    ) -> None:
        """Initializes the segment scale compensate widget.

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

        self.__enabled: QtWidgets.QCheckBox = QtWidgets.QCheckBox(
            "Segment Scale Compensate", self
        )
        form_layout.addRow(widgets.FormLabel(""), self.__enabled)

        button: QtWidgets.QPushButton = QtWidgets.QPushButton(
            "Set Segment Scale Compensate", self
        )
        button.clicked.connect(self.apply_requested.emit)
        main_layout.addWidget(button)

    def is_enabled(self) -> bool:
        """Returns whether segmentScaleCompensate is enabled.

        Returns:
            bool: True if checked, False otherwise.
        """
        return self.__enabled.isChecked()

    def set_enabled(self, value: bool) -> None:
        """Sets the segmentScaleCompensate checkbox state.

        Args:
            value (bool): True to check, False to uncheck.
        """
        self.__enabled.setChecked(value)


class DrawStyleWidget(QtWidgets.QWidget):
    """Widget for setting the drawStyle attribute on target joints.

    Attributes:
        apply_requested (QtCore.Signal): Emitted when the set draw style
            button is clicked.
    """

    apply_requested: QtCore.Signal = QtCore.Signal()

    def __init__(
        self,
        parent: QtWidgets.QWidget | None = None,
        flag: QtCore.Qt.WindowType = QtCore.Qt.WindowType.Widget,
    ) -> None:
        """Initializes the draw style widget.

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

        self.__draw_style: QtWidgets.QComboBox = QtWidgets.QComboBox(self)
        self.__draw_style.addItems(dcc.joint.DRAW_STYLES)
        form_layout.addRow(widgets.FormLabel("Draw Style"), self.__draw_style)

        button: QtWidgets.QPushButton = QtWidgets.QPushButton(
            "Set Draw Style", self
        )
        button.clicked.connect(self.apply_requested.emit)
        main_layout.addWidget(button)

    def draw_style(self) -> int:
        """Returns the selected drawStyle enum index.

        Returns:
            int: The drawStyle index (0: Bone, 1: Multi-child as Box,
                2: None, 3: Joint).
        """
        return self.__draw_style.currentIndex()

    def set_draw_style(self, value: int) -> None:
        """Sets the drawStyle enum index.

        Args:
            value (int): The drawStyle index to select.
        """
        self.__draw_style.setCurrentIndex(value)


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
        self.__across.addItems(dcc.joint.MIRROR_PLANES)
        form_layout.addRow(widgets.FormLabel("Across"), self.__across)

        self.__function: QtWidgets.QComboBox = QtWidgets.QComboBox(self)
        self.__function.addItems(dcc.joint.MIRROR_FUNCTIONS)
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

        # Row 1: Primary axis, secondary axis, and chain alignment utilities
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
            "a_unify_orient.png",
            "Unify Chain Orient",
            self.unify_chain_orient,
        )
        self._add_icon_button(
            row_1,
            "a_align_v.png",
            "Straighten Joint Chain",
            self.straighten_joint_chain,
        )
        self._add_icon_button(
            row_1,
            "a_planarize_xz.png",
            "Planarize Joint Chain - XZ Plane / Rotate Y",
            partial(self.planarize_joint_chain, dcc.space.AXIS_Y),
        )
        self._add_icon_button(
            row_1,
            "a_planarize_xy.png",
            "Planarize Joint Chain - XY Plane / Rotate Z",
            partial(self.planarize_joint_chain, dcc.space.AXIS_Z),
        )
        row_1.addStretch(True)

        # Row 2: Display, selection, and attribute lock utilities
        row_2: QtWidgets.QHBoxLayout = QtWidgets.QHBoxLayout()
        layout.addLayout(row_2)
        self._add_icon_button(
            row_2,
            "a_select.png",
            "Select End Joints",
            self.select_end_joints,
        )
        self._add_icon_button(
            row_2,
            "a_show_local_axis.png",
            "Show Local Rotation Axes",
            partial(self.set_display_local_axis, True),
        )
        self._add_icon_button(
            row_2,
            "a_hide_local_axis.png",
            "Hide Local Rotation Axes",
            partial(self.set_display_local_axis, False),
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
        self._add_icon_button(
            row_2,
            "a_remove_color.png",
            "Remove Object Color",
            self.remove_color,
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

        dcc.joint.aim_at_child(joints)
        cmds.select(*joints, replace=True)
        _logger.info("Done.")

    @dcc.undo
    def reverse_primary_axis(self) -> None:
        """Reverses the primary axis orientation of selected joints."""
        joints: list[str] = cmds.ls(selection=True, type="joint", long=True)
        if not joints:
            _logger.error("Select at least one joint to reverse.")
            return

        dcc.joint.reverse_primary_axis(joints)
        cmds.select(*joints, replace=True)
        _logger.info("Done.")

    @dcc.undo
    def set_same_as_parent(self) -> None:
        """Aligns selected joints to match their parent's orientation."""
        joints: list[str] = cmds.ls(selection=True, type="joint", long=True)
        if not joints:
            _logger.error("Select at least one joint.")
            return

        dcc.joint.set_same_as_parent(joints)
        cmds.select(*joints, replace=True)
        _logger.info("Done.")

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

        dcc.joint.twist(joints, degree)
        cmds.select(*joints, replace=True)
        _logger.info("Done.")

    @dcc.undo
    def lock_transform(self) -> None:
        """Locks transform and visibility attributes on selected joints."""
        joints: list[str] = cmds.ls(selection=True, type="joint", long=True)
        if not joints:
            _logger.error("Select at least one joint to lock.")
            return

        dcc.attribute.set_locked(
            joints, dcc.attribute.TRANSFORM_ATTRS, True, keyable=False
        )
        _logger.info("Done.")

    @dcc.undo
    def unlock_transform(self) -> None:
        """Unlocks transform and visibility attributes on selected joints."""
        joints: list[str] = cmds.ls(selection=True, type="joint", long=True)
        if not joints:
            _logger.error("Select at least one joint to unlock.")
            return

        dcc.attribute.set_locked(
            joints, dcc.attribute.TRANSFORM_ATTRS, False, keyable=True
        )
        _logger.info("Done.")

    @dcc.undo
    def lock_joint_orient(self) -> None:
        """Locks jointOrient attributes on selected joints."""
        joints: list[str] = cmds.ls(selection=True, type="joint", long=True)
        if not joints:
            _logger.error("Select at least one joint to lock.")
            return

        dcc.attribute.set_locked(
            joints, dcc.joint.JOINT_ORIENT_ATTRS, True, keyable=False
        )
        _logger.info("Done.")

    @dcc.undo
    def unlock_joint_orient(self) -> None:
        """Unlocks jointOrient attributes on selected joints."""
        joints: list[str] = cmds.ls(selection=True, type="joint", long=True)
        if not joints:
            _logger.error("Select at least one joint to unlock.")
            return

        dcc.attribute.set_locked(
            joints, dcc.joint.JOINT_ORIENT_ATTRS, False, keyable=False
        )
        _logger.info("Done.")

    @dcc.undo
    def lock_and_hide(self) -> None:
        """Locks transforms and joint orient, and hides selected joints."""
        joints: list[str] = cmds.ls(selection=True, type="joint", long=True)
        if not joints:
            _logger.error("Select at least one joint to lock and hide.")
            return

        dcc.attribute.set_locked(
            joints, dcc.attribute.TRANSFORM_ATTRS, True, keyable=False
        )
        dcc.attribute.set_locked(
            joints, dcc.joint.JOINT_ORIENT_ATTRS, True, keyable=False
        )
        for joint in joints:
            dcc.attribute.safe_set_attr(f"{joint}.v", False)

        _logger.info("Done.")

    @dcc.undo
    def unlock_and_show(self) -> None:
        """Unlocks transforms and joint orient, and shows selected joints."""
        joints: list[str] = cmds.ls(selection=True, type="joint", long=True)
        if not joints:
            _logger.error("Select at least one joint to unlock and show.")
            return

        dcc.attribute.set_locked(
            joints, dcc.attribute.TRANSFORM_ATTRS, False, keyable=True
        )
        dcc.attribute.set_locked(
            joints, dcc.joint.JOINT_ORIENT_ATTRS, False, keyable=False
        )
        for joint in joints:
            dcc.attribute.safe_set_attr(f"{joint}.v", True)

        _logger.info("Done.")

    @dcc.undo
    def straighten_joint_chain(self) -> None:
        """Aligns intermediate joints in a straight line between two joints."""
        selection: list[str] = cmds.ls(selection=True, type="joint", long=True)
        if len(selection) != 2:
            _logger.error(
                "Select exactly two joints: the start joint and the end joint."
            )
            return

        if not dcc.joint.straighten_chain(selection[0], selection[1]):
            _logger.error(
                "Could not find a valid hierarchy between the selected joints."
            )
            return

        cmds.select(*selection, replace=True)
        _logger.info("Done.")

    @dcc.undo
    def remove_color(self) -> None:
        """Disables object wireframe color for target or all scene joints."""
        selection: list[str] = cmds.ls(selection=True, long=True)
        joints: list[str] = dcc.joint.resolve_targets(selection or None)
        if not joints:
            _logger.warning("No joints found.")
            return

        dcc.joint.clear_object_color(joints)
        _logger.info("Done.")

    @dcc.undo
    def set_display_local_axis(self, visible: bool) -> None:
        """Sets local rotation axis visibility for selected or all joints.

        Args:
            visible (bool): True to show local axes, False to hide them.
        """
        selection: list[str] = cmds.ls(selection=True, long=True)
        joints: list[str] = dcc.joint.resolve_targets(
            selection or None,
            include_hierarchy=False,
        )
        if not joints:
            _logger.warning("No joints found.")
            return

        dcc.node.set_display_local_axis(visible, joints, force=True)
        _logger.info("Done.")

    @dcc.undo
    def select_end_joints(self) -> None:
        """Selects leaf joints under selection or across the entire scene."""
        selection: list[str] = cmds.ls(selection=True, long=True)
        end_joints: list[str] = dcc.joint.find_end_joints(selection or None)
        if not end_joints:
            _logger.warning("No end joints found.")
            cmds.select(clear=True)
            return

        cmds.select(*end_joints, replace=True)
        _logger.info("Done.")

    @dcc.undo
    def unify_chain_orient(self) -> None:
        """Unifies primary and secondary axes down selected joint chains."""
        joints: list[str] = cmds.ls(selection=True, type="joint", long=True)
        if not joints:
            _logger.error("Select at least one root joint to unify.")
            return

        dcc.joint.unify_chain_orient(joints)
        cmds.select(*joints, replace=True)
        _logger.info("Done.")

    @dcc.undo
    def planarize_joint_chain(
        self,
        hinge_axis: int = dcc.space.AXIS_Y,
    ) -> None:
        """Aligns a joint chain onto a single plane for clean IK behavior.

        Args:
            hinge_axis (int, optional): Plane normal / hinge rotation axis
                (AXIS_Y for XZ plane, AXIS_Z for XY plane).
                Defaults to dcc.space.AXIS_Y.
        """
        selection: list[str] = cmds.ls(selection=True, type="joint", long=True)
        if len(selection) < 2:
            _logger.error(
                "Select start and end joints, or at least three joints in a "
                "chain."
            )
            return

        if not dcc.joint.planarize_chain(selection, hinge_axis=hinge_axis):
            _logger.error(
                "Could not find a valid chain of at least three joints."
            )
            return

        cmds.select(*selection, replace=True)
        _logger.info("Done.")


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
        self.__create_from_selection: CreateFromSelectionWidget
        self.__divide_joint: DivideJointWidget
        self.__create_from_curve: CreateFromCurveWidget
        self.__copy_orient: CopyJointOrientWidget
        self.__copied_world_rot: OpenMaya.MMatrix | None = None
        self.__copied_local_orient: tuple[float, float, float] | None = None
        self.__set_radius: SetRadiusWidget
        self.__segment_scale: SegmentScaleWidget
        self.__draw_style: DrawStyleWidget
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

        self.__create_from_selection = CreateFromSelectionWidget(parent)
        self.__create_from_selection.apply_requested.connect(
            self.apply_create_from_selection
        )

        self.__divide_joint = DivideJointWidget(parent)
        self.__divide_joint.apply_requested.connect(self.apply_divide_joints)

        self.__create_from_curve = CreateFromCurveWidget(parent)
        self.__create_from_curve.apply_requested.connect(
            self.apply_create_from_curve
        )

        self.__copy_orient = CopyJointOrientWidget(parent)
        self.__copy_orient.copy_requested.connect(self.apply_copy_orient)
        self.__copy_orient.paste_requested.connect(self.apply_paste_orient)

        self.__set_radius = SetRadiusWidget(parent)
        self.__set_radius.apply_requested.connect(self.apply_set_radius)

        self.__segment_scale = SegmentScaleWidget(parent)
        self.__segment_scale.apply_requested.connect(
            self.apply_segment_scale_compensate
        )

        self.__draw_style = DrawStyleWidget(parent)
        self.__draw_style.apply_requested.connect(self.apply_draw_style)

        self.__mirror_joint = MirrorJointWidget(parent)
        self.__mirror_joint.apply_requested.connect(self.apply_mirror)

        self.__tab_widget.addTab(
            self._create_tab_page(
                self.__create_from_selection,
                self.__create_from_curve,
                self.__divide_joint,
            ),
            "Create",
        )
        self.__tab_widget.addTab(
            self._create_tab_page(
                self.__copy_orient,
                self.__set_radius,
                self.__segment_scale,
                self.__draw_style,
            ),
            "Edit",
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
        settings.create_placement.bind(
            setter=self.__create_from_selection.set_placement,
            getter=self.__create_from_selection.placement,
        )
        settings.create_orientation.bind(
            setter=self.__create_from_selection.set_orientation,
            getter=self.__create_from_selection.orientation,
        )
        settings.divide_count.bind(
            setter=self.__divide_joint.set_divisions,
            getter=self.__divide_joint.divisions,
        )
        settings.divide_hierarchy.bind(
            setter=self.__divide_joint.set_hierarchy,
            getter=self.__divide_joint.hierarchy,
        )
        settings.curve_divisions.bind(
            setter=self.__create_from_curve.set_divisions,
            getter=self.__create_from_curve.divisions,
        )
        settings.orient_copy_space.bind(
            setter=self.__copy_orient.set_space,
            getter=self.__copy_orient.space,
        )
        settings.radius.bind(
            setter=self.__set_radius.set_radius,
            getter=self.__set_radius.radius,
        )
        settings.segment_scale_compensate.bind(
            setter=self.__segment_scale.set_enabled,
            getter=self.__segment_scale.is_enabled,
        )
        settings.draw_style.bind(
            setter=self.__draw_style.set_draw_style,
            getter=self.__draw_style.draw_style,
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
    def apply_create_from_selection(self) -> None:
        """Validates selection and creates joints on selected items."""
        self.save_settings()

        selection: list[str] = cmds.ls(selection=True, flatten=True, long=True)
        if not selection:
            _logger.error("Select components or objects to create joints.")
            return

        settings: Settings = self.tool_settings()
        created: list[str] = dcc.joint.create_from_selection(
            selection,
            each=settings.create_placement.value() == PLACEMENT_EACH,
            align=settings.create_orientation.value() == ORIENTATION_COMPONENT,
        )
        if not created:
            _logger.error(
                "No supported components or objects found in selection."
            )
            return

        cmds.select(*created, replace=True)
        _logger.info("Done.")

    def _resolve_divide_targets(self) -> tuple[str, str]:
        """Resolves start and end nodes from UI pickers or current selection.

        Returns:
            tuple[str, str]: Resolved (start, end) full DAG paths, or ("", "")
                if validation fails.
        """
        start: str = self.__divide_joint.start()
        end: str = self.__divide_joint.end()

        if not start and not end:
            selection: list[str] = cmds.ls(
                selection=True, type="transform", long=True
            )
            if len(selection) == 1:
                if cmds.nodeType(selection[0]) == "joint":
                    children: list[str] = (
                        cmds.listRelatives(
                            selection[0],
                            children=True,
                            fullPath=True,
                            type="joint",
                        )
                        or []
                    )
                    if children:
                        start, end = selection[0], children[0]

                if not end:
                    _logger.error(
                        "Select two nodes, or a joint with a child joint."
                    )
                    return "", ""

            elif len(selection) >= 2:
                start, end = selection[0], selection[1]

            else:
                _logger.error("Select start and end nodes to divide.")
                return "", ""

        elif start and not end:
            if not cmds.objExists(start):
                _logger.error("Invalid or missing start node: %s", start)
                return "", ""

            start_long: str = cmds.ls(start, long=True)[0]
            selection = [
                item
                for item in cmds.ls(selection=True, type="transform", long=True)
                if item != start_long
            ]
            if selection:
                end = selection[0]

            else:
                children = (
                    cmds.listRelatives(
                        start_long,
                        children=True,
                        fullPath=True,
                        type="joint",
                    )
                    or []
                )
                if children:
                    end = children[0]

                else:
                    _logger.error("Select or specify an end node.")
                    return "", ""

        elif not start and end:
            if not cmds.objExists(end):
                _logger.error("Invalid or missing end node: %s", end)
                return "", ""

            end_long: str = cmds.ls(end, long=True)[0]
            selection = [
                item
                for item in cmds.ls(selection=True, type="transform", long=True)
                if item != end_long
            ]
            if selection:
                start = selection[0]

            else:
                parents: list[str] = (
                    cmds.listRelatives(
                        end_long,
                        parent=True,
                        fullPath=True,
                        type="joint",
                    )
                    or []
                )
                if parents:
                    start = parents[0]

                else:
                    _logger.error("Select or specify a start node.")
                    return "", ""

        for label, node in (("start", start), ("end", end)):
            if not cmds.objExists(node):
                _logger.error("Invalid or missing %s node: %s", label, node)
                return "", ""

        resolved_start: str = cmds.ls(start, long=True)[0]
        resolved_end: str = cmds.ls(end, long=True)[0]
        if resolved_start == resolved_end:
            _logger.error("Start and end nodes must be different.")
            return "", ""

        return resolved_start, resolved_end

    @dcc.undo
    def apply_divide_joints(self) -> None:
        """Validates targets and creates evenly divided joints."""
        self.save_settings()

        start: str
        end: str
        start, end = self._resolve_divide_targets()
        if not start or not end:
            return

        settings: Settings = self.tool_settings()
        created: list[str] = dcc.joint.divide(
            start,
            end,
            divisions=settings.divide_count.value(),
            parallel=settings.divide_hierarchy.value() == HIERARCHY_PARALLEL,
        )
        if not created:
            _logger.error("Could not divide between the specified nodes.")
            return

        cmds.select(*created, replace=True)
        _logger.info("Done.")

    @dcc.undo
    def apply_create_from_curve(self) -> None:
        """Validates selection and creates joint chains from curves/isoparms."""
        self.save_settings()

        selection: list[str] = cmds.ls(selection=True, flatten=True, long=True)
        if not selection:
            _logger.error("Select at least one NURBS curve or isoparm.")
            return

        curve_candidates: list[str] = []
        isoparms: list[str] = []
        seen_isoparms: set[str] = set()

        for item in selection:
            if "." in item:
                if (
                    item not in seen_isoparms
                    and dcc.surface.parse_isoparm(item) is not None
                ):
                    seen_isoparms.add(item)
                    isoparms.append(item)

            else:
                curve_candidates.append(item)

        curves: list[str] = (
            dcc.curve.resolve_curves(curve_candidates)
            if curve_candidates
            else []
        )
        if not curves and not isoparms:
            _logger.error("No NURBS curves or isoparms found in selection.")
            return

        settings: Settings = self.tool_settings()
        divisions: int = settings.curve_divisions.value()
        created: list[str] = []

        for curve in curves:
            created.extend(dcc.joint.create_from_curve(curve, divisions))

        for isoparm in isoparms:
            created.extend(dcc.joint.create_from_isoparm(isoparm, divisions))

        if not created:
            _logger.error("Could not create joints from the selection.")
            return

        cmds.select(*created, replace=True)
        _logger.info("Done.")

    def apply_copy_orient(self) -> None:
        """Copies world rotation and local jointOrient from the first node."""
        self.save_settings()

        selection: list[str] = cmds.ls(
            selection=True, type="transform", long=True
        )
        if not selection:
            _logger.error("Select a joint or transform to copy orientation.")
            return

        source: str = selection[0]
        short_name: str = source.split("|")[-1]
        self.__copied_world_rot = dcc.space.get_world_rotation(source)

        if cmds.nodeType(source) == "joint":
            self.__copied_local_orient = dcc.joint.get_local_orient(source)
            _logger.info("Copied orientation from %s.", short_name)

        else:
            self.__copied_local_orient = None
            _logger.warning(
                "Copied world orientation from %s "
                "(not a joint; local jointOrient unavailable).",
                short_name,
            )

        self.__copy_orient.set_copied_source(short_name)
        _logger.info("Done.")

    @dcc.undo
    def apply_paste_orient(self) -> None:
        """Pastes the copied orientation onto selected joints."""
        self.save_settings()

        if self.__copied_world_rot is None:
            _logger.error("No orientation copied yet.")
            return

        joints: list[str] = cmds.ls(selection=True, type="joint", long=True)
        if not joints:
            _logger.error("Select at least one joint to paste orientation.")
            return

        settings: Settings = self.tool_settings()
        space: int = settings.orient_copy_space.value()
        target_uuids: list[str] = [cmds.ls(jnt, uuid=True)[0] for jnt in joints]

        if space == SPACE_WORLD:
            dcc.joint.set_orient_world(joints, self.__copied_world_rot)

        else:
            if self.__copied_local_orient is None:
                _logger.error(
                    "Copied source is not a joint; local jointOrient is "
                    "unavailable."
                )
                return
            dcc.joint.set_orient_local(joints, self.__copied_local_orient)

        restored: list[str] = []
        for uuid in target_uuids:
            resolved: str = cmds.ls(uuid, long=True)[0]
            restored.append(resolved)

        if restored:
            cmds.select(*restored, replace=True)

        _logger.info("Done.")

    @dcc.undo
    def apply_set_radius(self) -> None:
        """Applies the configured display radius to selected or all joints."""
        self.save_settings()

        selection: list[str] = cmds.ls(selection=True, long=True)
        joints: list[str] = dcc.joint.resolve_targets(
            selection or None,
            include_hierarchy=False,
        )
        if not joints:
            _logger.warning("No joints found.")
            return

        settings: Settings = self.tool_settings()
        dcc.joint.set_radius(joints, settings.radius.value())
        _logger.info("Done.")

    @dcc.undo
    def apply_segment_scale_compensate(self) -> None:
        """Applies segmentScaleCompensate state to selected or all joints."""
        self.save_settings()

        selection: list[str] = cmds.ls(selection=True, long=True)
        joints: list[str] = dcc.joint.resolve_targets(
            selection or None,
            include_hierarchy=False,
        )
        if not joints:
            _logger.warning("No joints found.")
            return

        settings: Settings = self.tool_settings()
        dcc.joint.set_segment_scale_compensate(
            joints,
            enabled=settings.segment_scale_compensate.value(),
        )
        _logger.info("Done.")

    @dcc.undo
    def apply_draw_style(self) -> None:
        """Applies the configured drawStyle to selected or all joints."""
        self.save_settings()

        selection: list[str] = cmds.ls(selection=True, long=True)
        joints: list[str] = dcc.joint.resolve_targets(
            selection or None,
            include_hierarchy=False,
        )
        if not joints:
            _logger.warning("No joints found.")
            return

        settings: Settings = self.tool_settings()
        dcc.joint.set_draw_style(joints, settings.draw_style.value())
        _logger.info("Done.")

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
            dcc.joint.mirror(
                joint,
                across=settings.across.value(),
                function=settings.function.value(),
                search=settings.search.value(),
                replace=settings.replace.value(),
            )

        _logger.info("Done.")


def main(unique_id: str = "") -> None:
    """Initializes and displays the main application window.

    Args:
        unique_id (str, optional): A unique identifier for restoring
            window states. Defaults to "".
    """
    window: MainWindow = MainWindow(unique_id=unique_id)
    window.show()
