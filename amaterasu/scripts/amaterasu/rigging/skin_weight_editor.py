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

import os
from typing import Any

from maya import cmds, mel

from amaterasu.base import dcc, framework, utils, widgets
from amaterasu.base.qt import QtCore, QtWidgets

__product__: str = "Skin Weight Editor"
__version__: str = "1.50"
_logger: utils.Logger = utils.get_logger(__product__)

ICON_SIZE: QtCore.QSize = QtCore.QSize(24, 24)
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
        self.__across.addItems(dcc.skin.MIRROR_MODES)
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

        influences: list[str] = dcc.skin.bound_influences(selection)
        if not influences:
            _logger.warning("No bound influences found for selection.")
        else:
            cmds.select(*influences, replace=True)

    @dcc.undo
    def lock_influences(self) -> None:
        """Locks influence weights for selected targets or all scene joints."""
        selection: list[str] = cmds.ls(selection=True)
        result: bool = dcc.skin.set_influences_locked(True, selection or None)
        if not result:
            _logger.warning("No joints or skinned objects found in selection.")

        dcc.refresh_paint_skin_weights_ui()

    @dcc.undo
    def unlock_influences(self) -> None:
        """Unlocks influence weights for selected targets or all joints."""
        selection: list[str] = cmds.ls(selection=True)
        result: bool = dcc.skin.set_influences_locked(False, selection or None)
        if not result:
            _logger.warning("No joints or skinned objects found in selection.")

        dcc.refresh_paint_skin_weights_ui()

    @dcc.undo
    def invert_influences_lock(self) -> None:
        """Inverts influence weight locks for selected targets or all joints."""
        selection: list[str] = cmds.ls(selection=True)
        result: bool = dcc.skin.invert_influences_lock(selection or None)
        if not result:
            _logger.warning("No joints or skinned objects found in selection.")

        dcc.refresh_paint_skin_weights_ui()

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

        reply: QtWidgets.QMessageBox.StandardButton = (
            QtWidgets.QMessageBox.warning(
                self,
                __product__,
                "This action cannot be undone.",
                QtWidgets.QMessageBox.StandardButton.Ok
                | QtWidgets.QMessageBox.StandardButton.Cancel,
            )
        )
        if reply != QtWidgets.QMessageBox.StandardButton.Ok:
            return

        result: utils.Result = dcc.skin.remove_unused_influences(selection)
        result.log(_logger)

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

        result: utils.Result = dcc.skin.average_skin_weights(selection)
        result.log(_logger)

    @dcc.undo
    def go_to_bind_pose(self) -> None:
        """Restores the bind pose for selected joints or skinned objects."""
        selection: list[str] = cmds.ls(selection=True)
        if not selection:
            _logger.error("Select joints or skinned objects to restore pose.")
            return

        result: bool = dcc.skin.go_to_bind_pose(selection)
        if not result:
            _logger.error("No joints or skinned objects found in selection.")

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

        result: utils.Result = dcc.skin.import_skin_weights(
            selection[0],
            filename,
        )
        result.log(_logger)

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

        result: utils.Result = utils.Result()
        for node in selection:
            safe_name: str = _sanitize_filename(node)
            filename: str = os.path.join(dirname, f"{safe_name}.swd")
            if not os.path.exists(filename):
                result.add_failure(node, "Could not find weight data.")
                continue

            r: utils.Result = dcc.skin.import_skin_weights(node, filename)
            result.merge(r)

        result.log(_logger)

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

        result: utils.Result = dcc.skin.export_skin_weights(
            selection[0],
            filename,
        )
        result.log(_logger)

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

        result: utils.Result = utils.Result()
        for node in selection:
            safe_name: str = _sanitize_filename(node)
            filename: str = os.path.join(dirname, f"{safe_name}.swd")
            r: utils.Result = dcc.skin.export_skin_weights(node, filename)
            result.merge(r)

        result.log(_logger)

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
        result: utils.DataResult[list[str]] = dcc.skin.masked_transfer_vertices(
            sources,
            destinations,
            settings.threshold.value(),
        )
        if not result.value():
            cmds.select(clear=True)
            result.log(_logger)
        else:
            cmds.select(*result.value(), replace=True)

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
            result: utils.Result = dcc.skin.transfer_skin_weight(
                sources[0],
                destinations,
            )

        else:
            result = dcc.skin.masked_transfer_skin_weight(
                sources,
                destinations,
                settings.threshold.value(),
            )

        result.log(_logger)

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
            result: utils.Result = dcc.skin.mirror_component_skin_weights(
                components, across, direction, src=src_override
            )
            result.log(_logger)
            return

        transforms = cmds.ls(selection=True, exactType="transform")
        if not transforms:
            _logger.error("Select at least one skinned object to mirror.")
            return

        src: str = transforms[0]
        dst: str = transforms[1] if len(transforms) > 1 else transforms[0]
        result = dcc.skin.mirror_skin_weight(
            src,
            dst,
            across,
            direction,
        )
        result.log(_logger)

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
        result: utils.Result = dcc.skin.round_skin_weights(
            selection,
            settings.round_decimals.value(),
        )
        result.log(_logger)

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
        result: utils.DataResult[list[str]] = dcc.skin.exceeding_max_influences(
            selection, limit
        )
        if not result.value():
            cmds.select(clear=True)
            result.log(_logger)
        else:
            cmds.select(*result.value(), replace=True)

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
        result: utils.Result = dcc.skin.limit_max_influences(selection, limit)
        result.log(_logger)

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

        result: utils.Result = dcc.skin.replace_influences(
            selection,
            sources,
            destinations,
        )
        result.log(_logger)
        dcc.refresh_paint_skin_weights_ui()

    @dcc.undo
    def apply_soft_selection_weights(self) -> None:
        """Validates inputs and assigns weights from soft selection."""
        self.save_settings()

        influence: str = self.__soft_selection_weight.influence()
        if not influence:
            _logger.error("Specify a target influence.")
            return

        settings: Settings = self.tool_settings()
        result: utils.Result = dcc.skin.assign_soft_selection_weights(
            influence,
            mode=settings.soft_select_mode.value(),
            weight=settings.soft_select_weight.value(),
        )
        result.log(_logger)
        dcc.refresh_paint_skin_weights_ui()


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


def main(unique_id: str = "") -> None:
    """Initializes and displays the main application window.

    Args:
        unique_id (str, optional): A unique identifier for restoring
            window states. Defaults to "".
    """
    window: MainWindow = MainWindow(unique_id=unique_id)
    window.show()
