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
"""Provides tools to edit, transfer, mirror, and export/import skin weights."""

from __future__ import annotations

import json
import os
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from maya import cmds, mel
from maya.api import OpenMaya

from amaterasu.base import dcc, framework, utils, widgets
from amaterasu.base.qt import QtCore, QtWidgets

__product__: str = "Skin Weight Editor"
__version__: str = "1.50"
_logger: utils.Logger = utils.get_logger(__product__)

ICON_SIZE: QtCore.QSize = QtCore.QSize(24, 24)
MIRROR_MODES: tuple[str, str, str] = ("XY", "YZ", "XZ")
SOFT_SELECT_MODES: tuple[str, str] = ("Replace", "Add")


class Settings(framework.ToolSettings):
    """Settings for the Skin Weight Editor tool.

    Attributes:
        window_geo (framework.Variant[str]): The saved window geometry.
        current_tab (framework.Variant[int]): The index of the active tab.
        transfer_method (framework.Variant[int]): The skin weight transfer
            method (0: Default, 1: Proximity).
        threshold (framework.Variant[float]): The distance threshold used
            for proximity-based masked transfer.
        across (framework.Variant[int]): The mirror plane index
            (0: XY, 1: YZ, 2: XZ).
        direction (framework.Variant[bool]): Whether mirroring runs from
            positive to negative space.
        round_decimals (framework.Variant[int]): Number of decimal places
            used when rounding skin weights.
        from_skin_cluster (framework.Variant[bool]): Whether to read the
            maximum influence limit from each skinCluster.
        max_influences (framework.Variant[int]): Maximum number of influences
            allowed per vertex when clamping weights.
        soft_select_mode (framework.Variant[int]): Soft selection weight
            assignment mode (0: Replace, 1: Add).
        soft_select_weight (framework.Variant[float]): Weight multiplier for
            soft selection assignment.
    """

    window_geo: framework.Variant[str] = framework.Variant("")
    current_tab: framework.Variant[int] = framework.Variant(0)
    transfer_method: framework.Variant[int] = framework.Variant(0)
    threshold: framework.Variant[float] = framework.Variant(0.1)
    across: framework.Variant[int] = framework.Variant(1)
    direction: framework.Variant[bool] = framework.Variant(True)
    round_decimals: framework.Variant[int] = framework.Variant(3)
    from_skin_cluster: framework.Variant[bool] = framework.Variant(False)
    max_influences: framework.Variant[int] = framework.Variant(4)
    soft_select_mode: framework.Variant[int] = framework.Variant(0)
    soft_select_weight: framework.Variant[float] = framework.Variant(1.0)


class TransferSkinWeightWidget(QtWidgets.QWidget):
    """Widget for transferring skin weights between skinned meshes.

    Attributes:
        apply_requested (QtCore.Signal): Emitted when the transfer button is
            clicked.
        preview_requested (QtCore.Signal): Emitted when the select target
            vertices button is clicked.
    """

    apply_requested: QtCore.Signal = QtCore.Signal()
    preview_requested: QtCore.Signal = QtCore.Signal()

    def __init__(
        self,
        parent: QtWidgets.QWidget | None = None,
        flag: QtCore.Qt.WindowType = QtCore.Qt.WindowType.Widget,
    ) -> None:
        """Initializes the transfer skin weight widget.

        Args:
            parent (QtWidgets.QWidget | None, optional): The parent widget.
                Defaults to None.
            flag (QtCore.Qt.WindowType, optional): The Qt window flags.
                Defaults to Widget.
        """
        super().__init__(parent, flag)

        main_layout: QtWidgets.QVBoxLayout = QtWidgets.QVBoxLayout(self)
        main_layout.setContentsMargins(0, 0, 0, 0)

        self.__form_layout: widgets.FormLayout = widgets.FormLayout(self)
        self.__form_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.addLayout(self.__form_layout)

        self.__method: QtWidgets.QComboBox = QtWidgets.QComboBox(self)
        self.__method.addItem("Default")
        self.__method.addItem("Proximity")
        self.__method.currentIndexChanged.connect(self.set_valid_options)
        self.__form_layout.addRow(widgets.FormLabel("Method"), self.__method)

        self.__source: widgets.NodePicker = widgets.NodePicker(
            self, multi_select=False
        )
        self.__form_layout.addRow(widgets.FormLabel("Source"), self.__source)

        self.__destination: widgets.NodePicker = widgets.NodePicker(
            self, multi_select=True
        )
        self.__destination.set_placeholder_text(
            "Target mesh(es) or components (selection if empty)"
        )
        self.__form_layout.addRow(
            widgets.FormLabel("Destination"), self.__destination
        )

        self.__threshold: QtWidgets.QDoubleSpinBox = QtWidgets.QDoubleSpinBox(
            self
        )
        self.__threshold.setRange(0.0, 1000.0)
        self.__threshold.setDecimals(3)
        self.__threshold.setSingleStep(0.05)
        self.__form_layout.addRow(
            widgets.FormLabel("Threshold"), self.__threshold
        )
        self.__threshold_idx: int = self.__form_layout.row_id()

        button_layout: QtWidgets.QHBoxLayout = QtWidgets.QHBoxLayout()
        main_layout.addLayout(button_layout)

        transfer_button: QtWidgets.QPushButton = QtWidgets.QPushButton(
            "Transfer Skin Weights", self
        )
        transfer_button.clicked.connect(self.apply_requested.emit)
        button_layout.addWidget(transfer_button)

        self.__preview_button: widgets.IconButton = widgets.IconButton(self)
        self.__preview_button.set_icon("a_select.png")
        self.__preview_button.setIconSize(ICON_SIZE)
        self.__preview_button.setToolTip("Select Target Vertices")
        self.__preview_button.clicked.connect(self.preview_requested.emit)
        button_layout.addWidget(self.__preview_button)

    def method(self) -> int:
        """Returns the currently selected transfer method index.

        Returns:
            int: The selected transfer method index (0: Default, 1: Proximity).
        """
        return self.__method.currentIndex()

    def set_method(self, value: int) -> None:
        """Sets the transfer method index and updates option states.

        Args:
            value (int): The transfer method index to select.
        """
        self.__method.setCurrentIndex(value)
        self.set_valid_options()

    def sources(self) -> list[str]:
        """Returns the registered source node names.

        Returns:
            list[str]: Source node names.
        """
        return self.__source.text_as_list()

    def destinations(self) -> list[str]:
        """Returns the registered destination node or component names.

        Returns:
            list[str]: Destination node or component names.
        """
        return self.__destination.text_as_list()

    def threshold(self) -> float:
        """Returns the current proximity distance threshold.

        Returns:
            float: The distance threshold value.
        """
        return self.__threshold.value()

    def set_threshold(self, value: float) -> None:
        """Sets the proximity distance threshold value.

        Args:
            value (float): The distance threshold value to set.
        """
        self.__threshold.setValue(value)

    def set_valid_options(self) -> None:
        """Synchronizes option states based on the selected transfer method."""
        is_proximity: bool = self.__method.currentIndex() == 1
        self.__source.set_multi_select(is_proximity)
        self.__source.set_placeholder_text(
            "Source mesh(es) (selection if empty)"
            if is_proximity
            else "Single source mesh (selection if empty)"
        )
        self.__form_layout.set_row_enabled(self.__threshold_idx, is_proximity)
        self.__preview_button.setEnabled(is_proximity)


