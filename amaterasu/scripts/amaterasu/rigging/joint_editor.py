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
import re
from collections.abc import Callable, Generator
from contextlib import contextmanager
from functools import partial
from itertools import pairwise, product
from typing import Any, NamedTuple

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

PLACEMENT_CENTER: int = 0
PLACEMENT_EACH: int = 1
PLACEMENT_MODES: tuple[str, ...] = ("Center", "Each")
ORIENTATION_WORLD: int = 0
ORIENTATION_COMPONENT: int = 1
ORIENTATION_MODES: tuple[str, ...] = ("World", "Component")
_PARAM_COMP_PATTERN: re.Pattern[str] = re.compile(
    r"^(u|v|uv|sf|ep)\[([^\]]+)\](?:\[([^\]]+)\])?$"
)

HIERARCHY_CHAIN: int = 0
HIERARCHY_PARALLEL: int = 1
HIERARCHY_MODES: tuple[str, ...] = ("Chain", "Parallel")

_ISOPARM_PATTERN: re.Pattern[str] = re.compile(
    r"^(u|v)\[([^\]]+)\](?:\[([^\]]+)\])?$"
)

DRAW_STYLE_BONE: int = 0
DRAW_STYLE_BOX: int = 1
DRAW_STYLE_NONE: int = 2
DRAW_STYLE_JOINT: int = 3
DRAW_STYLES: tuple[str, ...] = ("Bone", "Multi-child as Box", "None", "Joint")