class MirrorSkinWeightWidget(QtWidgets.QWidget):
    """Widget for mirroring skin weights across a plane.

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
        """Initializes the mirror skin weight widget.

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
        self.__across.addItems(MIRROR_MODES)
        form_layout.addRow(widgets.FormLabel("Across"), self.__across)

        self.__direction: QtWidgets.QCheckBox = QtWidgets.QCheckBox(
            "Positive to negative", self
        )
        form_layout.addRow("", self.__direction)

        button: QtWidgets.QPushButton = QtWidgets.QPushButton(
            "Mirror Skin Weights", self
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

    def direction(self) -> bool:
        """Returns whether mirroring runs from positive to negative.

        Returns:
            bool: True if mirroring from positive to negative, else False.
        """
        return self.__direction.isChecked()

    def set_direction(self, value: bool) -> None:
        """Sets the mirror direction checkbox state.

        Args:
            value (bool): True to mirror from positive to negative.
        """
        self.__direction.setChecked(value)


class RoundSkinWeightWidget(QtWidgets.QWidget):
    """Widget for rounding skin weights to a specified decimal precision.

    Attributes:
        apply_requested (QtCore.Signal): Emitted when the round button is
            clicked.
    """

    apply_requested: QtCore.Signal = QtCore.Signal()

    def __init__(
        self,
        parent: QtWidgets.QWidget | None = None,
        flag: QtCore.Qt.WindowType = QtCore.Qt.WindowType.Widget,
    ) -> None:
        """Initializes the round skin weight widget.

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

        self.__decimals: QtWidgets.QSpinBox = QtWidgets.QSpinBox(self)
        self.__decimals.setRange(0, 6)
        self.__decimals.setMinimumWidth(50)
        form_layout.addRow(widgets.FormLabel("Decimals"), self.__decimals)

        button: QtWidgets.QPushButton = QtWidgets.QPushButton(
            "Round Skin Weights", self
        )
        button.clicked.connect(self.apply_requested.emit)
        main_layout.addWidget(button)

    def decimals(self) -> int:
        """Returns the number of decimal places for rounding.

        Returns:
            int: The number of decimal places.
        """
        return self.__decimals.value()

    def set_decimals(self, value: int) -> None:
        """Sets the number of decimal places for rounding.

        Args:
            value (int): The number of decimal places to set.
        """
        self.__decimals.setValue(value)


class ReplaceInfluenceWidget(QtWidgets.QWidget):
    """Widget for replacing or merging skin weights between influences.

    Attributes:
        apply_requested (QtCore.Signal): Emitted when the replace button is
            clicked.
    """

    apply_requested: QtCore.Signal = QtCore.Signal()

    def __init__(
        self,
        parent: QtWidgets.QWidget | None = None,
        flag: QtCore.Qt.WindowType = QtCore.Qt.WindowType.Widget,
    ) -> None:
        """Initializes the replace influence widget.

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

        self.__sources: widgets.NodePicker = widgets.NodePicker(
            self, multi_select=True
        )
        form_layout.addRow(widgets.FormLabel("Source"), self.__sources)

        self.__destinations: widgets.NodePicker = widgets.NodePicker(
            self, multi_select=True
        )
        form_layout.addRow(
            widgets.FormLabel("Destination"), self.__destinations
        )

        button: QtWidgets.QPushButton = QtWidgets.QPushButton(
            "Replace Influences", self
        )
        button.clicked.connect(self.apply_requested.emit)
        main_layout.addWidget(button)

    def sources(self) -> list[str]:
        """Returns the registered source influence node names.

        Returns:
            list[str]: Source influence node names.
        """
        return self.__sources.text_as_list()

    def destinations(self) -> list[str]:
        """Returns the registered destination influence node names.

        Returns:
            list[str]: Destination influence node names.
        """
        return self.__destinations.text_as_list()


class LimitMaxInfluencesWidget(QtWidgets.QWidget):
    """Widget for clamping skin weights to a maximum number of influences.

    Attributes:
        apply_requested (QtCore.Signal): Emitted when the limit button is
            clicked.
        preview_requested (QtCore.Signal): Emitted when the select exceeding
            vertices button is clicked.
    """

    apply_requested: QtCore.Signal = QtCore.Signal()
    preview_requested: QtCore.Signal = QtCore.Signal()

    def __init__(
        self,
        parent: QtWidgets.QWidget | None = None,
        flag: QtCore.Qt.WindowType = QtCore.Qt.WindowType.Widget,
    ) -> None:
        """Initializes the limit max influences widget.

        Args:
            parent (QtWidgets.QWidget | None, optional): The parent widget.
                Defaults to None.
            flag (QtCore.Qt.WindowType, optional): The Qt window flags.
                Defaults to Widget.
        """
        super().__init__(parent, flag)

        main_layout: QtWidgets.QVBoxLayout = QtWidgets.QVBoxLayout(self)
        main_layout.setContentsMargins(0, 0, 0, 0)

        self.__form_layout: widgets.FormLayout = widgets.FormLayout(self)
        self.__form_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.addLayout(self.__form_layout)

        self.__max_influences: QtWidgets.QSpinBox = QtWidgets.QSpinBox(self)
        self.__max_influences.setRange(1, 32)
        self.__max_influences.setMinimumWidth(50)
        self.__form_layout.addRow(
            widgets.FormLabel("Max Influences"), self.__max_influences
        )
        self.__max_influences_idx: int = self.__form_layout.row_id()

        self.__from_skin_cluster: QtWidgets.QCheckBox = QtWidgets.QCheckBox(
            "From skinCluster", self
        )
        self.__from_skin_cluster.toggled.connect(self.set_valid_options)
        self.__form_layout.addRow("", self.__from_skin_cluster)

        button_layout: QtWidgets.QHBoxLayout = QtWidgets.QHBoxLayout()
        main_layout.addLayout(button_layout)

        limit_button: QtWidgets.QPushButton = QtWidgets.QPushButton(
            "Limit Max Influences", self
        )
        limit_button.clicked.connect(self.apply_requested.emit)
        button_layout.addWidget(limit_button)

        preview_button: widgets.IconButton = widgets.IconButton(self)
        preview_button.set_icon("a_select.png")
        preview_button.setIconSize(ICON_SIZE)
        preview_button.setToolTip("Select Vertices Exceeding Max Influences")
        preview_button.clicked.connect(self.preview_requested.emit)
        button_layout.addWidget(preview_button)

    def max_influences(self) -> int:
        """Returns the maximum allowed number of influences per point.

        Returns:
            int: The maximum influence count.
        """
        return self.__max_influences.value()

    def set_max_influences(self, value: int) -> None:
        """Sets the maximum allowed number of influences per point.

        Args:
            value (int): The maximum influence count to set.
        """
        self.__max_influences.setValue(value)

    def from_skin_cluster(self) -> bool:
        """Returns whether the limit is read from each skinCluster.

        Returns:
            bool: True to use each skinCluster's maxInfluences setting.
        """
        return self.__from_skin_cluster.isChecked()

    def set_from_skin_cluster(self, value: bool) -> None:
        """Sets whether the limit is read from each skinCluster.

        Args:
            value (bool): True to use each skinCluster's maxInfluences setting.
        """
        self.__from_skin_cluster.setChecked(value)
        self.set_valid_options()

    def set_valid_options(self) -> None:
        """Synchronizes option states based on the From skinCluster checkbox."""
        self.__form_layout.set_row_enabled(
            self.__max_influences_idx,
            not self.__from_skin_cluster.isChecked(),
        )


class SoftSelectionWeightWidget(QtWidgets.QWidget):
    """Widget for assigning skin weights from Maya's soft selection falloff.

    Attributes:
        apply_requested (QtCore.Signal): Emitted when the assign button is
            clicked.
    """

    apply_requested: QtCore.Signal = QtCore.Signal()

    def __init__(
        self,
        parent: QtWidgets.QWidget | None = None,
        flag: QtCore.Qt.WindowType = QtCore.Qt.WindowType.Widget,
    ) -> None:
        """Initializes the soft selection weight widget.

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

        self.__mode: QtWidgets.QComboBox = QtWidgets.QComboBox(self)
        self.__mode.addItems(SOFT_SELECT_MODES)
        form_layout.addRow(widgets.FormLabel("Mode"), self.__mode)

        self.__influence: widgets.NodePicker = widgets.NodePicker(
            self, multi_select=False
        )
        self.__influence.set_placeholder_text("Target influence joint")
        form_layout.addRow(widgets.FormLabel("Influence"), self.__influence)

        self.__weight: QtWidgets.QDoubleSpinBox = QtWidgets.QDoubleSpinBox(self)
        self.__weight.setRange(0.0, 1.0)
        self.__weight.setDecimals(3)
        self.__weight.setSingleStep(0.1)
        self.__weight.setMinimumWidth(60)
        form_layout.addRow(widgets.FormLabel("Weight"), self.__weight)

        button: QtWidgets.QPushButton = QtWidgets.QPushButton(
            "Assign Soft Selection Weights", self
        )
        button.clicked.connect(self.apply_requested.emit)
        main_layout.addWidget(button)

    def influence(self) -> str:
        """Returns the registered target influence node name.

        Returns:
            str: The target influence node name, or an empty string.
        """
        return self.__influence.text().strip()

    def mode(self) -> int:
        """Returns the selected assignment mode index.

        Returns:
            int: The mode index (0: Replace, 1: Add).
        """
        return self.__mode.currentIndex()

    def set_mode(self, value: int) -> None:
        """Sets the assignment mode index.

        Args:
            value (int): The mode index to select (0: Replace, 1: Add).
        """
        self.__mode.setCurrentIndex(value)

    def weight(self) -> float:
        """Returns the weight multiplier value.

        Returns:
            float: The weight multiplier (0.0 to 1.0).
        """
        return self.__weight.value()

    def set_weight(self, value: float) -> None:
        """Sets the weight multiplier value.

        Args:
            value (float): The weight multiplier to set.
        """
        self.__weight.setValue(value)


class UtilitiesWidget(QtWidgets.QWidget):
    """Widget providing quick-access skin weight editing utility buttons."""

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

        # Row 1: Paint and influence utilities
        row_1: QtWidgets.QHBoxLayout = QtWidgets.QHBoxLayout()
        layout.addLayout(row_1)
        self._add_icon_button(
            row_1,
            "a_paint.png",
            "Paint Skin Weights Tool",
            self.paint_skin_weights_tool,
        )
        self._add_icon_button(
            row_1,
            "a_select_influences.png",
            "Select Bound Influences",
            self.select_bound_influences,
        )
        self._add_icon_button(
            row_1,
            "a_lock_weight.png",
            "Lock Influences (Selected joints/skins, or all if none selected)",
            self.lock_influences,
        )
        self._add_icon_button(
            row_1,
            "a_unlock_weight.png",
            "Unlock Influences (Selected joints/skins, or all if none selected)",
            self.unlock_influences,
        )
        self._add_icon_button(
            row_1,
            "a_invert_lock_weight.png",
            "Invert Influence Locks "
            "(Selected joints/skins, or all if none selected)",
            self.invert_influences_lock,
        )
        self._add_icon_button(
            row_1,
            "a_add_influence.png",
            "Add Influence / Right-click to open options.",
            self.add_influence,
            self.open_add_influence_options,
        )
        self._add_icon_button(
            row_1,
            "a_remove_influence.png",
            "Remove Influence",
            self.remove_influence,
        )
        self._add_icon_button(
            row_1,
            "a_hammer.png",
            "Hammer Skin Weights",
            self.hammer_skin_weights,
        )
        self._add_icon_button(
            row_1,
            "a_prune_small_weights.png",
            "Prune Small Weights / Right-click to open options.",
            self.prune_small_weights,
            self.open_prune_small_weights_options,
        )
        self._add_icon_button(
            row_1,
            "a_remove_unused_influences.png",
            "Remove Unused Influences",
            self.remove_unused_influences,
        )
        row_1.addStretch(True)

        # Row 2: Copy/paste, pose, I/O, and editor utilities
        row_2: QtWidgets.QHBoxLayout = QtWidgets.QHBoxLayout()
        layout.addLayout(row_2)
        self._add_icon_button(
            row_2,
            "a_copy.png",
            "Copy Vertex Weights",
            self.copy_vertex_weights,
        )
        self._add_icon_button(
            row_2,
            "a_paste.png",
            "Paste Vertex Weights",
            self.paste_vertex_weights,
        )
        self._add_icon_button(
            row_2,
            "a_average_weight.png",
            "Average Vertex Weights",
            self.average_vertex_weights,
        )
        self._add_icon_button(
            row_2,
            "a_bind_pose.png",
            "Go to Bind Pose",
            self.go_to_bind_pose,
        )
        self._add_icon_button(
            row_2,
            "a_import.png",
            "Import Skin Weights",
            self.import_weights_dialog,
        )
        self._add_icon_button(
            row_2,
            "a_batch_import.png",
            "Batch Import Skin Weights",
            self.batch_import_weights_dialog,
        )
        self._add_icon_button(
            row_2,
            "a_export.png",
            "Export Skin Weights",
            self.export_weights_dialog,
        )
        self._add_icon_button(
            row_2,
            "a_batch_export.png",
            "Batch Export Skin Weights",
            self.batch_export_weights_dialog,
        )
        self._add_icon_button(
            row_2,
            "a_component_editor.png",
            "Component Editor",
            self.open_component_editor,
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

    def paint_skin_weights_tool(self) -> None:
        """Opens the Paint Skin Weights Tool options."""
        mel.eval("ArtPaintSkinWeightsToolOptions;")

    @dcc.undo
    def select_bound_influences(self) -> None:
        """Selects influences bound to the currently selected objects."""
        selection: list[str] = cmds.ls(selection=True, type="transform")
        if not selection:
            _logger.error("Select at least one skinned object.")
            return

        select_bound_influences(selection)

    @dcc.undo
    def lock_influences(self) -> None:
        """Locks influence weights for selected targets or all scene joints."""
        selection: list[str] = cmds.ls(selection=True)
        set_influences_locked(True, selection or None)

    @dcc.undo
    def unlock_influences(self) -> None:
        """Unlocks influence weights for selected targets or all joints."""
        selection: list[str] = cmds.ls(selection=True)
        set_influences_locked(False, selection or None)

    @dcc.undo
    def invert_influences_lock(self) -> None:
        """Inverts influence weight locks for selected targets or all joints."""
        selection: list[str] = cmds.ls(selection=True)
        invert_influences_lock(selection or None)

    @dcc.undo
    def add_influence(self) -> None:
        """Adds selected influences to the selected skinCluster."""
        mel.eval("AddInfluence;")

    def open_add_influence_options(self) -> None:
        """Opens the Add Influence options window."""
        mel.eval("AddInfluenceOptions;")

    @dcc.undo
    def remove_influence(self) -> None:
        """Removes selected influences from the selected skinCluster."""
        mel.eval("RemoveInfluence;")

    @dcc.undo
    def hammer_skin_weights(self) -> None:
        """Applies Weight Hammer to selected components."""
        mel.eval("WeightHammer;")

    @dcc.undo
    def prune_small_weights(self) -> None:
        """Prunes small skin weights on selected objects or components."""
        mel.eval("PruneSmallWeights;")

    def open_prune_small_weights_options(self) -> None:
        """Opens the Prune Small Weights options window."""
        mel.eval("PruneSmallWeightsOptions;")

    def remove_unused_influences(self) -> None:
        """Removes unused influences from selected skinned transforms."""
        selection: list[str] = cmds.ls(selection=True, exactType="transform")
        if not selection:
            _logger.error("No skinned objects are selected.")
            return

        result: QtWidgets.QMessageBox.StandardButton = (
            QtWidgets.QMessageBox.warning(
                self,
                __product__,
                "This action cannot be undone.",
                QtWidgets.QMessageBox.StandardButton.Ok
                | QtWidgets.QMessageBox.StandardButton.Cancel,
            )
        )
        if result != QtWidgets.QMessageBox.StandardButton.Ok:
            return

        remove_unused_influences(selection)

    @dcc.undo
    def copy_vertex_weights(self) -> None:
        """Copies skin weights from the selected vertex."""
        mel.eval("artAttrSkinWeightCopy;")

    @dcc.undo
    def paste_vertex_weights(self) -> None:
        """Pastes copied skin weights onto the selected vertices."""
        mel.eval("artAttrSkinWeightPaste;")

    @dcc.undo
    def average_vertex_weights(self) -> None:
        """Averages skin weights across the selected components or objects."""
        selection: list[str] = cmds.ls(selection=True, flatten=True)
        if not selection:
            _logger.error(
                "Select at least two vertices or a skinned object to average."
            )
            return

        average_skin_weights(selection)

    @dcc.undo
    def go_to_bind_pose(self) -> None:
        """Restores the bind pose for selected joints or skinned objects."""
        selection: list[str] = cmds.ls(selection=True)
        if not selection:
            _logger.error("Select joints or skinned objects to restore pose.")
            return

        go_to_bind_pose(selection)

    @dcc.undo
    def import_weights_dialog(self) -> None:
        """Prompts for a file and imports skin weights to the selected node."""
        selection: list[str] = cmds.ls(selection=True, type="transform")
        if not selection:
            _logger.error("Select an object to import skin weights.")
            return

        filename, _ = QtWidgets.QFileDialog.getOpenFileName(
            self,
            "Import Skin Weights",
            import_export_dir(),
            "swd (*.swd)",
        )
        if not filename:
            return

        if import_skin_weights(selection[0], filename):
            _logger.info("Done.")

    @dcc.undo
    def batch_import_weights_dialog(self) -> None:
        """Prompts for a folder and batch imports weights to selected nodes."""
        selection: list[str] = cmds.ls(selection=True, type="transform")
        if not selection:
            _logger.error("Select at least one object to import skin weights.")
            return

        dirname: str = QtWidgets.QFileDialog.getExistingDirectory(
            self,
            "Batch Import Skin Weights",
            import_export_dir(),
        )
        if not dirname:
            return

        for node in selection:
            safe_name: str = _sanitize_filename(node)
            filename: str = os.path.join(dirname, f"{safe_name}.swd")
            if not os.path.exists(filename):
                _logger.warning("Could not find weight data: %s", node)
                continue

            import_skin_weights(node, filename)

        _logger.info("Done.")

    def export_weights_dialog(self) -> None:
        """Prompts for a file and exports skin weights from the selected node."""
        selection: list[str] = cmds.ls(selection=True, type="transform")
        if not selection:
            _logger.error("Select an object to export skin weights.")
            return

        filename, _ = QtWidgets.QFileDialog.getSaveFileName(
            self,
            "Export Skin Weights",
            import_export_dir(),
            "swd (*.swd)",
        )
        if not filename:
            return

        if export_skin_weights(selection[0], filename):
            _logger.info("Done.")

    def batch_export_weights_dialog(self) -> None:
        """Prompts for a folder and batch exports weights for selected nodes."""
        selection: list[str] = cmds.ls(selection=True, type="transform")
        if not selection:
            _logger.error("Select at least one object to export skin weights.")
            return

        dirname: str = QtWidgets.QFileDialog.getExistingDirectory(
            self,
            "Batch Export Skin Weights",
            import_export_dir(),
        )
        if not dirname:
            return

        for node in selection:
            safe_name: str = _sanitize_filename(node)
            filename: str = os.path.join(dirname, f"{safe_name}.swd")
            export_skin_weights(node, filename)

        _logger.info("Done.")

    def open_component_editor(self) -> None:
        """Opens the Maya Component Editor."""
        mel.eval("ComponentEditor;")


class MainWindow(framework.ToolWindow[Settings]):
    """Main window for the Skin Weight Editor tool."""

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
        self.__transfer_weight: TransferSkinWeightWidget
        self.__mirror_skin_weight: MirrorSkinWeightWidget
        self.__round_skin_weight: RoundSkinWeightWidget
        self.__limit_max_influences: LimitMaxInfluencesWidget
        self.__replace_influence: ReplaceInfluenceWidget
        self.__soft_selection_weight: SoftSelectionWeightWidget

    def _create_tab_page(
        self, *tab_widgets: QtWidgets.QWidget
    ) -> QtWidgets.QWidget:
        """Creates a tab page containing widgets separated by horizontal lines.

        Args:
            *tab_widgets (QtWidgets.QWidget): Child widgets to stack vertically.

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

        self.__transfer_weight = TransferSkinWeightWidget(parent)
        self.__transfer_weight.apply_requested.connect(self.apply_transfer)
        self.__transfer_weight.preview_requested.connect(
            self.preview_transfer_targets
        )

        self.__mirror_skin_weight = MirrorSkinWeightWidget(parent)
        self.__mirror_skin_weight.apply_requested.connect(self.apply_mirror)

        self.__soft_selection_weight = SoftSelectionWeightWidget(parent)
        self.__soft_selection_weight.apply_requested.connect(
            self.apply_soft_selection_weights
        )

        self.__replace_influence = ReplaceInfluenceWidget(parent)
        self.__replace_influence.apply_requested.connect(
            self.apply_replace_influences
        )

        self.__limit_max_influences = LimitMaxInfluencesWidget(parent)
        self.__limit_max_influences.apply_requested.connect(
            self.apply_limit_max_influences
        )
        self.__limit_max_influences.preview_requested.connect(
            self.preview_exceeding_influences
        )

        self.__round_skin_weight = RoundSkinWeightWidget(parent)
        self.__round_skin_weight.apply_requested.connect(self.apply_round)

        self.__tab_widget.addTab(
            self._create_tab_page(
                self.__transfer_weight,
                self.__mirror_skin_weight,
            ),
            "Transfer",
        )
        self.__tab_widget.addTab(
            self._create_tab_page(
                self.__soft_selection_weight,
                self.__replace_influence,
            ),
            "Influence",
        )
        self.__tab_widget.addTab(
            self._create_tab_page(
                self.__limit_max_influences,
                self.__round_skin_weight,
            ),
            "Cleanup",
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
        settings.transfer_method.bind(
            setter=self.__transfer_weight.set_method,
            getter=self.__transfer_weight.method,
        )
        settings.threshold.bind(
            setter=self.__transfer_weight.set_threshold,
            getter=self.__transfer_weight.threshold,
        )
        settings.across.bind(
            setter=self.__mirror_skin_weight.set_across,
            getter=self.__mirror_skin_weight.across,
        )
        settings.direction.bind(
            setter=self.__mirror_skin_weight.set_direction,
            getter=self.__mirror_skin_weight.direction,
        )
        settings.round_decimals.bind(
            setter=self.__round_skin_weight.set_decimals,
            getter=self.__round_skin_weight.decimals,
        )
        settings.max_influences.bind(
            setter=self.__limit_max_influences.set_max_influences,
            getter=self.__limit_max_influences.max_influences,
        )
        settings.from_skin_cluster.bind(
            setter=self.__limit_max_influences.set_from_skin_cluster,
            getter=self.__limit_max_influences.from_skin_cluster,
        )
        settings.soft_select_mode.bind(
            setter=self.__soft_selection_weight.set_mode,
            getter=self.__soft_selection_weight.mode,
        )
        settings.soft_select_weight.bind(
            setter=self.__soft_selection_weight.set_weight,
            getter=self.__soft_selection_weight.weight,
        )
        self.__transfer_weight.set_valid_options()
        self.__limit_max_influences.set_valid_options()

    def _resolve_transfer_targets(
        self, is_proximity: bool
    ) -> tuple[list[str], list[str]]:
        """Resolves source and destination targets from UI pickers or selection.

        Args:
            is_proximity (bool): True when using Proximity transfer mode.

        Returns:
            tuple[list[str], list[str]]: Resolved (sources, destinations) lists,
                or ([], []) if validation fails.
        """
        sources: list[str] = self.__transfer_weight.sources()
        destinations: list[str] = self.__transfer_weight.destinations()

        if not sources and not destinations:
            selection: list[str] = cmds.ls(selection=True, flatten=True)
            if not selection:
                _logger.error(
                    "Select a source object and destination object(s) "
                    "or components."
                )
                return [], []

            if any("." in item for item in selection):
                transforms: list[str] = [
                    item
                    for item in selection
                    if "." not in item and cmds.nodeType(item) == "transform"
                ]
                components: list[str] = [
                    item for item in selection if "." in item
                ]
                if not transforms:
                    _logger.error(
                        "Select at least one source object along with "
                        "destination components."
                    )
                    return [], []
                sources = transforms
                destinations = components
            else:
                transforms = cmds.ls(selection=True, exactType="transform")
                if len(transforms) <= 1:
                    _logger.error(
                        "Select a source object and at least one "
                        "destination object."
                    )
                    return [], []
                if is_proximity:
                    sources = transforms[:-1]
                    destinations = [transforms[-1]]
                else:
                    sources = [transforms[0]]
                    destinations = transforms[1:]

        elif sources and not destinations:
            selection = cmds.ls(selection=True, flatten=True)
            src_longs: set[str] = set(cmds.ls(*sources, long=True))
            destinations = [
                item
                for item in selection
                if "." in item or cmds.ls(item, long=True)[0] not in src_longs
            ]
            if not destinations:
                _logger.error(
                    "Select at least one destination object or component."
                )
                return [], []

        elif not sources and destinations:
            sources = cmds.ls(selection=True, exactType="transform")
            if not sources:
                _logger.error("Select at least one source object.")
                return [], []

        if not is_proximity and len(sources) > 1:
            _logger.error(
                "Default mode accepts only a single source object. "
                "Use Proximity mode for multiple sources."
            )
            return [], []

        for src in sources:
            if "." in src or not cmds.objExists(src):
                _logger.error("Invalid or missing source object: %s", src)
                return [], []

        return sources, destinations

    @dcc.undo
    def preview_transfer_targets(self) -> None:
        """Selects destination vertices within the proximity threshold."""
        self.save_settings()

        sources: list[str]
        destinations: list[str]
        sources, destinations = self._resolve_transfer_targets(
            is_proximity=True
        )
        if not sources or not destinations:
            return

        settings: Settings = self.tool_settings()
        select_masked_transfer_vertices(
            sources,
            destinations,
            settings.threshold.value(),
        )

    @dcc.undo
    def apply_transfer(self) -> None:
        """Validates selection and executes skin weight transfer."""
        self.save_settings()

        settings: Settings = self.tool_settings()
        is_proximity: bool = settings.transfer_method.value() == 1

        sources: list[str]
        destinations: list[str]
        sources, destinations = self._resolve_transfer_targets(is_proximity)
        if not sources or not destinations:
            return

        if not is_proximity:
            transfer_skin_weight(sources[0], destinations)
        else:
            masked_transfer_skin_weight(
                sources,
                destinations,
                settings.threshold.value(),
            )

    @dcc.undo
    def apply_mirror(self) -> None:
        """Validates selection and executes skin weight mirroring."""
        self.save_settings()

        selection: list[str] = cmds.ls(selection=True, flatten=True)
        if not selection:
            _logger.error(
                "Select at least one skinned object or component to mirror."
            )
            return

        settings: Settings = self.tool_settings()
        across: int = settings.across.value()
        direction: bool = settings.direction.value()

        if any("." in item for item in selection):
            transforms: list[str] = [
                item
                for item in selection
                if "." not in item and cmds.nodeType(item) == "transform"
            ]
            components: list[str] = [item for item in selection if "." in item]
            src_override: str | None = transforms[0] if transforms else None
            mirror_component_skin_weights(
                components, across, direction, src=src_override
            )
            return

        transforms = cmds.ls(selection=True, exactType="transform")
        if not transforms:
            _logger.error("Select at least one skinned object to mirror.")
            return

        src: str = transforms[0]
        dst: str = transforms[1] if len(transforms) > 1 else transforms[0]
        mirror_skin_weight(src, dst, across, direction)

    @dcc.undo
    def apply_round(self) -> None:
        """Validates selection and rounds skin weights on target points."""
        self.save_settings()

        selection: list[str] = cmds.ls(selection=True, flatten=True)
        if not selection:
            _logger.error(
                "Select at least one skinned object or component to round."
            )
            return

        settings: Settings = self.tool_settings()
        round_skin_weights(selection, settings.round_decimals.value())

    @dcc.undo
    def preview_exceeding_influences(self) -> None:
        """Selects points exceeding the specified maximum influence count."""
        self.save_settings()

        selection: list[str] = cmds.ls(selection=True, flatten=True)
        if not selection:
            _logger.error(
                "Select at least one skinned object or component to check."
            )
            return

        settings: Settings = self.tool_settings()
        limit: int | None = (
            None
            if settings.from_skin_cluster.value()
            else settings.max_influences.value()
        )
        select_exceeding_max_influences(selection, limit)

    @dcc.undo
    def apply_limit_max_influences(self) -> None:
        """Validates selection and clamps weights to the max influence limit."""
        self.save_settings()

        selection: list[str] = cmds.ls(selection=True, flatten=True)
        if not selection:
            _logger.error(
                "Select at least one skinned object or component to clamp."
            )
            return

        settings: Settings = self.tool_settings()
        limit: int | None = (
            None
            if settings.from_skin_cluster.value()
            else settings.max_influences.value()
        )
        limit_max_influences(selection, limit)

    @dcc.undo
    def apply_replace_influences(self) -> None:
        """Validates inputs and replaces influence weights on selection."""
        self.save_settings()

        sources: list[str] = self.__replace_influence.sources()
        if not sources:
            _logger.error("Specify at least one source influence.")
            return

        destinations: list[str] = self.__replace_influence.destinations()
        if not destinations:
            _logger.error("Specify at least one destination influence.")
            return

        selection: list[str] = cmds.ls(selection=True, flatten=True)
        if not selection:
            _logger.error(
                "Select at least one skinned object or component to replace."
            )
            return

        replace_influences(selection, sources, destinations)

    @dcc.undo
    def apply_soft_selection_weights(self) -> None:
        """Validates inputs and assigns weights from soft selection."""
        self.save_settings()

        influence: str = self.__soft_selection_weight.influence()
        if not influence:
            _logger.error("Specify a target influence.")
            return

        settings: Settings = self.tool_settings()
        assign_soft_selection_weights(
            influence,
            mode=settings.soft_select_mode.value(),
            weight=settings.soft_select_weight.value(),
        )


# TODO: Consider moving to amaterasu.base (e.g., dcc.node or dcc.openmaya). ???
def to_dag_path(node: str) -> OpenMaya.MDagPath:
    """Converts a node name to an OpenMaya MDagPath.

    Args:
        node (str): The DAG node name or path.

    Returns:
        OpenMaya.MDagPath: The resolved MDagPath object.
    """
    selection: OpenMaya.MSelectionList = OpenMaya.MSelectionList()
    selection.add(node)
    return selection.getDagPath(0)  # type: ignore


# TODO: Consider moving to amaterasu.base (e.g., dcc.node or dcc.openmaya). ???
def to_shape_dag_path(node: OpenMaya.MDagPath) -> OpenMaya.MDagPath:
    """Returns the shape MDagPath for the given transform or shape MDagPath.

    Args:
        node (OpenMaya.MDagPath): The input transform or shape MDagPath.

    Returns:
        OpenMaya.MDagPath: The shape MDagPath.
    """
    shape_dag: OpenMaya.MDagPath = OpenMaya.MDagPath(node)
    if shape_dag.apiType() == OpenMaya.MFn.kTransform:
        shape_dag.extendToShape()

    return shape_dag


# TODO: Consider moving to amaterasu.base (e.g., dcc.skin).
def find_related_skin_cluster(skin_object: str) -> str:
    """Finds the skinCluster node bound to the specified object.

    Args:
        skin_object (str): The transform or shape node name.

    Returns:
        str: The related skinCluster node name, or an empty string if none is
            found.
    """
    skin_shape: str = ""
    hidden_shape: str = ""

    cp_test: list[str] = (
        cmds.ls(skin_object, type="controlPoint", long=True) or []
    )
    if cp_test:
        skin_shape = cp_test[0]
    else:
        relatives: list[str] = (
            cmds.listRelatives(skin_object, shapes=True, fullPath=True) or []
        )
        for rel in relatives:
            if not cmds.ls(rel, type="controlPoint"):
                continue

            if cmds.getAttr(f"{rel}.intermediateObject"):
                continue

            if not cmds.getAttr(f"{rel}.visibility"):
                hidden_shape = rel
                continue

            skin_shape = rel
            break

    if not skin_shape:
        if not hidden_shape:
            return ""
        skin_shape = hidden_shape

    clusters: list[str] = cmds.ls(type="skinCluster")
    for cluster in clusters:
        geometries: list[str] = (
            cmds.skinCluster(cluster, query=True, geometry=True) or []  # type: ignore
        )
        if not geometries:
            continue

        long_geometries: list[str] = cmds.ls(*geometries, long=True)
        if skin_shape in long_geometries:
            return cluster

    return ""


# TODO: Consider moving to amaterasu.base (e.g., dcc.skin).
def unused_influences(skin_cluster: str) -> list[str]:
    """Returns influences in the skinCluster that have no weights assigned.

    Args:
        skin_cluster (str): The skinCluster node name.

    Returns:
        list[str]: A list of unused influence node names.
    """
    influences: list[str] = (
        cmds.skinCluster(skin_cluster, query=True, influence=True) or []  # type: ignore
    )
    weighted: set[str] = set(
        cmds.skinCluster(skin_cluster, query=True, weightedInfluence=True) or []  # type: ignore
    )
    return [infl for infl in influences if infl not in weighted]


# TODO: Consider moving to amaterasu.base (e.g., dcc.mesh or dcc.skin).
def closest_vertex_ids(
    src_geo: str,
    dst_geo: str,
    threshold: float,
) -> list[str]:
    """Returns destination vertices within a distance threshold of a source.

    Args:
        src_geo (str): The source mesh transform or shape node name.
        dst_geo (str): The destination mesh transform or shape node name.
        threshold (float): Maximum world-space distance to include a vertex.

    Returns:
        list[str]: Component names of destination vertices within threshold.
    """
    result: list[str] = []

    src_dag: OpenMaya.MDagPath = to_dag_path(src_geo)
    dst_dag: OpenMaya.MDagPath = to_dag_path(dst_geo)
    src_mesh_dag: OpenMaya.MDagPath = to_shape_dag_path(src_dag)
    dst_mesh_dag: OpenMaya.MDagPath = to_shape_dag_path(dst_dag)
    dst_full_path: str = dst_dag.fullPathName()

    world_matrix: OpenMaya.MMatrix = src_mesh_dag.inclusiveMatrix()
    world_matrix_inv: OpenMaya.MMatrix = world_matrix.inverse()

    dst_fn_mesh: OpenMaya.MFnMesh = OpenMaya.MFnMesh(dst_mesh_dag)
    dst_points: OpenMaya.MPointArray = dst_fn_mesh.getPoints(
        OpenMaya.MSpace.kWorld
    )

    intersector: OpenMaya.MMeshIntersector = OpenMaya.MMeshIntersector()
    intersector.create(src_mesh_dag.node())

    for i, point in enumerate(dst_points):  # type: ignore
        point_in_src_local: OpenMaya.MPoint = point * world_matrix_inv
        point_info: OpenMaya.MPointOnMesh = intersector.getClosestPoint(
            point_in_src_local
        )
        closest_pt_local: OpenMaya.MPoint = OpenMaya.MPoint(point_info.point)
        closest_pt_world: OpenMaya.MPoint = closest_pt_local * world_matrix
        if point.distanceTo(closest_pt_world) < threshold:
            result.append(f"{dst_full_path}.vtx[{i}]")

    return result


# TODO: Consider moving to amaterasu.base (e.g., dcc.skin).
def _get_deformable_points(shape: str) -> list[str]:
    """Returns flattened component names for a supported deformable shape.

    Args:
        shape (str): The shape node name.

    Returns:
        list[str]: Flattened list of component names, or an empty list if
            unsupported.
    """
    object_type: str = cmds.objectType(shape)  # type: ignore
    component_map: dict[str, str] = {
        "mesh": f"{shape}.vtx[*]",
        "nurbsSurface": f"{shape}.cv[*][*]",
        "nurbsCurve": f"{shape}.cv[*]",
        "lattice": f"{shape}.pt[*][*][*]",
    }
    pattern: str | None = component_map.get(object_type)
    if not pattern:
        return []

    return cmds.ls(pattern, flatten=True)


# TODO: Consider moving to amaterasu.base (e.g., dcc.skin).
def _collect_target_influences(nodes: list[str]) -> list[str]:
    """Collects unique influences from joints or skinned objects.

    Args:
        nodes (list[str]): Transform, shape, or joint node names.

    Returns:
        list[str]: Deduplicated list of resolved influence node names.
    """
    influences: list[str] = []
    for node in nodes:
        if cmds.nodeType(node) == "joint":
            influences.append(node)
            continue

        skin_cluster: str = find_related_skin_cluster(node)
        if skin_cluster:
            bound: list[str] = (
                cmds.skinCluster(skin_cluster, query=True, influence=True) or []  # type: ignore
            )
            influences.extend(bound)

    return list(dict.fromkeys(influences))


# TODO: Consider moving to amaterasu.base (e.g., dcc.skin).
def _ensure_destination_skin_cluster(src_skin_cluster: str, dst: str) -> str:
    """Ensures the destination node has a skinCluster with matching influences.

    Creates a new skinCluster matching the source settings if none exists, and
    adds any missing influences from the source skinCluster.

    Args:
        src_skin_cluster (str): The source skinCluster node name.
        dst (str): The destination transform node name.

    Returns:
        str: The destination skinCluster node name, or an empty string if the
            destination has no shape node.
    """
    shapes: list[str] = (
        cmds.listRelatives(dst, shapes=True, noIntermediate=True, path=True)
        or []
    )
    if not shapes:
        return ""

    src_influences: list[str] = (
        cmds.skinCluster(src_skin_cluster, query=True, influence=True) or []  # type: ignore
    )
    dst_skin_cluster: str = find_related_skin_cluster(shapes[0])
    if not dst_skin_cluster:
        skinning_method: int = cmds.getAttr(f"{src_skin_cluster}.skm")
        dropoff_rate: float = cmds.getAttr(f"{src_skin_cluster}.dr")
        maintain_max_influences: int = cmds.getAttr(f"{src_skin_cluster}.mmi")
        max_influences: int = cmds.getAttr(f"{src_skin_cluster}.mi")
        normalize_weights: int = cmds.getAttr(f"{src_skin_cluster}.nw")

        temp: list[str] = cmds.skinCluster(
            dst,  # type: ignore
            src_influences,  # type: ignore
            obeyMaxInfluences=maintain_max_influences,  # type: ignore
            maximumInfluences=max_influences,
            dropoffRate=dropoff_rate,
            skinMethod=skinning_method,
            normalizeWeights=normalize_weights,
            toSelectedBones=True,
        )
        dst_skin_cluster = temp[0]

    dst_influences: list[str] = (
        cmds.skinCluster(dst_skin_cluster, query=True, influence=True) or []  # type: ignore
    )
    src_long: set[str] = (
        set(cmds.ls(*src_influences, long=True)) if src_influences else set()
    )
    dst_long: set[str] = (
        set(cmds.ls(*dst_influences, long=True)) if dst_influences else set()
    )
    diff_influences: list[str] = list(src_long - dst_long)
    if diff_influences:
        cmds.skinCluster(
            dst_skin_cluster,
            edit=True,
            dropoffRate=4.0,
            useGeometry=True,
            polySmoothness=0,
            nurbsSamples=10,
            lockWeights=False,
            weight=0.0,
            addInfluence=diff_influences,
        )

    return dst_skin_cluster


# TODO: Consider moving to amaterasu.base (e.g., dcc.skin).
def set_influences_locked(
    locked: bool,
    nodes: list[str] | None = None,
) -> None:
    """Sets the lockInfluenceWeights attribute on target or all scene joints.

    When nodes are provided, locks or unlocks selected joints and influences
    bound to selected skinned objects. When None, applies to all scene joints.

    Args:
        locked (bool): True to lock influence weights, False to unlock.
        nodes (list[str] | None, optional): Target joints or skinned objects.
            Defaults to None (all scene joints).
    """
    if nodes:
        targets: list[str] = _collect_target_influences(nodes)
        if not targets:
            _logger.warning("No joints or skinned objects found in selection.")
            return
    else:
        targets = cmds.ls(type="joint")

    for target in targets:
        plug: str = f"{target}.lockInfluenceWeights"
        if cmds.objExists(plug):
            cmds.setAttr(plug, locked)

    refresh_paint_skin_weights_ui()


# TODO: Consider moving to amaterasu.base (e.g., dcc.skin).
def invert_influences_lock(nodes: list[str] | None = None) -> None:
    """Inverts lockInfluenceWeights on target influences or all scene joints.

    When nodes are provided, inverts lock states for selected joints and
    influences bound to selected skinned objects. When None, applies to all
    scene joints.

    Args:
        nodes (list[str] | None, optional): Target joints or skinned objects.
            Defaults to None (all scene joints).
    """
    if nodes:
        targets: list[str] = _collect_target_influences(nodes)
        if not targets:
            _logger.warning("No joints or skinned objects found in selection.")
            return
    else:
        targets = cmds.ls(type="joint")

    for target in targets:
        plug: str = f"{target}.lockInfluenceWeights"
        if cmds.objExists(plug):
            current: bool = bool(cmds.getAttr(plug))
            cmds.setAttr(plug, not current)

    refresh_paint_skin_weights_ui()


# TODO: Consider moving to amaterasu.base (e.g., dcc.skin).
def refresh_paint_skin_weights_ui() -> None:
    """Reopens the Paint Skin Weights Tool options if it is currently visible."""
    if not cmds.workspaceControl("ToolSettings", exists=True):
        return

    if not cmds.workspaceControl("ToolSettings", query=True, visible=True):
        return

    current_ctx: str = cmds.currentCtx()
    if cmds.contextInfo(current_ctx, query=True, c=True) != "artAttrSkin":
        return

    mel.eval("ArtPaintSkinWeightsToolOptions;")


# TODO: Consider moving to amaterasu.base (e.g., dcc.skin).
def select_bound_influences(nodes: list[str]) -> list[str]:
    """Selects all influences bound to the specified skinned objects.

    Args:
        nodes (list[str]): Transform or shape node names.

    Returns:
        list[str]: The list of selected influence node names.
    """
    influences: list[str] = []
    for node in nodes:
        skin_cluster: str = find_related_skin_cluster(node)
        if not skin_cluster:
            continue

        bound: list[str] = (
            cmds.skinCluster(skin_cluster, query=True, influence=True) or []  # type: ignore
        )
        influences.extend(bound)

    unique_influences: list[str] = list(dict.fromkeys(influences))
    if not unique_influences:
        _logger.warning("No bound influences found for selection.")
        return []

    cmds.select(*unique_influences, replace=True)
    return unique_influences


# TODO: Consider moving to amaterasu.base (e.g., dcc.skin).
def _average_points_weights(skin_cluster: str, points: list[str]) -> bool:
    """Applies the average weight of the given points back to all of them.

    Preserves locked influence weights on each point and distributes the
    remaining weight proportionally across active unlocked influences without
    leaking to unrelated influences.

    Args:
        skin_cluster (str): The target skinCluster node name.
        points (list[str]): Flattened component names belonging to the skin.

    Returns:
        bool: True if weights were updated, False otherwise.
    """
    if len(points) < 2:
        return False

    influences: list[str] = (
        cmds.skinCluster(skin_cluster, query=True, influence=True) or []  # type: ignore
    )
    if not influences:
        return False

    locked_flags: list[bool] = [
        bool(
            cmds.objExists(f"{infl}.lockInfluenceWeights")
            and cmds.getAttr(f"{infl}.lockInfluenceWeights")
        )
        for infl in influences
    ]

    point_weights: list[list[float]] = []
    unlocked_totals: list[float] = [0.0] * len(influences)
    for point in points:
        weights: list[float] = cmds.skinPercent(
            skin_cluster,
            point,
            query=True,
            value=True,
        )  # type: ignore
        point_weights.append(weights)
        for idx, weight in enumerate(weights):
            if not locked_flags[idx] and weight > 0.0:
                unlocked_totals[idx] += weight

    active_unlocked: list[tuple[int, float]] = [
        (idx, total) for idx, total in enumerate(unlocked_totals) if total > 0.0
    ]
    if not active_unlocked:
        return False

    active_sum: float = sum(total for _, total in active_unlocked)
    ratios: list[tuple[int, float]] = [
        (idx, total / active_sum) for idx, total in active_unlocked
    ]
    has_locked: bool = any(locked_flags)

    orig_nw: int = cmds.getAttr(f"{skin_cluster}.nw")
    orig_envelope: float = cmds.getAttr(f"{skin_cluster}.envelope")
    cmds.setAttr(f"{skin_cluster}.nw", 0)
    cmds.setAttr(f"{skin_cluster}.envelope", 0)

    try:
        if not has_locked:
            transform_values: list[tuple[str, float]] = [
                (influences[idx], ratio) for idx, ratio in ratios
            ]
            for point in points:
                cmds.skinPercent(
                    skin_cluster,
                    point,
                    normalize=False,
                    relative=False,
                    transformValue=transform_values,
                )

        else:
            for point, weights in zip(points, point_weights):
                locked_sum: float = sum(
                    weight
                    for weight, is_locked in zip(weights, locked_flags)
                    if is_locked
                )
                available: float = max(0.0, 1.0 - locked_sum)
                transform_values = [
                    (influences[idx], available * ratio)
                    for idx, ratio in ratios
                ]
                cmds.skinPercent(
                    skin_cluster,
                    point,
                    normalize=False,
                    relative=False,
                    transformValue=transform_values,
                )

    finally:
        cmds.setAttr(f"{skin_cluster}.envelope", orig_envelope)
        cmds.setAttr(f"{skin_cluster}.nw", orig_nw)

    return True


# TODO: Consider moving to amaterasu.base (e.g., dcc.skin).
def average_skin_weights(nodes: list[str]) -> bool:
    """Averages skin weights across selected components per skinned shape.

    Supports vertex, edge, face, CV, lattice point, and full object selections.

    Args:
        nodes (list[str]): Selected transform, shape, or component names.

    Returns:
        bool: True if at least one shape was processed, False otherwise.
    """
    points_by_shape: dict[str, list[str]] = _collect_points_by_shape(nodes)
    if not points_by_shape:
        _logger.error("No deformable objects or components found.")
        return False

    processed: bool = False
    for shape, points in points_by_shape.items():
        if len(points) < 2:
            _logger.warning("Select at least two points to average: %s", shape)
            continue

        skin_cluster: str = find_related_skin_cluster(shape)
        if not skin_cluster:
            _logger.warning("Could not find skinCluster: %s", shape)
            continue

        if _average_points_weights(skin_cluster, points):
            processed = True
            _logger.info("Averaged skin weights: %s", shape)

    return processed


# TODO: Consider moving to amaterasu.base (e.g., dcc.skin).
def go_to_bind_pose(nodes: list[str]) -> bool:
    """Restores the bind pose for joints or skinned objects.

    Args:
        nodes (list[str]): Joint or skinned object node names.

    Returns:
        bool: True if the bind pose was restored, False otherwise.
    """
    target_influences: list[str] = _collect_target_influences(nodes)
    if not target_influences:
        _logger.error("No joints or skinned objects found in selection.")
        return False

    try:
        cmds.dagPose(*target_influences, restore=True, g=True, bindPose=True)

    except RuntimeError as exc:
        _logger.error("Failed to restore bind pose: %s", exc)
        return False

    return True


# TODO: Consider moving to amaterasu.base (e.g., dcc.skin).
def round_skin_weights(nodes: list[str], decimals: int = 3) -> bool:
    """Rounds skin weights to the specified decimal places without leaking.

    Supports both full object selections and component selections. Only
    unlocked influences with existing non-zero weights are adjusted, and any
    remainder is absorbed into the strongest active influence.

    Args:
        nodes (list[str]): Selected transform, shape, or component names.
        decimals (int, optional): Number of decimal places to round to.
            Defaults to 3.

    Returns:
        bool: True if at least one skinCluster was processed, False otherwise.
    """
    points_by_shape: dict[str, list[str]] = _collect_points_by_shape(nodes)
    if not points_by_shape:
        _logger.error("No deformable objects or components found.")
        return False

    processed: bool = False
    for shape, points in points_by_shape.items():
        skin_cluster: str = find_related_skin_cluster(shape)
        if not skin_cluster:
            _logger.warning("Could not find skinCluster: %s", shape)
            continue

        influences: list[str] = (
            cmds.skinCluster(skin_cluster, query=True, influence=True) or []  # type: ignore
        )
        if not influences:
            continue

        locked_flags: list[bool] = [
            bool(
                cmds.objExists(f"{infl}.lockInfluenceWeights")
                and cmds.getAttr(f"{infl}.lockInfluenceWeights")
            )
            for infl in influences
        ]

        orig_nw: int = cmds.getAttr(f"{skin_cluster}.nw")
        orig_envelope: float = cmds.getAttr(f"{skin_cluster}.envelope")
        cmds.setAttr(f"{skin_cluster}.nw", 0)
        cmds.setAttr(f"{skin_cluster}.envelope", 0)

        try:
            for point in points:
                weights: list[float] = cmds.skinPercent(
                    skin_cluster, point, query=True, value=True
                )  # type: ignore
                updates: list[tuple[int, float]] = _round_weight_values(
                    weights, locked_flags, decimals
                )
                if not updates:
                    continue

                transform_values: list[tuple[str, float]] = [
                    (influences[idx], value) for idx, value in updates
                ]
                cmds.skinPercent(
                    skin_cluster,
                    point,
                    normalize=False,
                    relative=False,
                    transformValue=transform_values,
                )

        finally:
            cmds.setAttr(f"{skin_cluster}.envelope", orig_envelope)
            cmds.setAttr(f"{skin_cluster}.nw", orig_nw)

        processed = True
        _logger.info("Rounded skin weights (%d decimals): %s", decimals, shape)

    return processed


# TODO: Consider moving to amaterasu.base (e.g., dcc.skin).
def _collect_points_by_shape(nodes: list[str]) -> dict[str, list[str]]:
    """Groups deformable points by shape node from objects or components.

    Args:
        nodes (list[str]): Selected transform, shape, or component names.

    Returns:
        dict[str, list[str]]: Mapping of full shape paths to deduplicated
            component lists.
    """
    grouped: dict[str, list[str]] = {}
    poly_components: list[str] = []
    direct_components: list[str] = []
    objects: list[str] = []

    for item in nodes:
        if "." not in item:
            objects.append(item)
        elif any(tag in item for tag in (".e[", ".f[", ".map[", ".vtxFace[")):
            poly_components.append(item)
        else:
            direct_components.append(item)

    if poly_components:
        converted: list[str] = dcc.mesh.to_vertex(poly_components)
        direct_components.extend(converted)

    for comp in direct_components:
        owner: str = comp.split(".")[0]
        shapes: list[str] = cmds.listRelatives(
            owner, shapes=True, noIntermediate=True, fullPath=True
        ) or cmds.ls(owner, long=True)
        if not shapes:
            continue

        grouped.setdefault(shapes[0], []).append(comp)

    for obj in objects:
        shapes = cmds.listRelatives(
            obj, shapes=True, noIntermediate=True, fullPath=True
        ) or cmds.ls(obj, type="controlPoint", long=True)
        if not shapes:
            continue

        points: list[str] = _get_deformable_points(shapes[0])
        if points:
            grouped.setdefault(shapes[0], []).extend(points)

    return {
        shape: list(dict.fromkeys(points)) for shape, points in grouped.items()
    }


# TODO: Consider moving to amaterasu.base (e.g., dcc.skin).
def _round_weight_values(
    weights: list[float],
    locked_flags: list[bool],
    decimals: int,
) -> list[tuple[int, float]]:
    """Rounds active unlocked weights while preserving total weight of 1.0.

    Only influences with non-zero weights and unlocked status are modified.
    Any rounding remainder is absorbed by the largest active unlocked
    influence so unrelated influences never receive leaked weights.

    Args:
        weights (list[float]): Current influence weight values for a point.
        locked_flags (list[bool]): Lock status corresponding to each influence.
        decimals (int): Number of decimal places to round to.

    Returns:
        list[tuple[int, float]]: List of (influence_index, rounded_weight)
            pairs for active unlocked influences.
    """
    quant: Decimal = Decimal(1) if decimals <= 0 else Decimal(f"1e-{decimals}")
    locked_sum: Decimal = Decimal(0)
    active_unlocked: list[tuple[int, Decimal]] = []

    for idx, (weight, is_locked) in enumerate(zip(weights, locked_flags)):
        dec_weight: Decimal = Decimal(str(weight))
        if is_locked:
            locked_sum += dec_weight
        elif weight > 0.0:
            active_unlocked.append((idx, dec_weight))

    if not active_unlocked:
        return []

    target_sum: Decimal = max(Decimal(0), Decimal(1) - locked_sum)
    rounded: dict[int, Decimal] = {
        idx: val.quantize(quant, rounding=ROUND_HALF_UP)
        for idx, val in active_unlocked
    }

    diff: Decimal = target_sum - sum(rounded.values(), Decimal(0))
    if diff != Decimal(0):
        ordered_indices: list[int] = [
            idx
            for idx, _ in sorted(
                active_unlocked, key=lambda pair: pair[1], reverse=True
            )
        ]
        if diff > Decimal(0):
            rounded[ordered_indices[0]] += diff

        else:
            remaining: Decimal = -diff
            for idx in ordered_indices:
                if remaining <= Decimal(0):
                    break

                deduction: Decimal = min(rounded[idx], remaining)
                rounded[idx] -= deduction
                remaining -= deduction

    return [(idx, float(val)) for idx, val in rounded.items()]


# TODO: Consider moving to amaterasu.base (e.g., dcc.skin).
def select_exceeding_max_influences(
    nodes: list[str],
    max_influences: int | None = 4,
) -> list[str]:
    """Selects deformable points whose non-zero influences exceed the limit.

    Args:
        nodes (list[str]): Selected transform, shape, or component names.
        max_influences (int | None, optional): Maximum allowed non-zero
            influences. When None, reads maxInfluences from each skinCluster.
            Defaults to 4.

    Returns:
        list[str]: Selected component names exceeding the limit.
    """
    if max_influences is not None and max_influences < 1:
        _logger.error("Max influences must be at least 1.")
        return []

    points_by_shape: dict[str, list[str]] = _collect_points_by_shape(nodes)
    if not points_by_shape:
        _logger.error("No deformable objects or components found.")
        return []

    exceeding: list[str] = []
    for shape, points in points_by_shape.items():
        skin_cluster: str = find_related_skin_cluster(shape)
        if not skin_cluster:
            _logger.warning("Could not find skinCluster: %s", shape)
            continue

        limit: int = (
            max(1, int(cmds.getAttr(f"{skin_cluster}.mi")))
            if max_influences is None
            else max_influences
        )
        for point in points:
            weights: list[float] = cmds.skinPercent(
                skin_cluster, point, query=True, value=True
            )  # type: ignore
            active_count: int = sum(1 for weight in weights if weight > 0.0)
            if active_count > limit:
                exceeding.append(point)

    if not exceeding:
        cmds.select(clear=True)
        _logger.info("No points exceed the max influence limit.")
        return []

    cmds.select(*exceeding, replace=True)
    _logger.info(
        "Selected %d point(s) exceeding the max influence limit.",
        len(exceeding),
    )
    return exceeding


# TODO: Consider moving to amaterasu.base (e.g., dcc.skin).
def _clamp_weight_values(
    weights: list[float],
    locked_flags: list[bool],
    max_influences: int,
) -> tuple[list[tuple[int, float]], bool]:
    """Clamps active weights to max_influences while preserving locked weights.

    Drops the smallest unlocked influences exceeding the allowed count and
    renormalizes the remaining unlocked influences within the unlocked budget.

    Args:
        weights (list[float]): Current influence weight values for a point.
        locked_flags (list[bool]): Lock status corresponding to each influence.
        max_influences (int): Maximum allowed non-zero influences.

    Returns:
        tuple[list[tuple[int, float]], bool]: A tuple containing:
            - List of (influence_index, clamped_weight) updates, or empty if no
              change is required.
            - True if the point could not be clamped due to locked influences,
              False otherwise.
    """
    active_locked: list[tuple[int, float]] = []
    active_unlocked: list[tuple[int, float]] = []
    for idx, (weight, is_locked) in enumerate(zip(weights, locked_flags)):
        if weight <= 0.0:
            continue

        if is_locked:
            active_locked.append((idx, weight))
        else:
            active_unlocked.append((idx, weight))

    if len(active_locked) + len(active_unlocked) <= max_influences:
        return [], False

    allowed_unlocked: int = max_influences - len(active_locked)
    if allowed_unlocked <= 0:
        return [], True

    sorted_unlocked: list[tuple[int, float]] = sorted(
        active_unlocked, key=lambda pair: pair[1], reverse=True
    )
    kept_unlocked: list[tuple[int, float]] = sorted_unlocked[:allowed_unlocked]
    dropped_unlocked: list[tuple[int, float]] = sorted_unlocked[
        allowed_unlocked:
    ]

    locked_sum: float = sum(weight for _, weight in active_locked)
    available: float = max(0.0, 1.0 - locked_sum)
    kept_sum: float = sum(weight for _, weight in kept_unlocked)
    if kept_sum <= 0.0:
        return [], False

    updates: list[tuple[int, float]] = []
    distributed_sum: float = 0.0
    for idx, weight in kept_unlocked[1:]:
        scaled: float = available * (weight / kept_sum)
        distributed_sum += scaled
        updates.append((idx, scaled))

    # Assign remainder to the strongest kept influence for exact normalization.
    top_idx: int = kept_unlocked[0][0]
    updates.insert(0, (top_idx, max(0.0, available - distributed_sum)))

    for idx, _ in dropped_unlocked:
        updates.append((idx, 0.0))

    return updates, False


# TODO: Consider moving to amaterasu.base (e.g., dcc.skin).
def limit_max_influences(
    nodes: list[str],
    max_influences: int | None = 4,
) -> bool:
    """Clamps skin weights to a maximum number of non-zero influences.

    Supports both full object selections and component selections. Preserves
    locked influences and renormalizes only the remaining unlocked influences
    without leaking weights to unrelated influences.

    Args:
        nodes (list[str]): Selected transform, shape, or component names.
        max_influences (int | None, optional): Maximum allowed non-zero
            influences. When None, reads maxInfluences from each skinCluster.
            Defaults to 4.

    Returns:
        bool: True if at least one skinCluster was processed, False otherwise.
    """
    if max_influences is not None and max_influences < 1:
        _logger.error("Max influences must be at least 1.")
        return False

    points_by_shape: dict[str, list[str]] = _collect_points_by_shape(nodes)
    if not points_by_shape:
        _logger.error("No deformable objects or components found.")
        return False

    processed: bool = False
    for shape, points in points_by_shape.items():
        skin_cluster: str = find_related_skin_cluster(shape)
        if not skin_cluster:
            _logger.warning("Could not find skinCluster: %s", shape)
            continue

        influences: list[str] = (
            cmds.skinCluster(skin_cluster, query=True, influence=True) or []  # type: ignore
        )
        if not influences:
            continue

        limit: int = (
            max(1, int(cmds.getAttr(f"{skin_cluster}.mi")))
            if max_influences is None
            else max_influences
        )
        locked_flags: list[bool] = [
            bool(
                cmds.objExists(f"{infl}.lockInfluenceWeights")
                and cmds.getAttr(f"{infl}.lockInfluenceWeights")
            )
            for infl in influences
        ]

        orig_nw: int = cmds.getAttr(f"{skin_cluster}.nw")
        orig_envelope: float = cmds.getAttr(f"{skin_cluster}.envelope")
        cmds.setAttr(f"{skin_cluster}.nw", 0)
        cmds.setAttr(f"{skin_cluster}.envelope", 0)

        clamped_count: int = 0
        locked_skipped: int = 0
        try:
            for point in points:
                weights: list[float] = cmds.skinPercent(
                    skin_cluster, point, query=True, value=True
                )  # type: ignore

                updates: list[tuple[int, float]]
                skipped_by_lock: bool
                updates, skipped_by_lock = _clamp_weight_values(
                    weights, locked_flags, limit
                )
                if skipped_by_lock:
                    locked_skipped += 1
                    continue

                if not updates:
                    continue

                transform_values: list[tuple[str, float]] = [
                    (influences[idx], value) for idx, value in updates
                ]
                cmds.skinPercent(
                    skin_cluster,
                    point,
                    normalize=False,
                    relative=False,
                    transformValue=transform_values,
                )
                clamped_count += 1

        finally:
            cmds.setAttr(f"{skin_cluster}.envelope", orig_envelope)
            cmds.setAttr(f"{skin_cluster}.nw", orig_nw)

        if locked_skipped:
            _logger.warning(
                "Skipped %d point(s) due to locked influences: %s",
                locked_skipped,
                shape,
            )

        processed = True
        _logger.info(
            "Clamped %d point(s) to max %d influence(s): %s",
            clamped_count,
            limit,
            shape,
        )

    return processed


# TODO: Consider moving to amaterasu.base (e.g., dcc.skin).
def _resolve_influence_pairs(
    sources: list[str],
    destinations: list[str],
) -> list[tuple[str, str]]:
    """Resolves and validates source-to-destination influence pairs.

    Supports one-to-one, many-to-one (merge), and equal-length paired
    replacement mappings.

    Args:
        sources (list[str]): Source influence node names.
        destinations (list[str]): Destination influence node names.

    Returns:
        list[tuple[str, str]]: Deduplicated list of (source_long, dst_long)
            influence pairs, or an empty list if validation fails.
    """
    if not sources or not destinations:
        _logger.error("Both source and destination influences are required.")
        return []

    if len(destinations) != 1 and len(sources) != len(destinations):
        _logger.error(
            "Source and destination counts must match, "
            "or specify a single destination."
        )
        return []

    resolved_sources: list[str] = []
    for node in sources:
        matches: list[str] = (
            cmds.ls(node, long=True) or [] if "." not in node else []
        )
        if len(matches) != 1:
            _logger.error("Source influence is missing or not unique: %s", node)
            return []
        resolved_sources.append(matches[0])

    resolved_destinations: list[str] = []
    for node in destinations:
        matches = cmds.ls(node, long=True) or [] if "." not in node else []
        if len(matches) != 1:
            _logger.error(
                "Destination influence is missing or not unique: %s", node
            )
            return []
        resolved_destinations.append(matches[0])

    raw_pairs: list[tuple[str, str]] = (
        [(src, resolved_destinations[0]) for src in resolved_sources]
        if len(resolved_destinations) == 1
        else list(zip(resolved_sources, resolved_destinations))
    )

    seen_sources: dict[str, str] = {}
    pairs: list[tuple[str, str]] = []
    for src, dst in raw_pairs:
        if src == dst:
            continue

        if src in seen_sources:
            if seen_sources[src] != dst:
                _logger.error(
                    "Duplicate source influence mapped to multiple targets: %s",
                    src,
                )
                return []
            continue

        seen_sources[src] = dst
        pairs.append((src, dst))

    if not pairs:
        _logger.warning("No valid influence pairs to replace.")
        return []

    return pairs


# TODO: Consider moving to amaterasu.base (e.g., dcc.skin).
def replace_influences(
    nodes: list[str],
    sources: list[str],
    destinations: list[str],
) -> bool:
    """Replaces or merges skin weights from source to destination influences.

    Supports full object and component selections. Automatically adds missing
    destination influences to affected skinClusters, temporarily unlocks
    involved influences during transfer, and leaves source influences at zero
    weight without removing them.

    Args:
        nodes (list[str]): Selected transform, shape, or component names.
        sources (list[str]): Source influence node names.
        destinations (list[str]): Destination influence node names.

    Returns:
        bool: True if at least one point was updated, False otherwise.
    """
    pairs: list[tuple[str, str]] = _resolve_influence_pairs(
        sources, destinations
    )
    if not pairs:
        return False

    points_by_shape: dict[str, list[str]] = _collect_points_by_shape(nodes)
    if not points_by_shape:
        _logger.error("No deformable objects or components found.")
        return False

    processed: bool = False
    added_any_influence: bool = False

    for shape, points in points_by_shape.items():
        skin_cluster: str = find_related_skin_cluster(shape)
        if not skin_cluster:
            _logger.warning("Could not find skinCluster: %s", shape)
            continue

        old_influences: list[str] = (
            cmds.skinCluster(skin_cluster, query=True, influence=True) or []  # type: ignore
        )
        if not old_influences:
            continue

        old_longs: list[str] = cmds.ls(*old_influences, long=True)
        old_long_to_idx: dict[str, int] = {
            long_name: idx for idx, long_name in enumerate(old_longs)
        }
        shape_pairs: list[tuple[str, str]] = [
            (src, dst) for src, dst in pairs if src in old_long_to_idx
        ]
        if not shape_pairs:
            continue

        point_weights: list[list[float]] = [
            cmds.skinPercent(skin_cluster, point, query=True, value=True)  # type: ignore
            for point in points
        ]
        active_pairs: list[tuple[str, str]] = [
            (src, dst)
            for src, dst in shape_pairs
            if any(
                weights[old_long_to_idx[src]] > 0.0 for weights in point_weights
            )
        ]
        if not active_pairs:
            continue

        missing_dsts: list[str] = list(
            dict.fromkeys(
                dst for _, dst in active_pairs if dst not in old_long_to_idx
            )
        )
        if missing_dsts:
            cmds.skinCluster(
                skin_cluster,
                edit=True,
                dropoffRate=4.0,
                useGeometry=True,
                polySmoothness=0,
                nurbsSamples=10,
                lockWeights=False,
                weight=0.0,
                addInfluence=missing_dsts,
            )
            added_any_influence = True

        current_influences: list[str] = (
            cmds.skinCluster(skin_cluster, query=True, influence=True) or []  # type: ignore
        )
        current_longs: list[str] = cmds.ls(*current_influences, long=True)
        long_to_infl: dict[str, str] = dict(
            zip(current_longs, current_influences)
        )

        involved_longs: list[str] = list(
            dict.fromkeys(
                [src for src, _ in active_pairs]
                + [dst for _, dst in active_pairs]
            )
        )
        locked_attrs: list[str] = []
        for infl_long in involved_longs:
            lock_attr: str = f"{infl_long}.lockInfluenceWeights"
            if cmds.objExists(lock_attr) and cmds.getAttr(lock_attr):
                locked_attrs.append(lock_attr)
                cmds.setAttr(lock_attr, False)

        orig_nw: int = cmds.getAttr(f"{skin_cluster}.nw")
        orig_envelope: float = cmds.getAttr(f"{skin_cluster}.envelope")
        cmds.setAttr(f"{skin_cluster}.nw", 0)
        cmds.setAttr(f"{skin_cluster}.envelope", 0)

        replaced_count: int = 0
        try:
            for point, weights in zip(points, point_weights):
                removed_sources: set[str] = set()
                added: dict[str, float] = {}
                for src_long, dst_long in active_pairs:
                    src_weight: float = weights[old_long_to_idx[src_long]]
                    if src_weight <= 0.0:
                        continue

                    removed_sources.add(src_long)
                    added[dst_long] = added.get(dst_long, 0.0) + src_weight

                if not removed_sources:
                    continue

                touched: list[str] = list(
                    dict.fromkeys([*removed_sources, *added.keys()])
                )
                transform_values: list[tuple[str, float]] = []
                for infl_long in touched:
                    base: float = (
                        0.0
                        if infl_long in removed_sources
                        else (
                            weights[old_long_to_idx[infl_long]]
                            if infl_long in old_long_to_idx
                            else 0.0
                        )
                    )
                    transform_values.append(
                        (
                            long_to_infl[infl_long],
                            base + added.get(infl_long, 0.0),
                        )
                    )

                cmds.skinPercent(
                    skin_cluster,
                    point,
                    normalize=False,
                    relative=False,
                    transformValue=transform_values,
                )
                replaced_count += 1

        finally:
            for lock_attr in locked_attrs:
                cmds.setAttr(lock_attr, True)

            cmds.setAttr(f"{skin_cluster}.envelope", orig_envelope)
            cmds.setAttr(f"{skin_cluster}.nw", orig_nw)

        if replaced_count:
            processed = True
            _logger.info(
                "Replaced influences on %d point(s): %s",
                replaced_count,
                shape,
            )

    if added_any_influence:
        refresh_paint_skin_weights_ui()

    return processed


# TODO: Consider moving to amaterasu.base (e.g., dcc.skin).
def _extract_weighted_points(
    sel_list: OpenMaya.MSelectionList,
    weights_by_shape: dict[str, dict[str, float]],
) -> None:
    """Extracts deformable components and soft selection weights from a list.

    Args:
        sel_list (OpenMaya.MSelectionList): Selection list from MRichSelection.
        weights_by_shape (dict[str, dict[str, float]]): Output mapping of
            full shape path to ``{component_name: soft_weight}``.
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
                u_idx: int
                v_idx: int
                u_idx, v_idx = fn_double.getElement(j)
                soft_w = fn_double.weight(j).influence if has_weights else 1.0
                if soft_w <= 0.0:
                    continue

                point = f"{shape_path}.cv[{u_idx}][{v_idx}]"
                shape_weights[point] = max(
                    shape_weights.get(point, 0.0), soft_w
                )

        elif api_type == OpenMaya.MFn.kLatticeComponent:
            fn_triple: OpenMaya.MFnTripleIndexedComponent = (
                OpenMaya.MFnTripleIndexedComponent(comp)
            )
            has_weights = fn_triple.hasWeights
            for j in range(fn_triple.elementCount):
                s_idx: int
                t_idx: int
                u_idx = 0
                s_idx, t_idx, u_idx = fn_triple.getElement(j)
                soft_w = fn_triple.weight(j).influence if has_weights else 1.0
                if soft_w <= 0.0:
                    continue

                point = f"{shape_path}.pt[{s_idx}][{t_idx}][{u_idx}]"
                shape_weights[point] = max(
                    shape_weights.get(point, 0.0), soft_w
                )


# TODO: Consider moving to amaterasu.base (e.g., dcc.skin).
def _collect_soft_selection_by_shape() -> dict[str, dict[str, float]]:
    """Collects deformable points and their soft selection weights per shape.

    Converts polygon edges, faces, UVs, and vertex-faces to vertices
    temporarily so Maya evaluates soft selection falloff identically to a
    vertex selection, then restores the original selection.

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

        if any(tag in item for tag in (".e[", ".f[", ".map[", ".vtxFace[")):
            poly_components.append(item)
        else:
            other_components.append(item)

    switched_selection: bool = False
    weights_by_shape: dict[str, dict[str, float]] = {}

    try:
        if poly_components:
            converted: list[str] = dcc.mesh.to_vertex(poly_components)
            targets: list[str] = list(
                dict.fromkeys(converted + other_components)
            )
            if not targets:
                return {}

            cmds.select(*targets, replace=True)
            switched_selection = True

        rich_sel: OpenMaya.MRichSelection = OpenMaya.MGlobal.getRichSelection()
        _extract_weighted_points(rich_sel.getSelection(), weights_by_shape)
        try:
            _extract_weighted_points(rich_sel.getSymmetry(), weights_by_shape)
        except RuntimeError:
            pass

    finally:
        if switched_selection:
            cmds.select(*original_selection, replace=True)

    return {
        shape: point_map
        for shape, point_map in weights_by_shape.items()
        if point_map
    }


# TODO: Consider moving to amaterasu.base (e.g., dcc.skin).
def _compute_soft_selection_weight_updates(
    weights: list[float],
    locked_flags: list[bool],
    target_idx: int,
    soft_weight: float,
    strength: float,
    mode: int,
) -> tuple[list[tuple[int, float]], bool]:
    """Computes weight updates for a single point from soft selection.

    Preserves other locked influences and rescales only active unlocked
    influences so unrelated zero-weight influences never receive leaked weight.

    Args:
        weights (list[float]): Current influence weight values for the point.
        locked_flags (list[bool]): Lock status corresponding to each influence.
        target_idx (int): Index of the target influence receiving weights.
        soft_weight (float): Soft selection falloff value (0.0 to 1.0).
        strength (float): Weight multiplier value (0.0 to 1.0).
        mode (int): Assignment mode (0: Replace, 1: Add).

    Returns:
        tuple[list[tuple[int, float]], bool]: A tuple containing:
            - List of (influence_index, new_weight) updates, or empty if no
              change is required.
            - True if the point was skipped because remaining weight could not
              be redistributed without leaking, False otherwise.
    """
    if soft_weight <= 0.0:
        return [], False

    delta: float = soft_weight * strength
    if mode == 1 and delta <= 0.0:
        return [], False

    other_locked_sum: float = 0.0
    other_unlocked: list[tuple[int, float]] = []
    for idx, (val, is_locked) in enumerate(zip(weights, locked_flags)):
        if idx == target_idx or val <= 0.0:
            continue

        if is_locked:
            other_locked_sum += val
        else:
            other_unlocked.append((idx, val))

    available: float = max(0.0, 1.0 - other_locked_sum)
    current_target: float = weights[target_idx]
    desired: float = (
        min(available, current_target + delta)
        if mode == 1
        else min(available, delta)
    )
    if abs(desired - current_target) <= 1e-7:
        return [], False

    remaining: float = max(0.0, available - desired)
    other_unlocked_sum: float = sum(val for _, val in other_unlocked)

    if remaining > 1e-6 and other_unlocked_sum <= 0.0:
        return [], True

    updates: list[tuple[int, float]] = [(target_idx, desired)]
    if other_unlocked:
        if remaining <= 0.0:
            for idx, _ in other_unlocked:
                updates.append((idx, 0.0))
        else:
            ordered_others: list[tuple[int, float]] = sorted(
                other_unlocked, key=lambda pair: pair[1], reverse=True
            )
            distributed: float = 0.0
            for idx, val in ordered_others[1:]:
                scaled: float = remaining * (val / other_unlocked_sum)
                distributed += scaled
                updates.append((idx, scaled))

            top_idx: int = ordered_others[0][0]
            updates.append((top_idx, max(0.0, remaining - distributed)))

    return updates, False


# TODO: Consider moving to amaterasu.base (e.g., dcc.skin).
def assign_soft_selection_weights(
    influence: str,
    mode: int = 0,
    weight: float = 1.0,
) -> bool:
    """Assigns skin weights to a target influence using soft selection falloff.

    Automatically adds the target influence to affected skinClusters if
    missing, preserves other locked influences without leaking to unrelated
    influences, and temporarily unlocks the target influence if locked.

    Args:
        influence (str): The target influence node name.
        mode (int, optional): Assignment mode (0: Replace, 1: Add).
            Defaults to 0.
        weight (float, optional): Weight multiplier applied to soft selection
            falloff values (0.0 to 1.0). Defaults to 1.0.

    Returns:
        bool: True if at least one point was updated, False otherwise.
    """
    matches: list[str] = (
        cmds.ls(influence, long=True) or [] if "." not in influence else []
    )
    if len(matches) != 1:
        _logger.error(
            "Target influence is missing or not unique: %s", influence
        )
        return False

    target_long: str = matches[0]
    weights_by_shape: dict[str, dict[str, float]] = (
        _collect_soft_selection_by_shape()
    )
    if not weights_by_shape:
        _logger.error("Select deformable components with soft selection.")
        return False

    processed: bool = False
    added_any_influence: bool = False

    for shape, point_weights in weights_by_shape.items():
        skin_cluster: str = find_related_skin_cluster(shape)
        if not skin_cluster:
            _logger.warning("Could not find skinCluster: %s", shape)
            continue

        influences: list[str] = (
            cmds.skinCluster(skin_cluster, query=True, influence=True) or []  # type: ignore
        )
        infl_longs: list[str] = (
            cmds.ls(*influences, long=True) if influences else []
        )
        if target_long not in infl_longs:
            cmds.skinCluster(
                skin_cluster,
                edit=True,
                dropoffRate=4.0,
                useGeometry=True,
                polySmoothness=0,
                nurbsSamples=10,
                lockWeights=False,
                weight=0.0,
                addInfluence=[target_long],
            )
            added_any_influence = True
            influences = (
                cmds.skinCluster(skin_cluster, query=True, influence=True) or []  # type: ignore
            )
            infl_longs = cmds.ls(*influences, long=True)

        if target_long not in infl_longs:
            continue

        target_idx: int = infl_longs.index(target_long)
        locked_flags: list[bool] = [
            bool(
                cmds.objExists(f"{infl}.lockInfluenceWeights")
                and cmds.getAttr(f"{infl}.lockInfluenceWeights")
            )
            for infl in influences
        ]

        target_lock_attr: str = f"{target_long}.lockInfluenceWeights"
        relock_target: bool = False
        if cmds.objExists(target_lock_attr) and cmds.getAttr(target_lock_attr):
            cmds.setAttr(target_lock_attr, False)
            relock_target = True

        orig_nw: int = cmds.getAttr(f"{skin_cluster}.nw")
        orig_envelope: float = cmds.getAttr(f"{skin_cluster}.envelope")
        cmds.setAttr(f"{skin_cluster}.nw", 0)
        cmds.setAttr(f"{skin_cluster}.envelope", 0)

        updated_count: int = 0
        skipped_count: int = 0
        try:
            for point, soft_w in point_weights.items():
                current_weights: list[float] = cmds.skinPercent(
                    skin_cluster, point, query=True, value=True
                )  # type: ignore
                updates: list[tuple[int, float]]
                skipped: bool
                updates, skipped = _compute_soft_selection_weight_updates(
                    current_weights,
                    locked_flags,
                    target_idx,
                    soft_w,
                    weight,
                    mode,
                )
                if skipped:
                    skipped_count += 1
                    continue

                if not updates:
                    continue

                transform_values: list[tuple[str, float]] = [
                    (influences[idx], val) for idx, val in updates
                ]
                cmds.skinPercent(
                    skin_cluster,
                    point,
                    normalize=False,
                    relative=False,
                    transformValue=transform_values,
                )
                updated_count += 1

        finally:
            if relock_target:
                cmds.setAttr(target_lock_attr, True)

            cmds.setAttr(f"{skin_cluster}.envelope", orig_envelope)
            cmds.setAttr(f"{skin_cluster}.nw", orig_nw)

        if skipped_count:
            _logger.warning(
                "Skipped %d point(s) with no unlocked fallback influence: %s",
                skipped_count,
                shape,
            )

        if updated_count:
            processed = True
            _logger.info(
                "Assigned soft selection weights to %d point(s): %s -> %s",
                updated_count,
                influence,
                shape,
            )

    if added_any_influence:
        refresh_paint_skin_weights_ui()

    return processed


def _sanitize_filename(node: str) -> str:
    """Converts a Maya node path into a filesystem-safe base filename.

    Args:
        node (str): The DAG path or node name.

    Returns:
        str: A sanitized filename without hierarchy or namespace separators.
    """
    return node.split("|")[-1].replace(":", "_")


def import_export_dir() -> str:
    """Returns the default data directory for importing and exporting weights.

    Returns:
        str: The absolute path to the current workspace's data directory.
    """
    project_dir: str = dcc.project.get_workspace()
    return os.path.abspath(os.path.join(project_dir, "data"))


def _split_transfer_destinations(
    dsts: list[str],
) -> tuple[list[str], dict[str, list[str]]]:
    """Splits destination entries into full transforms and per-shape points.

    Args:
        dsts (list[str]): Destination transform, shape, or component names
            (compressed ranges such as ``mesh.vtx[0:10]`` are supported).

    Returns:
        tuple[list[str], dict[str, list[str]]]: A tuple of:
            - Deduplicated list of full-object transform paths.
            - Mapping of full shape paths to flattened component lists.
    """
    full_objects: list[str] = []
    component_items: list[str] = []

    for item in dsts:
        expanded: list[str] = cmds.ls(item, flatten=True)
        if not expanded:
            _logger.warning("Destination not found: %s", item)
            continue

        for entry in expanded:
            if "." in entry:
                component_items.append(entry)
            else:
                full_objects.append(entry)

    unique_objects: list[str] = list(dict.fromkeys(full_objects))
    points_by_shape: dict[str, list[str]] = (
        _collect_points_by_shape(component_items) if component_items else {}
    )
    return unique_objects, points_by_shape


def _extract_vertex_indices(points: list[str]) -> set[int]:
    """Extracts integer vertex indices from poly vertex component names.

    Args:
        points (list[str]): Flattened component names.

    Returns:
        set[int]: Set of vertex indices.
    """
    indices: set[int] = set()
    for point in points:
        if ".vtx[" not in point:
            continue

        idx: int = dcc.mesh.get_index(point)
        if idx >= 0:
            indices.add(idx)

    return indices


def select_masked_transfer_vertices(
    srcs: list[str],
    dsts: list[str],
    threshold: float,
) -> list[str]:
    """Selects destination vertices that fall within the proximity threshold.

    Supports both full object and component destinations. When components are
    specified, restricts matches to vertices within those components.

    Args:
        srcs (list[str]): Source transform node names.
        dsts (list[str]): Destination transform or component names.
        threshold (float): Maximum world-space distance to include a vertex.

    Returns:
        list[str]: Selected destination vertex component names.
    """
    full_objects, points_by_shape = _split_transfer_destinations(dsts)
    if not full_objects and not points_by_shape:
        _logger.error("No valid destination objects or components found.")
        return []

    valid_srcs: list[str] = []
    for src in srcs:
        src_shapes: list[str] = (
            cmds.listRelatives(src, shapes=True, noIntermediate=True, path=True)
            or []
        )
        if src_shapes and cmds.nodeType(src_shapes[0]) == "mesh":
            valid_srcs.append(src)

    matched_vertices: list[str] = []
    for dst in full_objects:
        dst_shapes: list[str] = (
            cmds.listRelatives(dst, shapes=True, noIntermediate=True, path=True)
            or []
        )
        if not dst_shapes or cmds.nodeType(dst_shapes[0]) != "mesh":
            _logger.warning("Destination has no mesh shape: %s", dst)
            continue

        for src in valid_srcs:
            matched_vertices.extend(closest_vertex_ids(src, dst, threshold))

    for shape, points in points_by_shape.items():
        if cmds.nodeType(shape) != "mesh":
            _logger.warning("Proximity transfer requires a mesh: %s", shape)
            continue

        parents: list[str] = (
            cmds.listRelatives(shape, parent=True, fullPath=True) or []
        )
        if not parents:
            continue

        allowed_indices: set[int] = _extract_vertex_indices(points)
        if not allowed_indices:
            continue

        for src in valid_srcs:
            for vtx in closest_vertex_ids(src, parents[0], threshold):
                if dcc.mesh.get_index(vtx) in allowed_indices:
                    matched_vertices.append(vtx)

    unique_vertices: list[str] = list(dict.fromkeys(matched_vertices))
    if not unique_vertices:
        cmds.select(clear=True)
        _logger.info("No vertices within threshold.")
        return []

    cmds.select(*unique_vertices, replace=True)
    _logger.info("Selected %d target vertex(es).", len(unique_vertices))
    return unique_vertices


def transfer_skin_weight(src: str, dsts: list[str]) -> bool:
    """Transfers skin weights from a source object to destinations.

    Supports both full transform objects and component selections (vertices,
    edges, faces, CVs, lattice points). Automatically binds unbound targets.

    Args:
        src (str): The source skinned transform node name.
        dsts (list[str]): Destination transform or component names.

    Returns:
        bool: True if the transfer succeeded, False otherwise.
    """
    shapes: list[str] = (
        cmds.listRelatives(src, shapes=True, noIntermediate=True, path=True)
        or []
    )
    if not shapes:
        _logger.error("Source object has no shape node: %s", src)
        return False

    src_skin_cluster: str = find_related_skin_cluster(shapes[0])
    if not src_skin_cluster:
        _logger.error("Source object has no skinCluster: %s", src)
        return False

    full_objects, points_by_shape = _split_transfer_destinations(dsts)
    if not full_objects and not points_by_shape:
        _logger.error("No valid destination objects or components found.")
        return False

    original_selection: list[str] = cmds.ls(selection=True)
    processed: bool = False

    try:
        for dst in full_objects:
            dst_skin_cluster: str = _ensure_destination_skin_cluster(
                src_skin_cluster, dst
            )
            if not dst_skin_cluster:
                continue

            cmds.copySkinWeights(
                sourceSkin=src_skin_cluster,
                destinationSkin=dst_skin_cluster,
                surfaceAssociation="closestPoint",
                influenceAssociation=["name", "closestJoint", "oneToOne"],
                normalize=True,
                noMirror=True,
            )
            processed = True
            _logger.info("Transferred skin weights: %s -> %s", src, dst)

        for shape, points in points_by_shape.items():
            parents: list[str] = (
                cmds.listRelatives(shape, parent=True, fullPath=True) or []
            )
            if not parents:
                continue

            dst_skin_cluster = _ensure_destination_skin_cluster(
                src_skin_cluster, parents[0]
            )
            if not dst_skin_cluster:
                continue

            cmds.select(src, *points, replace=True)
            cmds.copySkinWeights(
                surfaceAssociation="closestPoint",
                influenceAssociation=["name", "closestJoint", "oneToOne"],
                normalize=True,
                noMirror=True,
            )
            processed = True
            _logger.info(
                "Transferred component skin weights: %s -> %s (%d point(s))",
                src,
                shape,
                len(points),
            )

    finally:
        if original_selection:
            cmds.select(*original_selection, replace=True)
        else:
            cmds.select(clear=True)

    return processed


def masked_transfer_skin_weight(
    srcs: list[str],
    dsts: list[str],
    threshold: float,
) -> bool:
    """Transfers skin weights only to vertices within a proximity threshold.

    Supports both full object and component destinations. Uses component
    selection without sourceSkin/destinationSkin flags so Maya restricts
    copySkinWeights strictly to the masked destination vertices.

    Args:
        srcs (list[str]): Source skinned transform node names.
        dsts (list[str]): Destination transform or component names.
        threshold (float): Maximum distance from a source surface to include
            a destination vertex.

    Returns:
        bool: True if at least one transfer occurred, False otherwise.
    """
    full_objects, points_by_shape = _split_transfer_destinations(dsts)
    if not full_objects and not points_by_shape:
        _logger.error("No valid destination objects or components found.")
        return False

    original_selection: list[str] = cmds.ls(selection=True)
    processed: bool = False

    targets: list[tuple[str, set[int] | None]] = []
    for dst in full_objects:
        dst_shapes: list[str] = (
            cmds.listRelatives(dst, shapes=True, noIntermediate=True, path=True)
            or []
        )
        if not dst_shapes or cmds.nodeType(dst_shapes[0]) != "mesh":
            _logger.warning("Destination has no mesh shape: %s", dst)
            continue
        targets.append((dst, None))

    for shape, points in points_by_shape.items():
        if cmds.nodeType(shape) != "mesh":
            _logger.warning("Proximity transfer requires a mesh: %s", shape)
            continue

        parents: list[str] = (
            cmds.listRelatives(shape, parent=True, fullPath=True) or []
        )
        if not parents:
            continue

        point_indices: set[int] = _extract_vertex_indices(points)
        if point_indices:
            targets.append((parents[0], point_indices))

    if not targets:
        return False

    try:
        cmds.select(clear=True)
        for src in srcs:
            src_shapes: list[str] = (
                cmds.listRelatives(
                    src, shapes=True, noIntermediate=True, path=True
                )
                or []
            )
            if not src_shapes or cmds.nodeType(src_shapes[0]) != "mesh":
                continue

            src_skin_cluster: str = find_related_skin_cluster(src_shapes[0])
            if not src_skin_cluster:
                _logger.warning("Source object has no skinCluster: %s", src)
                continue

            for dst_node, allowed_indices in targets:
                masked_vertices: list[str] = closest_vertex_ids(
                    src, dst_node, threshold
                )
                if allowed_indices is not None:
                    masked_vertices = [
                        vtx
                        for vtx in masked_vertices
                        if dcc.mesh.get_index(vtx) in allowed_indices
                    ]

                if not masked_vertices:
                    _logger.info(
                        "No vertices within threshold: %s -> %s", src, dst_node
                    )
                    continue

                dst_skin_cluster: str = _ensure_destination_skin_cluster(
                    src_skin_cluster, dst_node
                )
                if not dst_skin_cluster:
                    continue

                cmds.select(src, *masked_vertices, replace=True)
                cmds.copySkinWeights(
                    surfaceAssociation="closestPoint",
                    influenceAssociation=["name", "closestJoint", "oneToOne"],
                    normalize=True,
                    noMirror=True,
                )
                processed = True
                _logger.info(
                    "Masked transfer skin weights: %s -> %s", src, dst_node
                )

    finally:
        if original_selection:
            cmds.select(*original_selection, replace=True)
        else:
            cmds.select(clear=True)

    return processed


def mirror_skin_weight(
    src: str,
    dst: str,
    across: int,
    direction: bool,
) -> bool:
    """Mirrors skin weights from a source object to a destination object.

    Automatically binds the destination object using the source skinCluster
    settings if it is not yet bound.

    Args:
        src (str): The source skinned transform node name.
        dst (str): The destination transform node name.
        across (int): The mirror plane index (0: XY, 1: YZ, 2: XZ).
        direction (bool): True to mirror from positive to negative, False for
            negative to positive.

    Returns:
        bool: True if mirroring succeeded, False otherwise.
    """
    original_selection: list[str] = cmds.ls(selection=True)

    src_shapes: list[str] = (
        cmds.listRelatives(src, shapes=True, noIntermediate=True, path=True)
        or []
    )
    if not src_shapes:
        return False

    src_skin_cluster: str = find_related_skin_cluster(src_shapes[0])
    if not src_skin_cluster:
        _logger.error("Source object has no skinCluster: %s", src)
        return False

    dst_shapes: list[str] = (
        cmds.listRelatives(dst, shapes=True, noIntermediate=True, path=True)
        or []
    )
    if not dst_shapes:
        return False

    dst_skin_cluster: str = find_related_skin_cluster(dst_shapes[0])
    if not dst_skin_cluster:
        dst_skin_cluster = _ensure_destination_skin_cluster(
            src_skin_cluster, dst
        )
        if not dst_skin_cluster:
            return False

    cmds.copySkinWeights(
        sourceSkin=src_skin_cluster,
        destinationSkin=dst_skin_cluster,
        mirrorMode=MIRROR_MODES[across],
        mirrorInverse=(not direction),
        surfaceAssociation="closestPoint",
        influenceAssociation=["label", "closestJoint", "oneToOne"],
        normalize=True,
        noMirror=False,
    )

    _logger.info("Mirrored skin weights: %s -> %s", src, dst)

    if original_selection:
        cmds.select(*original_selection, replace=True)

    return True


def mirror_component_skin_weights(
    components: list[str],
    across: int,
    direction: bool,
    src: str | None = None,
) -> bool:
    """Mirrors skin weights on the specified deformable components.

    Supports vertex, edge, face, CV, and lattice point selections. When a
    source transform is provided, mirrors weights from the source object onto
    the selected components and automatically binds unbound destinations.

    Args:
        components (list[str]): Selected component names to mirror.
        across (int): The mirror plane index (0: XY, 1: YZ, 2: XZ).
        direction (bool): True to mirror from positive to negative, False for
            negative to positive.
        src (str | None, optional): Optional source transform node name for
            cross-mesh component mirroring. Defaults to None.

    Returns:
        bool: True if at least one shape was processed, False otherwise.
    """
    points_by_shape: dict[str, list[str]] = _collect_points_by_shape(components)
    if not points_by_shape:
        _logger.error("No deformable components found to mirror.")
        return False

    src_shape: str = ""
    src_skin_cluster: str = ""
    if src:
        src_shapes: list[str] = (
            cmds.listRelatives(
                src, shapes=True, noIntermediate=True, fullPath=True
            )
            or []
        )
        if not src_shapes:
            _logger.error("Source object has no shape node: %s", src)
            return False

        src_shape = src_shapes[0]
        src_skin_cluster = find_related_skin_cluster(src_shape)
        if not src_skin_cluster:
            _logger.error("Source object has no skinCluster: %s", src)
            return False

    original_selection: list[str] = cmds.ls(selection=True)
    processed: bool = False

    try:
        for shape, points in points_by_shape.items():
            dst_skin_cluster: str = find_related_skin_cluster(shape)
            if not dst_skin_cluster:
                if not src_skin_cluster:
                    _logger.warning("Could not find skinCluster: %s", shape)
                    continue

                parents: list[str] = (
                    cmds.listRelatives(shape, parent=True, fullPath=True) or []
                )
                if not parents:
                    continue

                dst_skin_cluster = _ensure_destination_skin_cluster(
                    src_skin_cluster, parents[0]
                )
                if not dst_skin_cluster:
                    continue

            if src and shape != src_shape:
                cmds.select(src, *points, replace=True)
            else:
                cmds.select(*points, replace=True)

            cmds.copySkinWeights(
                mirrorMode=MIRROR_MODES[across],
                mirrorInverse=(not direction),
                surfaceAssociation="closestPoint",
                influenceAssociation=["label", "closestJoint", "oneToOne"],
                normalize=True,
                noMirror=False,
            )
            processed = True
            _logger.info(
                "Mirrored component skin weights: %s > %s", src or shape, shape
            )

    finally:
        if original_selection:
            cmds.select(*original_selection, replace=True)

        else:
            cmds.select(clear=True)

    return processed


def remove_unused_influences(nodes: list[str]) -> None:
    """Removes unused influences from the skinClusters of the specified nodes.

    Args:
        nodes (list[str]): Transform node names to clean up.
    """
    removed: bool = False
    for node in nodes:
        skin_cluster: str = find_related_skin_cluster(node)
        if not skin_cluster:
            continue

        unused: list[str] = unused_influences(skin_cluster)
        if not unused:
            continue

        removed = True
        cmds.skinCluster(skin_cluster, edit=True, removeInfluence=unused)
        _logger.info("Removed unused influences: %s (%s)", skin_cluster, node)

    if removed:
        cmds.flushUndo()


def import_skin_weights(node: str, filename: str) -> bool:
    """Imports skin weight data from a JSON file onto the specified node.

    Args:
        node (str): The destination transform node name.
        filename (str): The path to the skin weight data (.swd) file.

    Returns:
        bool: True if the import succeeded, False otherwise.
    """
    try:
        with open(filename, "r", encoding="utf-8") as file_obj:
            data: dict[str, Any] = json.load(file_obj)

    except (OSError, json.JSONDecodeError):
        _logger.error("Failed to read file: %s", filename)
        return False

    skin_cluster_data: dict[str, Any] = data["skinCluster"]
    joints: list[str] = data["joints"]
    weight_data: list[list[float]] = data["weight"]

    shapes: list[str] = (
        cmds.listRelatives(node, shapes=True, noIntermediate=True, path=True)
        or []
    )
    if not shapes:
        _logger.error("Failed to find shape node: %s", node)
        return False

    points: list[str] = _get_deformable_points(shapes[0])
    if not points:
        _logger.error("Unsupported object type: %s", node)
        return False

    if len(points) != len(weight_data):
        _logger.error(
            "Point count mismatch for %s (expected %d, got %d).",
            node,
            len(weight_data),
            len(points),
        )
        return False

    for joint in joints:
        if not cmds.objExists(joint):
            _logger.error("Joint does not exist: %s", joint)
            return False

    skin_cluster: str = find_related_skin_cluster(shapes[0])
    if not skin_cluster:
        temp: list[str] = cmds.skinCluster(
            node,  # type: ignore
            joints,  # type: ignore
            obeyMaxInfluences=skin_cluster_data["maintainMaxInfluences"],
            maximumInfluences=skin_cluster_data["maxInfluences"],
            dropoffRate=skin_cluster_data["dropoffRate"],
            skinMethod=skin_cluster_data["skinningMethod"],
            normalizeWeights=skin_cluster_data["normalizeWeights"],
            toSelectedBones=True,
        )
        skin_cluster = temp[0]

    else:
        temp = cmds.skinCluster(skin_cluster, query=True, influence=True) or []  # type: ignore
        existing: set[str] = (
            set(cmds.ls(*temp, long=True) or []) if temp else set()
        )
        required: set[str] = (
            set(cmds.ls(*joints, long=True)) if joints else set()
        )
        missing: list[str] = list(required - existing)
        if missing:
            cmds.skinCluster(
                skin_cluster,
                edit=True,
                lockWeights=False,
                weight=0.0,
                addInfluence=missing,
            )

    all_influences: list[str] = (
        cmds.skinCluster(skin_cluster, query=True, influence=True) or []  # type: ignore
    )
    locked_attrs: list[str] = []
    for infl in all_influences:
        lock_attr: str = f"{infl}.lockInfluenceWeights"
        if cmds.objExists(lock_attr) and cmds.getAttr(lock_attr):
            locked_attrs.append(lock_attr)
            cmds.setAttr(lock_attr, False)

    cmds.setAttr(f"{skin_cluster}.nw", 0)
    cmds.setAttr(f"{skin_cluster}.envelope", 0)
    try:
        for point, weights in zip(points, weight_data):
            cmds.skinPercent(
                skin_cluster,
                point,
                relative=False,
                transformValue=list(zip(joints, weights)),
            )
    finally:
        for lock_attr in locked_attrs:
            cmds.setAttr(lock_attr, True)

        cmds.setAttr(f"{skin_cluster}.envelope", 1)
        cmds.setAttr(
            f"{skin_cluster}.nw", skin_cluster_data["normalizeWeights"]
        )

    return True


def export_skin_weights(node: str, filename: str) -> bool:
    """Exports skin weight data from the specified node to a JSON file.

    Args:
        node (str): The source skinned transform node name.
        filename (str): The output file path (.swd).

    Returns:
        bool: True if the export succeeded, False otherwise.
    """
    shapes: list[str] = (
        cmds.listRelatives(node, shapes=True, noIntermediate=True, path=True)
        or []
    )
    if not shapes:
        _logger.error("Failed to find shape node: %s", node)
        return False

    skin_cluster: str = find_related_skin_cluster(shapes[0])
    if not skin_cluster:
        _logger.error("Could not find skinCluster: %s", node)
        return False

    skin_cluster_data: dict[str, Any] = {
        "skinningMethod": cmds.getAttr(f"{skin_cluster}.skm"),
        "dropoffRate": cmds.getAttr(f"{skin_cluster}.dr"),
        "maintainMaxInfluences": cmds.getAttr(f"{skin_cluster}.mmi"),
        "maxInfluences": cmds.getAttr(f"{skin_cluster}.mi"),
        "bindMethod": cmds.getAttr(f"{skin_cluster}.bm"),
        "normalizeWeights": cmds.getAttr(f"{skin_cluster}.nw"),
    }

    joints: list[str] = (
        cmds.skinCluster(skin_cluster, query=True, influence=True) or []  # type: ignore
    )
    points: list[str] = _get_deformable_points(shapes[0])
    if not points:
        _logger.error("Unsupported object type for export: %s", node)
        return False

    weight_data: list[list[float]] = []
    position_data: list[list[float]] = []
    for point in points:
        data: list[float] = cmds.skinPercent(
            skin_cluster, point, query=True, value=True
        )  # type: ignore
        weight_data.append(data)

        position: list[float] = cmds.pointPosition(point, world=True)
        position_data.append(position)

    write_data: dict[str, Any] = {
        "skinCluster": skin_cluster_data,
        "joints": joints,
        "weight": weight_data,
        "position": position_data,
    }

    try:
        with open(filename, "w", encoding="utf-8") as file_obj:
            json.dump(write_data, file_obj, indent=4)

    except OSError:
        _logger.error("Failed to write file: %s", filename)
        return False

    return True


def main(unique_id: str = "") -> None:
    """Initializes and displays the main application window.

    Args:
        unique_id (str, optional): A unique identifier for restoring
            window states. Defaults to "".
    """
    window: MainWindow = MainWindow(unique_id=unique_id)
    window.show()