class _ComponentSample(NamedTuple):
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
    create_placement: framework.Variant[int] = framework.Variant(0)
    create_orientation: framework.Variant[int] = framework.Variant(1)
    divide_count: framework.Variant[int] = framework.Variant(2)
    divide_hierarchy: framework.Variant[int] = framework.Variant(0)
    curve_divisions: framework.Variant[int] = framework.Variant(4)
    radius: framework.Variant[float] = framework.Variant(1.0)
    segment_scale_compensate: framework.Variant[bool] = framework.Variant(False)
    draw_style: framework.Variant[int] = framework.Variant(DRAW_STYLE_BONE)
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
        self.__draw_style.addItems(DRAW_STYLES)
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
            partial(self.planarize_joint_chain, AXIS_Y),
        )
        self._add_icon_button(
            row_1,
            "a_planarize_xy.png",
            "Planarize Joint Chain - XY Plane / Rotate Z",
            partial(self.planarize_joint_chain, AXIS_Z),
        )
        # self._add_icon_button(
        #     row_1,
        #     "a_scale.png",
        #     "Fix Segment Scale Compensate",
        #     self.fix_segment_scale_compensate,
        # )
        # self._add_icon_button(
        #     row_1,
        #     "a_one.png",
        #     "Reset Radius to 1 (Selected hierarchy, or all if none selected)",
        #     self.set_radius_to_one,
        # )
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

    # @dcc.undo
    # def fix_segment_scale_compensate(self) -> None:
    #     """Disables segmentScaleCompensate and links parent scale plugs."""
    #     joints: list[str] = cmds.ls(selection=True, type="joint", long=True)
    #     if not joints:
    #         _logger.error("Select at least one joint.")
    #         return

    #     fix_segment_scale_compensate(joints)

    # @dcc.undo
    # def set_radius_to_one(self) -> None:
    #     """Sets display radius to 1.0 for target joints or all scene joints."""
    #     selection: list[str] = cmds.ls(selection=True, long=True)
    #     joints: list[str] = resolve_target_joints(selection or None)
    #     if not joints:
    #         _logger.warning("No joints found.")
    #         return

    #     for joint in joints:
    #         safe_set_attr(f"{joint}.radius", 1.0)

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
    def set_display_local_axis(self, visible: bool) -> None:
        """Sets local rotation axis visibility for selected or all joints.

        Args:
            visible (bool): True to show local axes, False to hide them.
        """
        selection: list[str] = cmds.ls(selection=True, long=True)
        joints: list[str] = resolve_target_joints(
            selection or None,
            include_hierarchy=False,
        )
        if not joints:
            _logger.warning("No joints found.")
            return

        set_display_local_axis(joints, visible)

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

    @dcc.undo
    def unify_chain_orient(self) -> None:
        """Unifies primary and secondary axes down selected joint chains."""
        joints: list[str] = cmds.ls(selection=True, type="joint", long=True)
        if not joints:
            _logger.error("Select at least one root joint to unify.")
            return

        unify_joint_chain_orient(joints)
        cmds.select(*joints, replace=True)

    @dcc.undo
    def planarize_joint_chain(self, hinge_axis: int = AXIS_Y) -> None:
        """Aligns a joint chain onto a single plane for clean IK behavior.

        Args:
            hinge_axis (int, optional): Plane normal / hinge rotation axis
                (AXIS_Y for XZ plane, AXIS_Z for XY plane). Defaults to AXIS_Y.
        """
        selection: list[str] = cmds.ls(selection=True, type="joint", long=True)
        if len(selection) < 2:
            _logger.error(
                "Select start and end joints, or at least three joints in a "
                "chain."
            )
            return

        if not planarize_joint_chain(selection, hinge_axis=hinge_axis):
            _logger.error(
                "Could not find a valid chain of at least three joints."
            )
            return

        cmds.select(*selection, replace=True)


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
                self.__divide_joint,
                self.__create_from_curve,
            ),
            "Create",
        )
        self.__tab_widget.addTab(
            self._create_tab_page(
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
        created: list[str] = create_joints_from_selection(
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
        created: list[str] = divide_joints(
            start,
            end,
            divisions=settings.divide_count.value(),
            parallel=settings.divide_hierarchy.value() == HIERARCHY_PARALLEL,
        )
        if not created:
            _logger.error("Could not divide between the specified nodes.")
            return

        cmds.select(*created, replace=True)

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
                    and _parse_isoparm(item) is not None
                ):
                    seen_isoparms.add(item)
                    isoparms.append(item)
            else:
                curve_candidates.append(item)

        curves: list[str] = (
            _resolve_nurbs_curves(curve_candidates) if curve_candidates else []
        )
        if not curves and not isoparms:
            _logger.error("No NURBS curves or isoparms found in selection.")
            return

        settings: Settings = self.tool_settings()
        divisions: int = settings.curve_divisions.value()
        created: list[str] = []

        for curve in curves:
            created.extend(create_joints_from_curve(curve, divisions))

        for isoparm in isoparms:
            created.extend(create_joints_from_isoparm(isoparm, divisions))

        if not created:
            _logger.error("Could not create joints from the selection.")
            return

        cmds.select(*created, replace=True)

    @dcc.undo
    def apply_set_radius(self) -> None:
        """Applies the configured display radius to selected or all joints."""
        self.save_settings()

        selection: list[str] = cmds.ls(selection=True, long=True)
        joints: list[str] = resolve_target_joints(
            selection or None,
            include_hierarchy=False,
        )
        if not joints:
            _logger.warning("No joints found.")
            return

        settings: Settings = self.tool_settings()
        set_joint_radius(joints, settings.radius.value())

    @dcc.undo
    def apply_segment_scale_compensate(self) -> None:
        """Applies segmentScaleCompensate state to selected or all joints."""
        self.save_settings()

        selection: list[str] = cmds.ls(selection=True, long=True)
        joints: list[str] = resolve_target_joints(
            selection or None,
            include_hierarchy=False,
        )
        if not joints:
            _logger.warning("No joints found.")
            return

        settings: Settings = self.tool_settings()
        set_segment_scale_compensate(
            joints,
            enabled=settings.segment_scale_compensate.value(),
        )

    @dcc.undo
    def apply_draw_style(self) -> None:
        """Applies the configured drawStyle to selected or all joints."""
        self.save_settings()

        selection: list[str] = cmds.ls(selection=True, long=True)
        joints: list[str] = resolve_target_joints(
            selection or None,
            include_hierarchy=False,
        )
        if not joints:
            _logger.warning("No joints found.")
            return

        settings: Settings = self.tool_settings()
        set_joint_draw_style(joints, settings.draw_style.value())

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
    result: OpenMaya.MVector = OpenMaya.MVector(
        matrix[offset], matrix[offset + 1], matrix[offset + 2]
    ).normal()
    return result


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


def _transform_normal(
    normal: OpenMaya.MVector,
    inv_world_matrix: OpenMaya.MMatrix,
) -> OpenMaya.MVector:
    """Transforms an object-space normal to world space via (M^-1)^T.

    Using the inverse-transpose matrix preserves perpendicularity to the
    surface even when the mesh transform has non-uniform scale or shear.

    Args:
        normal (OpenMaya.MVector): Object-space normal vector.
        inv_world_matrix (OpenMaya.MMatrix): Inverse world matrix of the
            geometry shape (dag_path.inclusiveMatrixInverse()).

    Returns:
        OpenMaya.MVector: World-space normal vector (unnormalized).
    """
    return OpenMaya.MVector(
        normal.x * inv_world_matrix[0]
        + normal.y * inv_world_matrix[1]
        + normal.z * inv_world_matrix[2],
        normal.x * inv_world_matrix[4]
        + normal.y * inv_world_matrix[5]
        + normal.z * inv_world_matrix[6],
        normal.x * inv_world_matrix[8]
        + normal.y * inv_world_matrix[9]
        + normal.z * inv_world_matrix[10],
    )


def _canonicalize_vector(vec: OpenMaya.MVector) -> OpenMaya.MVector:
    """Flips a vector so its dominant component is positive.

    Args:
        vec (OpenMaya.MVector): Input vector.

    Returns:
        OpenMaya.MVector: Vector with a deterministic sign.
    """
    components: tuple[float, float, float] = (vec.x, vec.y, vec.z)
    dominant: float = max(components, key=abs)
    return -vec if dominant < 0.0 else vec


def _jacobi_eigen_3x3(
    matrix: list[list[float]],
) -> list[tuple[float, OpenMaya.MVector]]:
    """Computes eigenvalues and eigenvectors of a 3x3 symmetric matrix.

    Args:
        matrix (list[list[float]]): A 3x3 symmetric matrix.

    Returns:
        list[tuple[float, OpenMaya.MVector]]: Pairs of (eigenvalue, unit
            eigenvector) sorted in descending order of eigenvalue.
    """
    a: list[list[float]] = [row[:] for row in matrix]
    v: list[list[float]] = [
        [1.0, 0.0, 0.0],
        [0.0, 1.0, 0.0],
        [0.0, 0.0, 1.0],
    ]

    for _ in range(30):
        p: int = 0
        q: int = 1
        max_off: float = abs(a[0][1])
        for i, j in ((0, 2), (1, 2)):
            val: float = abs(a[i][j])
            if val > max_off:
                max_off = val
                p, q = i, j

        if max_off < 1e-10:
            break

        diff: float = a[q][q] - a[p][p]
        if abs(a[p][q]) < 1e-15 * abs(diff):
            t: float = a[p][q] / diff
        else:
            phi: float = diff / (2.0 * a[p][q])
            t = 1.0 / (abs(phi) + math.sqrt(phi * phi + 1.0))
            if phi < 0.0:
                t = -t

        c: float = 1.0 / math.sqrt(1.0 + t * t)
        s: float = t * c

        a_pq: float = a[p][q]
        a[p][p] -= t * a_pq
        a[q][q] += t * a_pq
        a[p][q] = 0.0
        a[q][p] = 0.0

        r: int = 3 - p - q
        a_rp: float = a[r][p]
        a_rq: float = a[r][q]
        a[r][p] = c * a_rp - s * a_rq
        a[p][r] = a[r][p]
        a[r][q] = s * a_rp + c * a_rq
        a[q][r] = a[r][q]

        for k in range(3):
            v_kp: float = v[k][p]
            v_kq: float = v[k][q]
            v[k][p] = c * v_kp - s * v_kq
            v[k][q] = s * v_kp + c * v_kq

    pairs: list[tuple[float, OpenMaya.MVector]] = [
        (a[i][i], OpenMaya.MVector(v[0][i], v[1][i], v[2][i]).normal())
        for i in range(3)
    ]
    pairs.sort(key=lambda item: item[0], reverse=True)
    return pairs


def _pca_frame(
    positions: list[OpenMaya.MVector],
) -> list[tuple[float, OpenMaya.MVector]]:
    """Computes principal axes of a 3D point cloud via covariance PCA.

    Args:
        positions (list[OpenMaya.MVector]): World-space sample positions.

    Returns:
        list[tuple[float, OpenMaya.MVector]]: Eigenvalue and unit eigenvector
            pairs sorted from largest to smallest variance.
    """
    count: int = len(positions)
    center: OpenMaya.MVector = OpenMaya.MVector(0.0, 0.0, 0.0)
    for pos in positions:
        center += pos
    center /= float(count)

    cov: list[list[float]] = [
        [0.0, 0.0, 0.0],
        [0.0, 0.0, 0.0],
        [0.0, 0.0, 0.0],
    ]
    for pos in positions:
        d: OpenMaya.MVector = pos - center
        cov[0][0] += d.x * d.x
        cov[0][1] += d.x * d.y
        cov[0][2] += d.x * d.z
        cov[1][1] += d.y * d.y
        cov[1][2] += d.y * d.z
        cov[2][2] += d.z * d.z

    inv_n: float = 1.0 / float(count)
    for i in range(3):
        for j in range(i, 3):
            cov[i][j] *= inv_n
            cov[j][i] = cov[i][j]

    return _jacobi_eigen_3x3(cov)


def _curve_normal(
    curve_fn: OpenMaya.MFnNurbsCurve,
    param: float,
) -> OpenMaya.MVector:
    """Returns the curve normal at a parameter with a safe fallback.

    Args:
        curve_fn (OpenMaya.MFnNurbsCurve): Target NURBS curve function set.
        param (float): Parameter value along the curve.

    Returns:
        OpenMaya.MVector: Curve normal vector, or world Y if curvature is zero.
    """
    try:
        normal: OpenMaya.MVector = curve_fn.normal(
            param, OpenMaya.MSpace.kWorld
        )
        if normal.length() >= 1e-6:
            return normal.normal()  # type: ignore
    except RuntimeError:
        pass

    return OpenMaya.MVector(0.0, 1.0, 0.0)


def _mesh_vertex_tangent(
    mesh_fn: OpenMaya.MFnMesh,
    vtx_id: int,
    face_ids: Any,
    pos: OpenMaya.MVector,
    normal: OpenMaya.MVector,
    connected_verts: Any,
    has_uvs: bool,
) -> OpenMaya.MVector:
    """Computes a world-space tangent vector at a mesh vertex.

    Uses averaged UV tangents when available, falling back to a connected
    edge direction when UVs are missing or degenerate.

    Args:
        mesh_fn (OpenMaya.MFnMesh): Source mesh function set.
        vtx_id (int): Vertex index.
        face_ids (Any): Iterable of adjacent face indices.
        pos (OpenMaya.MVector): World-space vertex position.
        normal (OpenMaya.MVector): World-space vertex normal.
        connected_verts (Any): Iterable of connected vertex indices.
        has_uvs (bool): Whether the mesh has UV coordinates.

    Returns:
        OpenMaya.MVector: World-space tangent vector.
    """
    if has_uvs:
        tangent_sum: OpenMaya.MVector = OpenMaya.MVector(0.0, 0.0, 0.0)
        for face_id in face_ids:
            try:
                tan: OpenMaya.MVector = mesh_fn.getFaceVertexTangent(
                    face_id, vtx_id, OpenMaya.MSpace.kWorld
                )
            except RuntimeError:
                continue
            if tan.length() >= 1e-6:
                tangent_sum += tan.normal()
        if tangent_sum.length() >= 1e-6:
            return tangent_sum.normal()  # type: ignore

    norm_unit: OpenMaya.MVector = normal.normal()
    for other_id in connected_verts:
        other_pos: OpenMaya.MVector = OpenMaya.MVector(
            mesh_fn.getPoint(other_id, OpenMaya.MSpace.kWorld)
        )
        edge_vec: OpenMaya.MVector = other_pos - pos
        if edge_vec.length() < 1e-6:
            continue
        if (norm_unit ^ edge_vec.normal()).length() >= 1e-4:
            return edge_vec.normal()  # type: ignore

    return OpenMaya.MVector(0.0, 1.0, 0.0)


def _sample_mesh_vertices(
    dag_path: OpenMaya.MDagPath,
    component: OpenMaya.MObject,
) -> list[_ComponentSample]:
    """Samples positions and normal/tangent frames for mesh vertices.

    Args:
        dag_path (OpenMaya.MDagPath): Mesh shape DAG path.
        component (OpenMaya.MObject): Mesh vertex component object.

    Returns:
        list[_ComponentSample]: Sampled vertex frames.
    """
    mesh_fn: OpenMaya.MFnMesh = OpenMaya.MFnMesh(dag_path)
    inv_world: OpenMaya.MMatrix = dag_path.inclusiveMatrixInverse()
    has_uvs: bool = mesh_fn.numUVs() > 0
    samples: list[_ComponentSample] = []

    it: OpenMaya.MItMeshVertex = OpenMaya.MItMeshVertex(dag_path, component)
    while not it.isDone():
        vtx_id: int = it.index()
        pos: OpenMaya.MVector = OpenMaya.MVector(
            it.position(OpenMaya.MSpace.kWorld)
        )
        normal_obj: OpenMaya.MVector = mesh_fn.getVertexNormal(
            vtx_id, False, OpenMaya.MSpace.kObject
        )
        normal: OpenMaya.MVector = _transform_normal(normal_obj, inv_world)
        if normal.length() < 1e-6:
            normal = OpenMaya.MVector(0.0, 1.0, 0.0)
        else:
            normal = normal.normal()

        tangent: OpenMaya.MVector = _mesh_vertex_tangent(
            mesh_fn,
            vtx_id,
            it.getConnectedFaces(),
            pos,
            normal,
            it.getConnectedVertices(),
            has_uvs,
        )
        samples.append(
            _ComponentSample(
                position=pos,
                aim_vec=normal,
                up_vec=tangent,
                is_surface=True,
            )
        )
        it.next()

    return samples


def _sample_mesh_edges(
    dag_path: OpenMaya.MDagPath,
    component: OpenMaya.MObject,
) -> list[_ComponentSample]:
    """Samples midpoints and normal/edge-tangent frames for mesh edges.

    Args:
        dag_path (OpenMaya.MDagPath): Mesh shape DAG path.
        component (OpenMaya.MObject): Mesh edge component object.

    Returns:
        list[_ComponentSample]: Sampled edge frames.
    """
    mesh_fn: OpenMaya.MFnMesh = OpenMaya.MFnMesh(dag_path)
    inv_world: OpenMaya.MMatrix = dag_path.inclusiveMatrixInverse()
    samples: list[_ComponentSample] = []

    it: OpenMaya.MItMeshEdge = OpenMaya.MItMeshEdge(dag_path, component)
    while not it.isDone():
        p0: OpenMaya.MVector = OpenMaya.MVector(
            it.point(0, OpenMaya.MSpace.kWorld)
        )
        p1: OpenMaya.MVector = OpenMaya.MVector(
            it.point(1, OpenMaya.MSpace.kWorld)
        )
        pos: OpenMaya.MVector = (p0 + p1) * 0.5
        tangent: OpenMaya.MVector = p1 - p0
        if tangent.length() < 1e-6:
            tangent = OpenMaya.MVector(0.0, 1.0, 0.0)
        else:
            tangent = tangent.normal()

        normal_sum: OpenMaya.MVector = OpenMaya.MVector(0.0, 0.0, 0.0)
        for face_id in it.getConnectedFaces():
            face_norm_obj: OpenMaya.MVector = mesh_fn.getPolygonNormal(
                face_id, OpenMaya.MSpace.kObject
            )
            face_norm: OpenMaya.MVector = _transform_normal(
                face_norm_obj, inv_world
            )
            if face_norm.length() >= 1e-6:
                normal_sum += face_norm.normal()

        if normal_sum.length() < 1e-6:
            normal_sum = OpenMaya.MVector(0.0, 1.0, 0.0)
        else:
            normal_sum = normal_sum.normal()

        samples.append(
            _ComponentSample(
                position=pos,
                aim_vec=normal_sum,
                up_vec=tangent,
                is_surface=True,
            )
        )
        it.next()

    return samples


def _sample_mesh_faces(
    dag_path: OpenMaya.MDagPath,
    component: OpenMaya.MObject,
) -> list[_ComponentSample]:
    """Samples centers and normal/tangent frames for mesh faces.

    Args:
        dag_path (OpenMaya.MDagPath): Mesh shape DAG path.
        component (OpenMaya.MObject): Mesh polygon component object.

    Returns:
        list[_ComponentSample]: Sampled face frames.
    """
    mesh_fn: OpenMaya.MFnMesh = OpenMaya.MFnMesh(dag_path)
    inv_world: OpenMaya.MMatrix = dag_path.inclusiveMatrixInverse()
    has_uvs: bool = mesh_fn.numUVs() > 0
    samples: list[_ComponentSample] = []

    it: OpenMaya.MItMeshPolygon = OpenMaya.MItMeshPolygon(dag_path, component)
    while not it.isDone():
        face_id: int = it.index()
        pos: OpenMaya.MVector = OpenMaya.MVector(
            it.center(OpenMaya.MSpace.kWorld)
        )
        normal_obj: OpenMaya.MVector = mesh_fn.getPolygonNormal(
            face_id, OpenMaya.MSpace.kObject
        )
        normal: OpenMaya.MVector = _transform_normal(normal_obj, inv_world)
        if normal.length() < 1e-6:
            normal = OpenMaya.MVector(0.0, 1.0, 0.0)
        else:
            normal = normal.normal()

        tangent: OpenMaya.MVector = OpenMaya.MVector(0.0, 0.0, 0.0)
        if has_uvs:
            for vtx_id in it.getVertices():
                try:
                    tan: OpenMaya.MVector = mesh_fn.getFaceVertexTangent(
                        face_id, vtx_id, OpenMaya.MSpace.kWorld
                    )
                except RuntimeError:
                    continue
                if tan.length() >= 1e-6:
                    tangent += tan.normal()

        if tangent.length() < 1e-6:
            pts: OpenMaya.MPointArray = it.getPoints(OpenMaya.MSpace.kWorld)
            pt_count: int = len(pts)
            for idx in range(pt_count):
                edge_vec: OpenMaya.MVector = OpenMaya.MVector(
                    pts[(idx + 1) % pt_count] - pts[idx]
                )
                if edge_vec.length() < 1e-6:
                    continue
                if (normal ^ edge_vec.normal()).length() >= 1e-4:
                    tangent = edge_vec.normal()
                    break
            else:
                tangent = OpenMaya.MVector(0.0, 1.0, 0.0)
        else:
            tangent = tangent.normal()

        samples.append(
            _ComponentSample(
                position=pos,
                aim_vec=normal,
                up_vec=tangent,
                is_surface=True,
            )
        )
        it.next()

    return samples


def _sample_curve_cvs(
    dag_path: OpenMaya.MDagPath,
    component: OpenMaya.MObject,
) -> list[_ComponentSample]:
    """Samples positions and tangent/normal frames for NURBS curve CVs.

    Args:
        dag_path (OpenMaya.MDagPath): NURBS curve shape DAG path.
        component (OpenMaya.MObject): Curve CV component object.

    Returns:
        list[_ComponentSample]: Sampled CV frames.
    """
    curve_fn: OpenMaya.MFnNurbsCurve = OpenMaya.MFnNurbsCurve(dag_path)
    samples: list[_ComponentSample] = []

    it: OpenMaya.MItCurveCV = OpenMaya.MItCurveCV(dag_path, component)
    while not it.isDone():
        pt: OpenMaya.MPoint = it.position(OpenMaya.MSpace.kWorld)
        _, param = curve_fn.closestPoint(pt, space=OpenMaya.MSpace.kWorld)
        tangent: OpenMaya.MVector = curve_fn.tangent(
            param, OpenMaya.MSpace.kWorld
        )
        if tangent.length() < 1e-6:
            tangent = OpenMaya.MVector(1.0, 0.0, 0.0)
        else:
            tangent = tangent.normal()

        normal: OpenMaya.MVector = _curve_normal(curve_fn, param)
        samples.append(
            _ComponentSample(
                position=OpenMaya.MVector(pt),
                aim_vec=tangent,
                up_vec=normal,
                is_surface=False,
            )
        )
        it.next()

    return samples


def _parse_range_midpoint(token: str) -> float:
    """Parses a numeric value or colon-delimited range into its midpoint.

    Args:
        token (str): Numeric string or range (e.g., "0.5" or "0.0:1.0").

    Returns:
        float: The parsed value or range midpoint.
    """
    if ":" in token:
        start_str, end_str = token.split(":", 1)
        return (float(start_str) + float(end_str)) * 0.5
    return float(token)


def _surface_span_ranges(
    knots: Any,
    domain: tuple[float, float],
) -> list[tuple[float, float]]:
    """Extracts non-zero-length parameter spans within a NURBS knot domain.

    Args:
        knots (Any): Knot sequence from knotsInU() or knotsInV().
        domain (tuple[float, float]): (min_param, max_param) knot domain.

    Returns:
        list[tuple[float, float]]: Ordered (start, end) parameter spans.
    """
    min_k, max_k = domain
    return [
        (float(k0), float(k1))
        for k0, k1 in pairwise(knots)
        if k1 - k0 > 1e-6 and k0 >= min_k - 1e-6 and k1 <= max_k + 1e-6
    ]


def _surface_frame_at_param(
    surface_fn: OpenMaya.MFnNurbsSurface,
    inv_world: OpenMaya.MMatrix,
    u: float,
    v: float,
    prefer_v_tangent: bool = False,
) -> tuple[OpenMaya.MVector, OpenMaya.MVector, OpenMaya.MVector]:
    """Evaluates world position, normal, and tangent on a NURBS surface.

    Args:
        surface_fn (OpenMaya.MFnNurbsSurface): Target NURBS surface function
            set.
        inv_world (OpenMaya.MMatrix): Inverse world matrix of the shape.
        u (float): U parameter value.
        v (float): V parameter value.
        prefer_v_tangent (bool, optional): If True, prefers the V tangent over
            the U tangent for the secondary axis. Defaults to False.

    Returns:
        tuple[OpenMaya.MVector, OpenMaya.MVector, OpenMaya.MVector]:
            (position, normal, tangent) vectors in world space.
    """
    pt: OpenMaya.MPoint = surface_fn.getPointAtParam(
        u, v, OpenMaya.MSpace.kWorld
    )
    pos: OpenMaya.MVector = OpenMaya.MVector(pt)

    tan_u: OpenMaya.MVector
    tan_v: OpenMaya.MVector
    try:
        tan_u, tan_v = surface_fn.tangents(u, v, OpenMaya.MSpace.kWorld)
    except RuntimeError:
        tan_u = OpenMaya.MVector(1.0, 0.0, 0.0)
        tan_v = OpenMaya.MVector(0.0, 0.0, 1.0)

    normal: OpenMaya.MVector = OpenMaya.MVector(0.0, 0.0, 0.0)
    try:
        normal_obj: OpenMaya.MVector = surface_fn.normal(
            u, v, OpenMaya.MSpace.kObject
        )
        normal = _transform_normal(normal_obj, inv_world)
    except RuntimeError:
        pass

    if normal.length() < 1e-6:
        cross_norm: OpenMaya.MVector = tan_u ^ tan_v
        normal = (
            cross_norm.normal()
            if cross_norm.length() >= 1e-6
            else OpenMaya.MVector(0.0, 1.0, 0.0)
        )
    else:
        normal = normal.normal()

    first_tan, second_tan = (
        (tan_v, tan_u) if prefer_v_tangent else (tan_u, tan_v)
    )
    if first_tan.length() >= 1e-6:
        tangent: OpenMaya.MVector = first_tan.normal()
    elif second_tan.length() >= 1e-6:
        tangent = second_tan.normal()
    else:
        tangent = OpenMaya.MVector(0.0, 1.0, 0.0)

    return pos, normal, tangent


def _sample_surface_cvs(
    dag_path: OpenMaya.MDagPath,
    component: OpenMaya.MObject,
) -> list[_ComponentSample]:
    """Samples positions and normal/tangent frames for NURBS surface CVs.

    Args:
        dag_path (OpenMaya.MDagPath): NURBS surface shape DAG path.
        component (OpenMaya.MObject): Surface CV component object.

    Returns:
        list[_ComponentSample]: Sampled CV frames.
    """
    surface_fn: OpenMaya.MFnNurbsSurface = OpenMaya.MFnNurbsSurface(dag_path)
    inv_world: OpenMaya.MMatrix = dag_path.inclusiveMatrixInverse()
    samples: list[_ComponentSample] = []

    it: OpenMaya.MItSurfaceCV = OpenMaya.MItSurfaceCV(dag_path, component)
    while not it.isDone():
        while not it.isRowDone():
            pt: OpenMaya.MPoint = it.position(OpenMaya.MSpace.kWorld)
            _, u, v = surface_fn.closestPoint(pt, space=OpenMaya.MSpace.kWorld)
            _, normal, tangent = _surface_frame_at_param(
                surface_fn, inv_world, u, v
            )
            samples.append(
                _ComponentSample(
                    position=OpenMaya.MVector(pt),
                    aim_vec=normal,
                    up_vec=tangent,
                    is_surface=True,
                )
            )
            it.next()
        it.nextRow()

    return samples


def _sample_param_component(item: str) -> _ComponentSample | None:
    """Samples parametric curve or NURBS surface components from a path string.

    Supports curve points (.u[]), edit points (.ep[]), surface points
    (.uv[][]), isoparms (.u[] / .v[]), and surface patches (.sf[][]).

    Args:
        item (str): Component path string (e.g., "nurbsPlane1.uv[0.5][0.5]").

    Returns:
        _ComponentSample | None: Sampled frame, or None if unsupported.
    """
    node_name, comp_part = item.split(".", 1)
    match: re.Match[str] | None = _PARAM_COMP_PATTERN.match(comp_part)
    if match is None:
        return None

    kind, arg1, arg2 = match.groups()
    dag_path: OpenMaya.MDagPath = dcc.node.to_dag_path(node_name)
    if dag_path.node().hasFn(OpenMaya.MFn.kTransform):
        try:
            dag_path.extendToShape()
        except RuntimeError:
            return None

    if dag_path.node().hasFn(OpenMaya.MFn.kNurbsCurve):
        curve_fn: OpenMaya.MFnNurbsCurve = OpenMaya.MFnNurbsCurve(dag_path)
        if kind == "u":
            param: float = _parse_range_midpoint(arg1)
            pt: OpenMaya.MPoint = curve_fn.getPointAtParam(
                param, OpenMaya.MSpace.kWorld
            )
            pos: OpenMaya.MVector = OpenMaya.MVector(pt)
        elif kind == "ep":
            coords: list[float] = cmds.pointPosition(item, world=True)
            pt = OpenMaya.MPoint(coords[0], coords[1], coords[2])
            _, param = curve_fn.closestPoint(pt, space=OpenMaya.MSpace.kWorld)
            pos = OpenMaya.MVector(pt)
        else:
            return None

        tangent: OpenMaya.MVector = curve_fn.tangent(
            param, OpenMaya.MSpace.kWorld
        )
        if tangent.length() < 1e-6:
            tangent = OpenMaya.MVector(1.0, 0.0, 0.0)
        else:
            tangent = tangent.normal()

        return _ComponentSample(
            position=pos,
            aim_vec=tangent,
            up_vec=_curve_normal(curve_fn, param),
            is_surface=False,
        )

    if dag_path.node().hasFn(OpenMaya.MFn.kNurbsSurface):
        surface_fn: OpenMaya.MFnNurbsSurface = OpenMaya.MFnNurbsSurface(
            dag_path
        )
        inv_world: OpenMaya.MMatrix = dag_path.inclusiveMatrixInverse()
        u_domain: tuple[float, float] = surface_fn.knotDomainInU
        v_domain: tuple[float, float] = surface_fn.knotDomainInV
        prefer_v: bool = False

        if kind == "uv" and arg2 is not None:
            u: float = _parse_range_midpoint(arg1)
            v: float = _parse_range_midpoint(arg2)
        elif kind == "u":
            u = _parse_range_midpoint(arg1)
            v = (
                _parse_range_midpoint(arg2)
                if arg2 is not None
                else (v_domain[0] + v_domain[1]) * 0.5
            )
            prefer_v = True
        elif kind == "v":
            v = _parse_range_midpoint(arg1)
            u = (
                _parse_range_midpoint(arg2)
                if arg2 is not None
                else (u_domain[0] + u_domain[1]) * 0.5
            )
        elif kind == "sf" and arg2 is not None:
            u_spans: list[tuple[float, float]] = _surface_span_ranges(
                surface_fn.knotsInU(), u_domain
            )
            v_spans: list[tuple[float, float]] = _surface_span_ranges(
                surface_fn.knotsInV(), v_domain
            )
            if not u_spans or not v_spans:
                return None
            u_idx: int = max(
                0, min(int(_parse_range_midpoint(arg1)), len(u_spans) - 1)
            )
            v_idx: int = max(
                0, min(int(_parse_range_midpoint(arg2)), len(v_spans) - 1)
            )
            u = (u_spans[u_idx][0] + u_spans[u_idx][1]) * 0.5
            v = (v_spans[v_idx][0] + v_spans[v_idx][1]) * 0.5
        else:
            return None

        pos, normal, tangent = _surface_frame_at_param(
            surface_fn, inv_world, u, v, prefer_v_tangent=prefer_v
        )
        return _ComponentSample(
            position=pos,
            aim_vec=normal,
            up_vec=tangent,
            is_surface=True,
        )

    return None


def _collect_component_samples(
    targets: list[str],
) -> list[_ComponentSample]:
    """Collects world-space position and orientation samples from targets.

    Supports polygon vertices, edges, faces, NURBS curve CVs/EPs/curve points,
    NURBS surface CVs/surface points/isoparms/patches, and transform nodes.

    Args:
        targets (list[str]): Component or object path strings.

    Returns:
        list[_ComponentSample]: Sampled frames for all supported targets.
    """
    samples: list[_ComponentSample] = []
    param_items: list[str] = []
    sel_list: OpenMaya.MSelectionList = OpenMaya.MSelectionList()

    for item in targets:
        if "." in item and _PARAM_COMP_PATTERN.match(item.split(".", 1)[1]):
            param_items.append(item)
        else:
            try:
                sel_list.add(item)
            except RuntimeError:
                continue

    for idx in range(sel_list.length()):
        try:
            dag_path, component = sel_list.getComponent(idx)
        except TypeError:
            continue

        if component.isNull():
            if not dag_path.node().hasFn(OpenMaya.MFn.kTransform):
                continue
            world_mat: OpenMaya.MMatrix = dag_path.inclusiveMatrix()
            rot_mat: OpenMaya.MMatrix = _rotation_matrix(world_mat)
            samples.append(
                _ComponentSample(
                    position=OpenMaya.MVector(
                        world_mat[12], world_mat[13], world_mat[14]
                    ),
                    aim_vec=_matrix_axis(rot_mat, AXIS_X),
                    up_vec=_matrix_axis(rot_mat, AXIS_Y),
                    is_surface=False,
                )
            )
            continue

        if dag_path.node().hasFn(OpenMaya.MFn.kTransform):
            try:
                dag_path.extendToShape()
            except RuntimeError:
                continue

        api_type: int = component.apiType()
        if api_type == OpenMaya.MFn.kMeshVertComponent:
            samples.extend(_sample_mesh_vertices(dag_path, component))
        elif api_type == OpenMaya.MFn.kMeshEdgeComponent:
            samples.extend(_sample_mesh_edges(dag_path, component))
        elif api_type == OpenMaya.MFn.kMeshPolygonComponent:
            samples.extend(_sample_mesh_faces(dag_path, component))
        elif api_type == OpenMaya.MFn.kCurveCVComponent:
            samples.extend(_sample_curve_cvs(dag_path, component))
        elif api_type == OpenMaya.MFn.kSurfaceCVComponent:
            samples.extend(_sample_surface_cvs(dag_path, component))

    for item in param_items:
        sample: _ComponentSample | None = _sample_param_component(item)
        if sample is not None:
            samples.append(sample)

    return samples


def _resolve_center_orientation(
    samples: list[_ComponentSample],
) -> OpenMaya.MMatrix:
    """Computes a representative world rotation matrix for grouped samples.

    For planar closed mesh loops (such as limb rings where radial normals lie
    in the loop plane), aligns the primary axis to the loop plane normal via
    PCA. Otherwise averages the sampled aim and up directions.

    Args:
        samples (list[_ComponentSample]): Non-empty list of component samples.

    Returns:
        OpenMaya.MMatrix: World-space orthonormal rotation matrix.
    """
    if len(samples) == 1:
        return _build_aim_matrix(samples[0].aim_vec, samples[0].up_vec)

    aim_avg: OpenMaya.MVector = OpenMaya.MVector(0.0, 0.0, 0.0)
    up_avg: OpenMaya.MVector = OpenMaya.MVector(0.0, 0.0, 0.0)
    for sample in samples:
        if sample.aim_vec.length() >= 1e-6:
            aim_avg += sample.aim_vec.normal()
        if sample.up_vec.length() >= 1e-6:
            up_avg += sample.up_vec.normal()

    count_f: float = float(len(samples))
    aim_avg /= count_f
    up_avg /= count_f

    if len(samples) >= 3:
        eigen_pairs: list[tuple[float, OpenMaya.MVector]] = _pca_frame(
            [sample.position for sample in samples]
        )
        l0, v0 = eigen_pairs[0]
        l1, v1 = eigen_pairs[1]
        l2, v2 = eigen_pairs[2]

        is_planar: bool = l1 > 1e-6 and l2 < l1 * 0.25
        if all(sample.is_surface for sample in samples) and is_planar:
            mean_axial: float = (
                sum(
                    abs(sample.aim_vec.normal() * v2)  # type: ignore
                    for sample in samples
                )
                / count_f
            )
            if mean_axial < 0.35:
                return _build_aim_matrix(
                    _canonicalize_vector(v2),
                    _canonicalize_vector(v0),
                )

        if aim_avg.length() < 1e-4:
            if is_planar:
                return _build_aim_matrix(
                    _canonicalize_vector(v2),
                    _canonicalize_vector(v0),
                )
            if l0 > 1e-6:
                return _build_aim_matrix(
                    _canonicalize_vector(v0),
                    _canonicalize_vector(v1),
                )
            return OpenMaya.MMatrix()

        if up_avg.length() < 1e-4 and l0 > 1e-6:
            up_avg = _canonicalize_vector(v0)

    if aim_avg.length() < 1e-4:
        return OpenMaya.MMatrix()

    if up_avg.length() < 1e-4:
        up_avg = OpenMaya.MVector(0.0, 1.0, 0.0)

    return _build_aim_matrix(aim_avg, up_avg)


def create_joints_from_selection(
    targets: list[str],
    each: bool = False,
    align: bool = True,
) -> list[str]:
    """Creates joints at selected components or transforms.

    Args:
        targets (list[str]): Component or transform DAG paths.
        each (bool, optional): If True, creates one joint per target item;
            if False, creates a single joint at the centroid. Defaults to False.
        align (bool, optional): If True, orients joints to match the target
            component or loop frame; if False, uses world orientation.
            Defaults to True.

    Returns:
        list[str]: Names of the newly created joints.
    """
    samples: list[_ComponentSample] = _collect_component_samples(targets)
    if not samples:
        return []

    placements: list[tuple[OpenMaya.MVector, OpenMaya.MMatrix | None]] = []
    if each:
        for sample in samples:
            rot_mat: OpenMaya.MMatrix | None = (
                _build_aim_matrix(sample.aim_vec, sample.up_vec)
                if align
                else None
            )
            placements.append((sample.position, rot_mat))
    else:
        center: OpenMaya.MVector = OpenMaya.MVector(0.0, 0.0, 0.0)
        for sample in samples:
            center += sample.position
        center /= float(len(samples))

        rot_mat = _resolve_center_orientation(samples) if align else None
        placements.append((center, rot_mat))

    # Clear selection so newly created joints are not auto-parented
    cmds.select(clear=True)
    created: list[str] = []
    for pos, rot_mat in placements:
        joint: str = cmds.createNode("joint", skipSelect=True)
        cmds.setAttr(f"{joint}.t", pos.x, pos.y, pos.z)
        if rot_mat is not None:
            _apply_world_rotation_to_orient(joint, rot_mat)
        created.append(joint)

    return created


def set_display_local_axis(joints: list[str], visible: bool) -> None:
    """Sets displayLocalAxis visibility on the given joints.

    Args:
        joints (list[str]): Target joint names or DAG paths.
        visible (bool): True to enable local rotation axis display, False to
            disable it.
    """
    for joint in joints:
        safe_set_attr(f"{joint}.displayLocalAxis", visible)


def divide_joints(
    start_node: str,
    end_node: str,
    divisions: int = 2,
    parallel: bool = False,
    primary_axis: int = AXIS_X,
    secondary_axis: int = AXIS_Y,
) -> list[str]:
    """Creates evenly spaced joints between start and end nodes.

    If end_node is a direct child of a joint start_node, inserts intermediate
    joints between them (either chained with end_node re-parented, or placed
    in parallel under start_node). Otherwise, creates a new set of joints
    spanning from start_node to end_node (inclusive) under the world root.

    Args:
        start_node (str): Start node name or DAG path.
        end_node (str): End node name or DAG path.
        divisions (int, optional): Number of equal segments (minimum 2).
            Defaults to 2.
        parallel (bool, optional): If True, places created joints as siblings
            instead of chaining them. Defaults to False.
        primary_axis (int, optional): Primary aim axis index.
            Defaults to AXIS_X.
        secondary_axis (int, optional): Secondary up axis index.
            Defaults to AXIS_Y.

    Returns:
        list[str]: Full DAG paths of the newly created joints.
    """
    if divisions < 2:
        return []

    start_path: str = cmds.ls(start_node, long=True)[0]
    end_path: str = cmds.ls(end_node, long=True)[0]
    if start_path == end_path:
        return []

    start_pos: OpenMaya.MVector = _world_position(start_path)
    end_pos: OpenMaya.MVector = _world_position(end_path)
    span_vec: OpenMaya.MVector = end_pos - start_pos
    if span_vec.length() < 1e-6:
        return []

    start_world_rot: OpenMaya.MMatrix = _rotation_matrix(
        dcc.node.to_dag_path(start_path).inclusiveMatrix()
    )
    start_primary: OpenMaya.MVector = _matrix_axis(
        start_world_rot, primary_axis
    )
    start_secondary: OpenMaya.MVector = _matrix_axis(
        start_world_rot, secondary_axis
    )

    if start_primary * span_vec.normal() >= 1.0 - 1e-5:
        target_world_rot: OpenMaya.MMatrix = start_world_rot
    else:
        target_world_rot = _build_aim_matrix(
            span_vec, start_secondary, primary_axis, secondary_axis
        )

    is_start_joint: bool = cmds.nodeType(start_path) == "joint"
    radius: float | None = (
        float(cmds.getAttr(f"{start_path}.radius")) if is_start_joint else None
    )

    end_parents: list[str] = (
        cmds.listRelatives(end_path, parent=True, fullPath=True) or []
    )
    is_direct_child: bool = bool(
        is_start_joint and end_parents and end_parents[0] == start_path
    )

    end_uuid: str = cmds.ls(end_path, uuid=True)[0]
    step_indices: range = (
        range(1, divisions) if is_direct_child else range(divisions + 1)
    )
    base_parent: str | None = start_path if is_direct_child else None

    cmds.select(clear=True)
    created_uuids: list[str] = []
    prev_parent: str | None = base_parent

    for step in step_indices:
        ratio: float = float(step) / float(divisions)
        pos: OpenMaya.MVector = start_pos + (span_vec * ratio)
        parent_node: str | None = base_parent if parallel else prev_parent

        if parent_node is not None:
            joint: str = cmds.createNode(
                "joint", parent=parent_node, skipSelect=True
            )
        else:
            joint = cmds.createNode("joint", skipSelect=True)

        joint_long: str = cmds.ls(joint, long=True)[0]
        _apply_world_position(joint_long, pos)
        _apply_world_rotation_to_orient(joint_long, target_world_rot)
        if radius is not None:
            cmds.setAttr(f"{joint_long}.radius", radius)

        created_uuids.append(cmds.ls(joint_long, uuid=True)[0])
        if not parallel:
            prev_parent = joint_long

    if is_direct_child and not parallel and prev_parent is not None:
        resolved_end: list[str] = cmds.ls(end_uuid, long=True) or []
        if resolved_end:
            with _unlocked_attributes([resolved_end[0]]):
                cmds.parent(resolved_end[0], prev_parent)

    result: list[str] = []
    for uuid in created_uuids:
        resolved: list[str] = cmds.ls(uuid, long=True) or []
        if resolved:
            result.append(resolved[0])

    return result


def _resolve_nurbs_curves(nodes: list[str]) -> list[str]:
    """Resolves unique non-intermediate NURBS curve shape paths from nodes.

    Args:
        nodes (list[str]): Selected node names or DAG paths.

    Returns:
        list[str]: Unique full DAG paths of NURBS curve shapes.
    """
    curves: list[str] = []
    seen: set[str] = set()

    for node in cmds.ls(*nodes, long=True) or []:
        if cmds.nodeType(node) == "nurbsCurve":
            if (
                not cmds.getAttr(f"{node}.intermediateObject")
                and node not in seen
            ):
                seen.add(node)
                curves.append(node)
            continue

        shapes: list[str] = (
            cmds.listRelatives(
                node,
                shapes=True,
                noIntermediate=True,
                fullPath=True,
                type="nurbsCurve",
            )
            or []
        )
        for shape in shapes:
            if shape not in seen:
                seen.add(shape)
                curves.append(shape)

    return curves


def _initial_curve_up_vector(
    curve_fn: OpenMaya.MFnNurbsCurve,
    params: list[float],
    aim_vec: OpenMaya.MVector,
) -> OpenMaya.MVector:
    """Finds a stable initial up vector for orienting a curve joint chain.

    Prefers the first non-collinear curve normal along the sampled parameters,
    falling back to world Y (or world X if nearly vertical).

    Args:
        curve_fn (OpenMaya.MFnNurbsCurve): Target NURBS curve function set.
        params (list[float]): Sampled parameter values along the curve.
        aim_vec (OpenMaya.MVector): Unit aim direction of the first segment.

    Returns:
        OpenMaya.MVector: World-space reference up vector.
    """
    for param in params:
        try:
            normal: OpenMaya.MVector = curve_fn.normal(
                param, OpenMaya.MSpace.kWorld
            )
        except RuntimeError:
            continue
        if (
            normal.length() >= 1e-6
            and (aim_vec ^ normal.normal()).length() >= 1e-3
        ):
            return normal.normal()  # type: ignore

    world_y: OpenMaya.MVector = OpenMaya.MVector(0.0, 1.0, 0.0)
    if (aim_vec ^ world_y).length() >= 1e-3:
        return world_y

    return OpenMaya.MVector(1.0, 0.0, 0.0)


def _sample_arc_length(
    eval_point: Callable[[float], OpenMaya.MVector],
    t_min: float,
    t_max: float,
    divisions: int,
) -> tuple[list[OpenMaya.MVector], list[float]]:
    """Samples evenly spaced world positions along a 1D parametric path.

    Uses a dense world-space polyline lookup table so spacing remains uniform
    even when the source transform has non-uniform scale or shear.

    Args:
        eval_point (Callable[[float], OpenMaya.MVector]): Callback returning a
            world-space position for a parameter value.
        t_min (float): Start parameter value.
        t_max (float): End parameter value.
        divisions (int): Number of equal arc-length segments (minimum 1).

    Returns:
        tuple[list[OpenMaya.MVector], list[float]]: Tuple of (world positions,
            sampled parameters) of length divisions + 1.
    """
    span: float = t_max - t_min
    if abs(span) <= 1e-6 or divisions < 1:
        return [], []

    lut_steps: int = max(divisions * 16, 256)
    lut_params: list[float] = [
        t_min + (span * (float(i) / float(lut_steps)))
        for i in range(lut_steps + 1)
    ]
    lut_points: list[OpenMaya.MVector] = [eval_point(t) for t in lut_params]

    cum_lengths: list[float] = [0.0]
    for prev_pt, next_pt in pairwise(lut_points):
        cum_lengths.append(cum_lengths[-1] + (next_pt - prev_pt).length())

    total_length: float = cum_lengths[-1]
    if total_length <= 1e-6:
        return [], []

    positions: list[OpenMaya.MVector] = [lut_points[0]]
    params: list[float] = [t_min]
    seg_idx: int = 0

    for step in range(1, divisions):
        target_len: float = total_length * (float(step) / float(divisions))
        while seg_idx < lut_steps - 1 and cum_lengths[seg_idx + 1] < target_len:
            seg_idx += 1

        seg_start: float = cum_lengths[seg_idx]
        seg_len: float = cum_lengths[seg_idx + 1] - seg_start
        ratio: float = (
            (target_len - seg_start) / seg_len if seg_len > 1e-9 else 0.0
        )
        t: float = lut_params[seg_idx] + (
            (lut_params[seg_idx + 1] - lut_params[seg_idx]) * ratio
        )
        positions.append(eval_point(t))
        params.append(t)

    positions.append(lut_points[-1])
    params.append(t_max)
    return positions, params


def _build_joint_chain(
    positions: list[OpenMaya.MVector],
    rotations: list[OpenMaya.MMatrix],
) -> list[str]:
    """Creates a parented joint chain from world positions and rotations.

    The leaf joint inherits its parent's orientation with zeroed jointOrient.

    Args:
        positions (list[OpenMaya.MVector]): Ordered world-space positions.
        rotations (list[OpenMaya.MMatrix]): World-space rotation matrices for
            non-leaf joints.

    Returns:
        list[str]: Full DAG paths of the created joint chain from root to leaf.
    """
    cmds.select(clear=True)
    created_uuids: list[str] = []
    prev_parent: str | None = None

    for idx, pos in enumerate(positions):
        if prev_parent is not None:
            joint: str = cmds.createNode(
                "joint", parent=prev_parent, skipSelect=True
            )
        else:
            joint = cmds.createNode("joint", skipSelect=True)

        joint_long: str = cmds.ls(joint, long=True)[0]
        _apply_world_position(joint_long, pos)

        if idx < len(rotations):
            _apply_world_rotation_to_orient(joint_long, rotations[idx])
        else:
            cmds.setAttr(f"{joint_long}.r", 0.0, 0.0, 0.0)
            cmds.setAttr(f"{joint_long}.ra", 0.0, 0.0, 0.0)
            cmds.setAttr(f"{joint_long}.jo", 0.0, 0.0, 0.0)

        created_uuids.append(cmds.ls(joint_long, uuid=True)[0])
        prev_parent = joint_long

    result: list[str] = []
    for uuid in created_uuids:
        resolved: list[str] = cmds.ls(uuid, long=True) or []
        if resolved:
            result.append(resolved[0])

    return result


def _parse_isoparm(
    item: str,
) -> tuple[OpenMaya.MDagPath, bool, float, float, float] | None:
    """Parses a NURBS surface isoparm component string.

    Args:
        item (str): Component path string (e.g., "nurbsPlane1.u[0.5]").

    Returns:
        tuple[OpenMaya.MDagPath, bool, float, float, float] | None: Tuple of
            (surface_dag_path, is_u_fixed, fixed_param, range_start,
            range_end), or None if item is not a valid NURBS surface isoparm.
    """
    if "." not in item:
        return None

    node_name, comp_part = item.split(".", 1)
    match: re.Match[str] | None = _ISOPARM_PATTERN.match(comp_part)
    if match is None:
        return None

    try:
        dag_path: OpenMaya.MDagPath = dcc.node.to_dag_path(node_name)
    except RuntimeError:
        return None

    if dag_path.node().hasFn(OpenMaya.MFn.kTransform):
        try:
            dag_path.extendToShape()
        except RuntimeError:
            return None

    if not dag_path.node().hasFn(OpenMaya.MFn.kNurbsSurface):
        return None

    kind, arg1, arg2 = match.groups()
    surface_fn: OpenMaya.MFnNurbsSurface = OpenMaya.MFnNurbsSurface(dag_path)
    is_u_fixed: bool = kind == "u"
    fixed_domain: tuple[float, float] = (
        surface_fn.knotDomainInU if is_u_fixed else surface_fn.knotDomainInV
    )
    var_domain: tuple[float, float] = (
        surface_fn.knotDomainInV if is_u_fixed else surface_fn.knotDomainInU
    )

    fixed_param: float = max(
        fixed_domain[0],
        min(_parse_range_midpoint(arg1), fixed_domain[1]),
    )

    if arg2 in (None, "*"):
        range_start, range_end = var_domain
    elif ":" in arg2:
        start_str, end_str = arg2.split(":", 1)
        range_start = max(var_domain[0], min(float(start_str), var_domain[1]))
        range_end = max(var_domain[0], min(float(end_str), var_domain[1]))
    else:
        return None

    if abs(range_end - range_start) <= 1e-6:
        return None

    return dag_path, is_u_fixed, fixed_param, range_start, range_end


def create_joints_from_curve(
    curve: str,
    divisions: int = 4,
    primary_axis: int = AXIS_X,
    secondary_axis: int = AXIS_Y,
) -> list[str]:
    """Creates an evenly spaced joint chain along a NURBS curve.

    Uses world-space arc-length sampling and parallel transport so joints
    maintain uniform spacing and twist-free orientation even across S-curves.
    The leaf joint inherits its parent's orientation.

    Args:
        curve (str): NURBS curve transform or shape DAG path.
        divisions (int, optional): Number of equal segments along the curve
            (minimum 1). Defaults to 4.
        primary_axis (int, optional): Primary aim axis index.
            Defaults to AXIS_X.
        secondary_axis (int, optional): Secondary up axis index.
            Defaults to AXIS_Y.

    Returns:
        list[str]: Full DAG paths of the created joint chain from root to leaf.
    """
    if divisions < 1:
        return []

    dag_path: OpenMaya.MDagPath = dcc.node.to_dag_path(curve)
    if dag_path.node().hasFn(OpenMaya.MFn.kTransform):
        try:
            dag_path.extendToShape()
        except RuntimeError:
            return []

    if not dag_path.node().hasFn(OpenMaya.MFn.kNurbsCurve):
        return []

    curve_fn: OpenMaya.MFnNurbsCurve = OpenMaya.MFnNurbsCurve(dag_path)
    u_min, u_max = curve_fn.knotDomain
    positions, params = _sample_arc_length(
        lambda u: OpenMaya.MVector(
            curve_fn.getPointAtParam(u, OpenMaya.MSpace.kWorld)
        ),
        u_min,
        u_max,
        divisions,
    )
    if len(positions) < 2:
        return []

    rotations: list[OpenMaya.MMatrix] = []
    prev_aim: OpenMaya.MVector | None = None
    prev_up: OpenMaya.MVector | None = None

    for prev_pos, next_pos in pairwise(positions):
        seg_vec: OpenMaya.MVector = next_pos - prev_pos
        if seg_vec.length() < 1e-6:
            rotations.append(rotations[-1] if rotations else OpenMaya.MMatrix())
            continue

        curr_aim: OpenMaya.MVector = seg_vec.normal()
        if prev_aim is None or prev_up is None:
            curr_up: OpenMaya.MVector = _initial_curve_up_vector(
                curve_fn, params, curr_aim
            )
        else:
            transport: OpenMaya.MQuaternion = prev_aim.rotateTo(curr_aim)
            curr_up = prev_up.rotateBy(transport)

        rot_mat: OpenMaya.MMatrix = _build_aim_matrix(
            curr_aim, curr_up, primary_axis, secondary_axis
        )
        rotations.append(rot_mat)
        prev_aim = curr_aim
        prev_up = _matrix_axis(rot_mat, secondary_axis)

    return _build_joint_chain(positions, rotations)


def create_joints_from_isoparm(
    isoparm: str,
    divisions: int = 4,
    primary_axis: int = AXIS_X,
    secondary_axis: int = AXIS_Y,
) -> list[str]:
    """Creates an evenly spaced joint chain along a NURBS surface isoparm.

    Uses world-space arc-length sampling and aligns each joint's secondary axis
    to the surface normal, falling back to parallel transport where normals
    are degenerate or collinear.

    Args:
        isoparm (str): NURBS surface isoparm component path
            (e.g., "nurbsPlane1.u[0.5]").
        divisions (int, optional): Number of equal segments along the isoparm
            (minimum 1). Defaults to 4.
        primary_axis (int, optional): Primary aim axis index.
            Defaults to AXIS_X.
        secondary_axis (int, optional): Secondary up axis index.
            Defaults to AXIS_Y.

    Returns:
        list[str]: Full DAG paths of the created joint chain from root to leaf.
    """
    if divisions < 1:
        return []

    parsed = _parse_isoparm(isoparm)
    if parsed is None:
        return []

    dag_path, is_u_fixed, fixed_param, range_start, range_end = parsed
    surface_fn: OpenMaya.MFnNurbsSurface = OpenMaya.MFnNurbsSurface(dag_path)
    inv_world: OpenMaya.MMatrix = dag_path.inclusiveMatrixInverse()

    def _eval_point(t: float) -> OpenMaya.MVector:
        u, v = (fixed_param, t) if is_u_fixed else (t, fixed_param)
        return OpenMaya.MVector(
            surface_fn.getPointAtParam(u, v, OpenMaya.MSpace.kWorld)
        )

    positions, params = _sample_arc_length(
        _eval_point, range_start, range_end, divisions
    )
    if len(positions) < 2:
        return []

    rotations: list[OpenMaya.MMatrix] = []
    prev_aim: OpenMaya.MVector | None = None
    prev_up: OpenMaya.MVector | None = None

    for idx, (prev_pos, next_pos) in enumerate(pairwise(positions)):
        seg_vec: OpenMaya.MVector = next_pos - prev_pos
        if seg_vec.length() < 1e-6:
            rotations.append(rotations[-1] if rotations else OpenMaya.MMatrix())
            continue

        curr_aim: OpenMaya.MVector = seg_vec.normal()
        mid_t: float = (params[idx] + params[idx + 1]) * 0.5
        u, v = (fixed_param, mid_t) if is_u_fixed else (mid_t, fixed_param)
        _, surf_normal, _ = _surface_frame_at_param(surface_fn, inv_world, u, v)

        if (curr_aim ^ surf_normal).length() >= 1e-3:
            curr_up: OpenMaya.MVector = surf_normal
        elif prev_aim is not None and prev_up is not None:
            transport: OpenMaya.MQuaternion = prev_aim.rotateTo(curr_aim)
            curr_up = prev_up.rotateBy(transport)
        else:
            world_y: OpenMaya.MVector = OpenMaya.MVector(0.0, 1.0, 0.0)
            curr_up = (
                world_y
                if (curr_aim ^ world_y).length() >= 1e-3
                else OpenMaya.MVector(1.0, 0.0, 0.0)
            )

        rot_mat: OpenMaya.MMatrix = _build_aim_matrix(
            curr_aim, curr_up, primary_axis, secondary_axis
        )
        rotations.append(rot_mat)
        prev_aim = curr_aim
        prev_up = _matrix_axis(rot_mat, secondary_axis)

    return _build_joint_chain(positions, rotations)


def _filter_root_nodes(nodes: list[str]) -> list[str]:
    """Filters out nodes that are descendants of another node in the list.

    Args:
        nodes (list[str]): Full DAG paths to filter.

    Returns:
        list[str]: Top-most unique DAG paths preserving input order.
    """
    full_paths: list[str] = cmds.ls(*nodes, long=True) or []
    path_set: set[str] = set(full_paths)
    roots: list[str] = []
    seen: set[str] = set()

    for path in full_paths:
        if path in seen:
            continue
        seen.add(path)

        parts: list[str] = path.split("|")
        has_selected_ancestor: bool = any(
            "|".join(parts[:idx]) in path_set for idx in range(2, len(parts))
        )
        if not has_selected_ancestor:
            roots.append(path)

    return roots


def _transport_up_vector(
    prev_aim: OpenMaya.MVector,
    prev_up: OpenMaya.MVector,
    curr_aim: OpenMaya.MVector,
) -> OpenMaya.MVector:
    """Transports an up vector smoothly from prev_aim to curr_aim.

    Uses minimal-rotation quaternion transport, keeping prev_up unchanged when
    the two aim vectors are nearly opposite to avoid arbitrary 180-degree
    flipping.

    Args:
        prev_aim (OpenMaya.MVector): Previous unit primary axis vector.
        prev_up (OpenMaya.MVector): Previous unit secondary axis vector.
        curr_aim (OpenMaya.MVector): Target unit primary axis vector.

    Returns:
        OpenMaya.MVector: Transported reference up vector.
    """
    dot: float = float(prev_aim * curr_aim)  # type: ignore
    if dot < -1.0 + 1e-5:
        return prev_up

    transport: OpenMaya.MQuaternion = prev_aim.rotateTo(curr_aim)
    return prev_up.rotateBy(transport)  # type: ignore


def _unify_joint_hierarchy(
    joint_uuid: str,
    prev_aim: OpenMaya.MVector | None,
    prev_up: OpenMaya.MVector | None,
    primary_axis: int,
    secondary_axis: int,
) -> None:
    """Recursively aligns primary and secondary axes down a joint hierarchy.

    Args:
        joint_uuid (str): UUID of the current joint node.
        prev_aim (OpenMaya.MVector | None): Parent's unit primary axis vector,
            or None for the chain root.
        prev_up (OpenMaya.MVector | None): Parent's unit secondary axis vector,
            or None for the chain root.
        primary_axis (int): Primary aim axis index.
        secondary_axis (int): Secondary up axis index.
    """
    resolved: list[str] = cmds.ls(joint_uuid, long=True) or []
    if not resolved:
        return

    joint: str = resolved[0]
    child_joints: list[str] = (
        cmds.listRelatives(joint, children=True, fullPath=True, type="joint")
        or []
    )
    if not child_joints:
        if prev_aim is not None:
            set_same_as_parent([joint])
        return

    child_uuids: list[str] = [
        cmds.ls(child, uuid=True)[0] for child in child_joints
    ]

    curr_world_rot: OpenMaya.MMatrix = _rotation_matrix(
        dcc.node.to_dag_path(joint).inclusiveMatrix()
    )
    aim_vec: OpenMaya.MVector = _world_position(
        child_joints[0]
    ) - _world_position(joint)

    if aim_vec.length() >= 1e-6:
        curr_aim: OpenMaya.MVector = aim_vec.normal()
        if prev_aim is None or prev_up is None:
            curr_up: OpenMaya.MVector = _matrix_axis(
                curr_world_rot, secondary_axis
            )
        else:
            curr_up = _transport_up_vector(prev_aim, prev_up, curr_aim)

        target_world_rot: OpenMaya.MMatrix = _build_aim_matrix(
            curr_aim, curr_up, primary_axis, secondary_axis
        )
        with _unparented_children(joint), _unlocked_attributes([joint]):
            _apply_world_rotation_to_orient(joint, target_world_rot)

        next_aim: OpenMaya.MVector = _matrix_axis(
            target_world_rot, primary_axis
        )
        next_up: OpenMaya.MVector = _matrix_axis(
            target_world_rot, secondary_axis
        )
    else:
        next_aim = (
            prev_aim
            if prev_aim is not None
            else _matrix_axis(curr_world_rot, primary_axis)
        )
        next_up = (
            prev_up
            if prev_up is not None
            else _matrix_axis(curr_world_rot, secondary_axis)
        )

    for child_uuid in child_uuids:
        _unify_joint_hierarchy(
            child_uuid,
            next_aim,
            next_up,
            primary_axis,
            secondary_axis,
        )


def unify_joint_chain_orient(
    joints: list[str],
    primary_axis: int = AXIS_X,
    secondary_axis: int = AXIS_Y,
) -> None:
    """Unifies primary and secondary axis orientations down joint chains.

    Starts from each selected root joint's current secondary axis, aims each
    joint toward its first child joint, and propagates the secondary axis
    recursively via parallel transport. Leaf joints are aligned to their
    parent.

    Args:
        joints (list[str]): Root joint names or DAG paths.
        primary_axis (int, optional): Primary aim axis index.
            Defaults to AXIS_X.
        secondary_axis (int, optional): Secondary up axis index.
            Defaults to AXIS_Y.
    """
    roots: list[str] = _filter_root_nodes(joints)
    root_uuids: list[str] = [
        cmds.ls(root, uuid=True)[0] for root in roots if cmds.objExists(root)
    ]
    for root_uuid in root_uuids:
        _unify_joint_hierarchy(
            root_uuid,
            None,
            None,
            primary_axis,
            secondary_axis,
        )


def set_joint_radius(joints: list[str], radius: float) -> None:
    """Sets the display radius attribute on the given joints.

    Args:
        joints (list[str]): Target joint names or DAG paths.
        radius (float): Display radius value to assign.
    """
    for joint in joints:
        safe_set_attr(f"{joint}.radius", radius)


def _resolve_chain_from_selection(joints: list[str]) -> list[str]:
    """Resolves a single ordered joint chain from two or more selected joints.

    Args:
        joints (list[str]): Selected joint names or DAG paths.

    Returns:
        list[str]: Ordered full DAG paths from start joint to end joint, or an
            empty list if the selection does not belong to a single chain.
    """
    unique_paths: list[str] = list(
        dict.fromkeys(cmds.ls(*joints, long=True) or [])
    )
    if len(unique_paths) < 2:
        return []

    if len(unique_paths) == 2:
        chain: list[str] = _find_joint_chain(unique_paths[0], unique_paths[1])
        if not chain:
            chain = _find_joint_chain(unique_paths[1], unique_paths[0])
        return chain

    sorted_paths: list[str] = sorted(
        unique_paths, key=lambda path: path.count("|")
    )
    chain = _find_joint_chain(sorted_paths[0], sorted_paths[-1])
    if not chain:
        return []

    chain_set: set[str] = set(chain)
    if not all(path in chain_set for path in unique_paths):
        return []

    return chain


def _plane_normal_from_axis(
    span_vec: OpenMaya.MVector,
    ref_axis: OpenMaya.MVector,
    fallback_axis: OpenMaya.MVector,
) -> OpenMaya.MVector:
    """Computes a unit plane normal perpendicular to span_vec near ref_axis.

    Orthogonalizes ref_axis against span_vec so the resulting plane contains
    both the start and end positions while matching ref_axis as closely as
    possible.

    Args:
        span_vec (OpenMaya.MVector): Vector from start joint to end joint.
        ref_axis (OpenMaya.MVector): Preferred plane normal direction.
        fallback_axis (OpenMaya.MVector): Secondary fallback direction if
            ref_axis is collinear with span_vec.

    Returns:
        OpenMaya.MVector: Unit normal vector of the plane.
    """
    if span_vec.length() < 1e-6:
        return (
            ref_axis.normal()
            if ref_axis.length() >= 1e-6
            else OpenMaya.MVector(0.0, 1.0, 0.0)
        )

    span_dir: OpenMaya.MVector = span_vec.normal()
    for candidate in (
        ref_axis,
        fallback_axis,
        OpenMaya.MVector(0.0, 1.0, 0.0),
        OpenMaya.MVector(1.0, 0.0, 0.0),
    ):
        if candidate.length() < 1e-6:
            continue
        unit: OpenMaya.MVector = candidate.normal()
        proj: OpenMaya.MVector = unit - (
            span_dir * float(unit * span_dir)  # type: ignore
        )
        if proj.length() >= 1e-6:
            return proj.normal()  # type: ignore

    return OpenMaya.MVector(0.0, 1.0, 0.0)


def planarize_joint_chain(
    joints: list[str],
    primary_axis: int = AXIS_X,
    hinge_axis: int = AXIS_Y,
    orient: bool = True,
) -> bool:
    """Projects intermediate joints onto a plane defined by the start joint.

    Builds a plane containing the start and end joints whose normal aligns as
    closely as possible to the start joint's hinge axis (AXIS_Y for XZ plane,
    AXIS_Z for XY plane). Intermediate joints are moved by the shortest
    distance onto this plane, and all joints in the chain are optionally
    oriented with their primary axis aimed at their child and their hinge axis
    aligned to the plane normal.

    Args:
        joints (list[str]): Start and end joints, or three or more joints
            belonging to a single hierarchy.
        primary_axis (int, optional): Primary aim axis index.
            Defaults to AXIS_X.
        hinge_axis (int, optional): Axis index used as the plane normal and
            hinge rotation axis. Defaults to AXIS_Y.
        orient (bool, optional): Whether to orient joints along the plane.
            Defaults to True.

    Returns:
        bool: True if the chain was planarized, False if no valid chain of at
            least three joints could be resolved.

    Raises:
        ValueError: If primary_axis and hinge_axis are identical.
    """
    if primary_axis == hinge_axis:
        raise ValueError("primary_axis and hinge_axis must be different.")

    chain: list[str] = _resolve_chain_from_selection(joints)
    if len(chain) < 3:
        return False

    positions: list[OpenMaya.MVector] = [_world_position(jnt) for jnt in chain]
    start_world_rot: OpenMaya.MMatrix = _rotation_matrix(
        dcc.node.to_dag_path(chain[0]).inclusiveMatrix()
    )
    other_axis: int = 3 - primary_axis - hinge_axis
    start_hinge: OpenMaya.MVector = _matrix_axis(start_world_rot, hinge_axis)
    start_other: OpenMaya.MVector = _matrix_axis(start_world_rot, other_axis)

    origin: OpenMaya.MVector = positions[0]
    span_vec: OpenMaya.MVector = positions[-1] - origin
    plane_normal: OpenMaya.MVector = _plane_normal_from_axis(
        span_vec, start_hinge, start_other
    )

    projected_positions: list[OpenMaya.MVector] = [positions[0]]
    for pos in positions[1:-1]:
        offset: float = float((pos - origin) * plane_normal)  # type: ignore
        projected_positions.append(pos - (plane_normal * offset))
    projected_positions.append(positions[-1])

    chain_uuids: list[str] = [cmds.ls(jnt, uuid=True)[0] for jnt in chain]

    for jnt_uuid, target_pos in zip(
        chain_uuids[1:-1], projected_positions[1:-1], strict=True
    ):
        resolved: list[str] = cmds.ls(jnt_uuid, long=True) or []
        if not resolved:
            continue
        joint: str = resolved[0]
        with _unparented_children(joint), _unlocked_attributes([joint]):
            _apply_world_position(joint, target_pos)

    if orient:
        for idx, jnt_uuid in enumerate(chain_uuids[:-1]):
            resolved = cmds.ls(jnt_uuid, long=True) or []
            if not resolved:
                continue
            joint = resolved[0]
            seg_vec: OpenMaya.MVector = (
                projected_positions[idx + 1] - projected_positions[idx]
            )
            if seg_vec.length() < 1e-6:
                continue

            target_world_rot: OpenMaya.MMatrix = _build_aim_matrix(
                seg_vec,
                plane_normal,
                primary_axis=primary_axis,
                secondary_axis=hinge_axis,
            )
            with _unparented_children(joint), _unlocked_attributes([joint]):
                _apply_world_rotation_to_orient(joint, target_world_rot)

        end_resolved: list[str] = cmds.ls(chain_uuids[-1], long=True) or []
        if end_resolved:
            end_jnt: str = end_resolved[0]
            child_joints: list[str] = (
                cmds.listRelatives(
                    end_jnt, children=True, fullPath=True, type="joint"
                )
                or []
            )
            if not child_joints:
                set_same_as_parent([end_jnt])

    return True


def set_segment_scale_compensate(
    joints: list[str],
    enabled: bool = False,
) -> None:
    """Sets segmentScaleCompensate and ensures parent scale connections.

    Args:
        joints (list[str]): Target joint names or DAG paths.
        enabled (bool, optional): True to enable segmentScaleCompensate, False
            to disable it. Defaults to False.
    """
    for joint in joints:
        safe_set_attr(f"{joint}.ssc", enabled)

        parents: list[str] = (
            cmds.listRelatives(joint, parent=True, fullPath=True) or []
        )
        if not parents:
            continue

        src_plug: str = f"{parents[0]}.s"
        dst_plug: str = f"{joint}.is"
        if cmds.objExists(src_plug) and not cmds.isConnected(
            src_plug, dst_plug
        ):
            cmds.connectAttr(src_plug, dst_plug, force=True)


def set_joint_draw_style(joints: list[str], draw_style: int) -> None:
    """Sets the drawStyle attribute on the given joints.

    Args:
        joints (list[str]): Target joint names or DAG paths.
        draw_style (int): Draw style enum index (0: Bone,
            1: Multi-child as Box, 2: None, 3: Joint).

    Raises:
        ValueError: If draw_style is not a valid drawStyle enum index.
    """
    if not 0 <= draw_style < len(DRAW_STYLES):
        raise ValueError(f"Invalid drawStyle index: {draw_style}")

    for joint in joints:
        safe_set_attr(f"{joint}.drawStyle", draw_style)


def main(unique_id: str = "") -> None:
    """Initializes and displays the main application window.

    Args:
        unique_id (str, optional): A unique identifier for restoring
            window states. Defaults to "".
    """
    window: MainWindow = MainWindow(unique_id=unique_id)
    window.show()
