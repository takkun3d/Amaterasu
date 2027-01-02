# Copyright (c) 2014-2027 takkun (takkun3d). Released under the MIT License.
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
"""Provides tools to create, edit, and mirror rigging controllers in Maya."""

from __future__ import annotations

import pathlib
from functools import partial

from maya import cmds
from maya.api import OpenMaya

from amaterasu import env
from amaterasu.base import dcc, framework, utils, widgets
from amaterasu.base.qt import QtCore, QtGui, QtWidgets

__product__: str = "Create Controller"
__version__: str = "1.20"
_logger: utils.Logger = utils.get_logger(__product__)

SYSTEM_PRESET_DIR: pathlib.Path = env.RESOURCE_PATH / "controller"
USER_PRESET_DIR: pathlib.Path = env.USER_DATA_DIR / "create_controller"

ICON_SIZE: QtCore.QSize = QtCore.QSize(32, 32)
GRID_SIZE: QtCore.QSize = QtCore.QSize(35, 35)
TOOLBAR_ICON_SIZE: QtCore.QSize = QtCore.QSize(20, 20)
FAVORITE_BADGE_SIZE: QtCore.QSize = QtCore.QSize(12, 12)
COLOR_BUTTON_SIZE: QtCore.QSize = QtCore.QSize(70, 16)
COLOR_ACTION_BUTTON_SIZE: QtCore.QSize = QtCore.QSize(60, 20)
DEFAULT_NAME: str = "controller"

ICON_STAR_ON: str = "view/a_star_on.png"
ICON_STAR_OFF: str = "view/a_star_off.png"
ICON_STAR_HOLD: str = "view/a_star_hold.png"
ICON_ADD: str = "view/a_add.png"

USER_BADGE_SIZE: int = 12
USER_BADGE_LABEL: str = "U"

FILTER_ALL: int = 0
FILTER_SYSTEM: int = 1
FILTER_USER: int = 2
SOURCE_FILTERS: tuple[str, ...] = ("All", "System", "User")

ROLE_PRESET_ID: int = int(QtCore.Qt.ItemDataRole.UserRole)
ROLE_PRESET_NAME: int = ROLE_PRESET_ID + 1
ROLE_PRESET_IS_USER: int = ROLE_PRESET_ID + 2
ROLE_PRESET_IS_FAVORITE: int = ROLE_PRESET_ID + 3

PLACEMENT_CENTER: int = 0
PLACEMENT_EACH: int = 1
PLACEMENT_MODES: tuple[str, ...] = ("Center", "Each")

ORIENTATION_WORLD: int = 0
ORIENTATION_TARGET: int = 1
ORIENTATION_MODES: tuple[str, ...] = ("World", "Target")

UTILITY_ICON_SIZE: QtCore.QSize = QtCore.QSize(24, 24)
QUICK_SCALE_FACTOR: float = 1.1

ICON_SCALE_DOWN: str = "a_scale_down.png"
ICON_SCALE_UP: str = "a_scale_up.png"
ICON_ROTATE_X: str = "a_rotate_x.png"
ICON_ROTATE_Y: str = "a_rotate_y.png"
ICON_ROTATE_Z: str = "a_rotate_z.png"

COLOR_MODE_INDEX: int = 0
COLOR_MODE_RGB: int = 1
COLOR_MODES: tuple[str, ...] = ("Index", "RGB")

MIRROR_PLANES: tuple[str, ...] = ("XY", "YZ", "XZ")
MIRROR_FUNCTION_BEHAVIOR: int = 0
MIRROR_FUNCTION_ORIENTATION: int = 1
MIRROR_FUNCTIONS: tuple[str, ...] = ("Behavior", "Orientation")


class Settings(framework.ToolSettings):
    """Settings for the Create Controller tool.

    Attributes:
        window_geo (framework.Variant[str]): The saved window geometry.
        current_tab (framework.Variant[int]): The index of the active tab.
        shape (framework.Variant[str]): The selected controller shape preset
            identifier.
        source_filter (framework.Variant[int]): Source filter index
            (0: All, 1: System, 2: User).
        favorites_only (framework.Variant[bool]): Whether to filter the preset
            list to favorites only.
        favorites (framework.Variant[list[str]]): List of favorited preset
            identifiers.
        placement (framework.Variant[int]): Placement mode when creating
            controllers from selection (0: Center, 1: Each).
        orientation (framework.Variant[int]): Orientation mode when creating
            controllers from selection (0: World, 1: Target).
        radius (framework.Variant[float]): Uniform scale factor applied to
            controller curve CVs.
        offset_count (framework.Variant[int]): Number of nested offset null
            transforms created above each controller.
        line_width (framework.Variant[float]): Viewport line width to apply to
            controller curves.
        line_color_mode (framework.Variant[int]): Drawing color mode index
            (0: Index, 1: RGB).
        line_color (framework.Variant[list[float]]): RGB wireframe override
            color in [0.0, 1.0] range.
        outliner_color (framework.Variant[list[float]]): RGB Outliner override
            color in [0.0, 1.0] range.
        mirror_across (framework.Variant[int]): The mirror plane index
            (0: XY, 1: YZ, 2: XZ).
        mirror_function (framework.Variant[int]): The mirror function index
            (0: Behavior, 1: Orientation).
        mirror_search (framework.Variant[str]): Substring to search for when
            resolving or naming mirrored controllers.
        mirror_replace (framework.Variant[str]): Replacement substring when
            resolving or naming mirrored controllers.
    """

    window_geo: framework.Variant[str] = framework.Variant("")
    current_tab: framework.Variant[int] = framework.Variant(0)
    shape: framework.Variant[str] = framework.Variant("")
    source_filter: framework.Variant[int] = framework.Variant(FILTER_ALL)
    favorites_only: framework.Variant[bool] = framework.Variant(False)
    favorites: framework.Variant[list[str]] = framework.Variant([])
    placement: framework.Variant[int] = framework.Variant(PLACEMENT_CENTER)
    orientation: framework.Variant[int] = framework.Variant(ORIENTATION_TARGET)
    radius: framework.Variant[float] = framework.Variant(1.0)
    offset_count: framework.Variant[int] = framework.Variant(0)
    line_width: framework.Variant[float] = framework.Variant(2.0)
    line_color_mode: framework.Variant[int] = framework.Variant(COLOR_MODE_RGB)
    line_color: framework.Variant[list[float]] = framework.Variant(
        [0.0, 0.275, 0.098]
    )
    outliner_color: framework.Variant[list[float]] = framework.Variant(
        [1.0, 0.0, 0.0]
    )
    mirror_across: framework.Variant[int] = framework.Variant(1)
    mirror_function: framework.Variant[int] = framework.Variant(
        MIRROR_FUNCTION_BEHAVIOR
    )
    mirror_search: framework.Variant[str] = framework.Variant("_L_")
    mirror_replace: framework.Variant[str] = framework.Variant("_R_")


class ShapeListWidget(QtWidgets.QWidget):
    """Widget for browsing, filtering, and managing controller shape presets.

    Attributes:
        save_preset_requested (QtCore.Signal): Emitted when the user requests
            saving the currently selected curve as a new preset.
        toggle_favorite_requested (QtCore.Signal): Emitted with the preset ID
            when the user toggles favorite status.
        rename_preset_requested (QtCore.Signal): Emitted with the preset ID
            when the user requests renaming a user preset.
        overwrite_preset_requested (QtCore.Signal): Emitted with the preset ID
            when the user requests overwriting a user preset.
        delete_preset_requested (QtCore.Signal): Emitted with the preset ID
            when the user requests deleting a user preset.
    """

    save_preset_requested: QtCore.Signal = QtCore.Signal()
    toggle_favorite_requested: QtCore.Signal = QtCore.Signal(str)
    rename_preset_requested: QtCore.Signal = QtCore.Signal(str)
    overwrite_preset_requested: QtCore.Signal = QtCore.Signal(str)
    delete_preset_requested: QtCore.Signal = QtCore.Signal(str)

    def __init__(
        self,
        parent: QtWidgets.QWidget | None = None,
        flag: QtCore.Qt.WindowType = QtCore.Qt.WindowType.Widget,
    ) -> None:
        """Initializes the shape preset list widget.

        Args:
            parent (QtWidgets.QWidget | None, optional): The parent widget.
                Defaults to None.
            flag (QtCore.Qt.WindowType, optional): The Qt window flags.
                Defaults to Widget.
        """
        super().__init__(parent, flag)
        self.__presets: dict[str, dcc.curve.CurvePreset] = {}

        layout: QtWidgets.QVBoxLayout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)

        toolbar: QtWidgets.QHBoxLayout = QtWidgets.QHBoxLayout()
        toolbar.setContentsMargins(0, 0, 0, 0)
        toolbar.setSpacing(4)
        layout.addLayout(toolbar)

        self.__source_filter: QtWidgets.QComboBox = QtWidgets.QComboBox(self)
        self.__source_filter.addItems(SOURCE_FILTERS)
        self.__source_filter.setMinimumWidth(72)
        self.__source_filter.currentIndexChanged.connect(self._apply_filter)
        toolbar.addWidget(self.__source_filter)

        self.__search: QtWidgets.QLineEdit = QtWidgets.QLineEdit(self)
        self.__search.setPlaceholderText("Search...")
        self.__search.setClearButtonEnabled(True)
        self.__search.textChanged.connect(self._apply_filter)
        toolbar.addWidget(self.__search, 1)

        self.__favorite_filter: widgets.IconButton = widgets.IconButton(self)
        self.__favorite_filter.set_icon(ICON_STAR_OFF)
        self.__favorite_filter.setIconSize(TOOLBAR_ICON_SIZE)
        self.__favorite_filter.setCheckable(True)
        self.__favorite_filter.setToolTip("Show Favorites Only")
        self.__favorite_filter.toggled.connect(self._on_favorite_filter_toggled)
        toolbar.addWidget(self.__favorite_filter)

        save_button: widgets.IconButton = widgets.IconButton(self)
        save_button.set_icon(ICON_ADD)
        save_button.setIconSize(TOOLBAR_ICON_SIZE)
        save_button.setToolTip("Save Selected Curve as Preset")
        save_button.clicked.connect(self.save_preset_requested.emit)
        toolbar.addWidget(save_button)

        self.__model: QtGui.QStandardItemModel = QtGui.QStandardItemModel(self)
        self.__view: QtWidgets.QListView = QtWidgets.QListView(self)
        self.__view.setGridSize(GRID_SIZE)
        self.__view.setIconSize(ICON_SIZE)
        self.__view.setViewMode(QtWidgets.QListView.ViewMode.IconMode)
        self.__view.setResizeMode(QtWidgets.QListView.ResizeMode.Adjust)
        self.__view.setMovement(QtWidgets.QListView.Movement.Static)
        self.__view.setFocusPolicy(QtCore.Qt.FocusPolicy.NoFocus)
        self.__view.setMinimumHeight(130)
        self.__view.setContextMenuPolicy(
            QtCore.Qt.ContextMenuPolicy.CustomContextMenu
        )
        self.__view.customContextMenuRequested.connect(self._show_context_menu)
        self.__view.setStyleSheet(
            "QListView::item:selected { background-color: #5285a6; }"
        )
        self.__view.setModel(self.__model)
        layout.addWidget(self.__view, True)

    def _on_favorite_filter_toggled(self, checked: bool) -> None:
        """Updates the favorite filter icon and reapplies list filtering.

        Args:
            checked (bool): True when filtering to favorites only.
        """
        # self.__favorite_filter.set_icon(
        #     ICON_STAR_ON if checked else ICON_STAR_OFF
        # )
        self._apply_filter()

    def _apply_filter(self) -> None:
        """Filters visible preset items by source, keyword, and favorites."""
        source_mode: int = self.__source_filter.currentIndex()
        keyword: str = self.__search.text().strip().lower()
        favorites_only: bool = self.__favorite_filter.isChecked()

        for row in range(self.__model.rowCount()):
            item: QtGui.QStandardItem | None = self.__model.item(row)
            if item is None:
                continue

            name: str = str(item.data(ROLE_PRESET_NAME) or "")
            is_user: bool = bool(item.data(ROLE_PRESET_IS_USER))
            is_favorite: bool = bool(item.data(ROLE_PRESET_IS_FAVORITE))

            matches_source: bool = (
                source_mode == FILTER_ALL
                or (source_mode == FILTER_SYSTEM and not is_user)
                or (source_mode == FILTER_USER and is_user)
            )
            matches_keyword: bool = not keyword or keyword in name.lower()
            matches_favorite: bool = not favorites_only or is_favorite

            visible: bool = (
                matches_source and matches_keyword and matches_favorite
            )
            self.__view.setRowHidden(row, not visible)

    def _show_context_menu(self, pos: QtCore.QPoint) -> None:
        """Displays a context menu for the preset item under the cursor.

        Args:
            pos (QtCore.QPoint): Cursor position in viewport coordinates.
        """
        index: QtCore.QModelIndex = self.__view.indexAt(pos)
        if not index.isValid():
            return

        item: QtGui.QStandardItem | None = self.__model.itemFromIndex(index)
        if item is None:
            return

        preset_id: str = str(item.data(ROLE_PRESET_ID) or "")
        if not preset_id:
            return

        is_user: bool = bool(item.data(ROLE_PRESET_IS_USER))
        is_favorite: bool = bool(item.data(ROLE_PRESET_IS_FAVORITE))

        menu: QtWidgets.QMenu = QtWidgets.QMenu(self)
        fav_label: str = (
            "Remove from Favorites" if is_favorite else "Add to Favorites"
        )
        fav_action = menu.addAction(fav_label)
        fav_action.triggered.connect(
            partial(self.toggle_favorite_requested.emit, preset_id)
        )

        if is_user:
            menu.addSeparator()
            rename_action = menu.addAction("Rename...")
            rename_action.triggered.connect(
                partial(self.rename_preset_requested.emit, preset_id)
            )
            overwrite_action = menu.addAction("Overwrite with Selected")
            overwrite_action.triggered.connect(
                partial(self.overwrite_preset_requested.emit, preset_id)
            )
            delete_action = menu.addAction("Delete")
            delete_action.triggered.connect(
                partial(self.delete_preset_requested.emit, preset_id)
            )

        viewport: QtWidgets.QWidget | None = self.__view.viewport()
        if viewport is not None:
            menu.exec_(viewport.mapToGlobal(pos))

    def reload_presets(self, favorites: list[str] | None = None) -> None:
        """Reloads built-in and user curve presets into the list view.

        Favorites are pinned to the front while preserving System-before-User
        alphabetical order within each group.

        Args:
            favorites (list[str] | None, optional): List of favorited preset
                IDs. Defaults to None.
        """
        previous_id: str = self.selected_shape()
        fav_set: set[str] = set(favorites or [])

        loaded: list[dcc.curve.CurvePreset] = dcc.curve.list_curve_presets(
            system_dir=SYSTEM_PRESET_DIR,
            user_dir=USER_PRESET_DIR,
        )
        loaded.sort(
            key=lambda p: (
                0 if p.preset_id in fav_set else 1,
                1 if p.is_user else 0,
                p.name.lower(),
            )
        )

        self.__presets.clear()
        self.__model.clear()

        for preset in loaded:
            is_fav: bool = preset.preset_id in fav_set
            self.__presets[preset.preset_id] = preset

            item: QtGui.QStandardItem = QtGui.QStandardItem()
            item.setEditable(False)
            item.setIcon(_build_preset_icon(preset, is_fav))
            source_label: str = "User" if preset.is_user else "System"
            item.setToolTip(f"{preset.name} [{source_label}]")
            item.setData(preset.preset_id, ROLE_PRESET_ID)
            item.setData(preset.name, ROLE_PRESET_NAME)
            item.setData(preset.is_user, ROLE_PRESET_IS_USER)
            item.setData(is_fav, ROLE_PRESET_IS_FAVORITE)
            self.__model.appendRow(item)

        self._apply_filter()

        if previous_id and previous_id in self.__presets:
            self.set_selected_shape(previous_id)
        elif self.__model.rowCount() > 0:
            first_item: QtGui.QStandardItem | None = self.__model.item(0)
            if first_item is not None:
                self.set_selected_shape(
                    str(first_item.data(ROLE_PRESET_ID) or "")
                )

    def preset_by_id(self, preset_id: str) -> dcc.curve.CurvePreset | None:
        """Returns preset metadata matching the specified identifier.

        Args:
            preset_id (str): The scoped preset identifier.

        Returns:
            dcc.curve.CurvePreset | None: The matching preset, or None if not
                found.
        """
        return self.__presets.get(preset_id)

    def selected_preset(self) -> dcc.curve.CurvePreset | None:
        """Returns preset metadata for the currently selected item.

        Returns:
            dcc.curve.CurvePreset | None: The selected preset, or None if none
                is selected.
        """
        return self.__presets.get(self.selected_shape())

    def source_filter(self) -> int:
        """Returns the active source filter index.

        Returns:
            int: The source filter index (0: All, 1: System, 2: User).
        """
        return self.__source_filter.currentIndex()

    def set_source_filter(self, value: int) -> None:
        """Sets the active source filter index.

        Args:
            value (int): The source filter index to select.
        """
        if 0 <= value < self.__source_filter.count():
            self.__source_filter.setCurrentIndex(value)

    def is_favorites_only(self) -> bool:
        """Returns whether the favorites-only filter toggle is active.

        Returns:
            bool: True if showing favorites only, False otherwise.
        """
        return self.__favorite_filter.isChecked()

    def set_favorites_only(self, value: bool) -> None:
        """Sets the favorites-only filter toggle state.

        Args:
            value (bool): True to show favorites only, False to show all.
        """
        self.__favorite_filter.setChecked(value)

    def selected_shape(self) -> str:
        """Returns the currently selected shape preset identifier.

        Returns:
            str: The selected preset ID, or an empty string if none is
                selected.
        """
        selection_model: QtCore.QItemSelectionModel | None = (
            self.__view.selectionModel()
        )
        if selection_model is None:
            return ""

        indexes: list[QtCore.QModelIndex] = selection_model.selectedIndexes()
        if not indexes:
            return ""

        item: QtGui.QStandardItem | None = self.__model.itemFromIndex(
            indexes[0]
        )
        if item is None:
            return ""

        data: object = item.data(ROLE_PRESET_ID)
        return str(data) if data else ""

    def set_selected_shape(self, preset_id: str) -> None:
        """Selects the item matching the specified shape preset identifier.

        Args:
            preset_id (str): The scoped preset identifier to select.
        """
        selection_model: QtCore.QItemSelectionModel | None = (
            self.__view.selectionModel()
        )
        if selection_model is None:
            return

        if not preset_id or self.__model.rowCount() == 0:
            selection_model.clearSelection()
            return

        for row in range(self.__model.rowCount()):
            item: QtGui.QStandardItem | None = self.__model.item(row)
            if item is None:
                continue

            if item.data(ROLE_PRESET_ID) == preset_id:
                index: QtCore.QModelIndex = self.__model.indexFromItem(item)
                selection_model.setCurrentIndex(
                    index,
                    QtCore.QItemSelectionModel.SelectionFlag.ClearAndSelect,
                )
                return


class CreateControllerWidget(QtWidgets.QWidget):
    """Widget providing shape selection and options for creating controllers.

    Attributes:
        create_requested (QtCore.Signal): Emitted when the create button is
            clicked.
        replace_shape_requested (QtCore.Signal): Emitted when the replace shape
            button is clicked.
    """

    create_requested: QtCore.Signal = QtCore.Signal()
    replace_shape_requested: QtCore.Signal = QtCore.Signal()

    def __init__(
        self,
        parent: QtWidgets.QWidget | None = None,
        flag: QtCore.Qt.WindowType = QtCore.Qt.WindowType.Widget,
    ) -> None:
        """Initializes the create controller widget.

        Args:
            parent (QtWidgets.QWidget | None, optional): The parent widget.
                Defaults to None.
            flag (QtCore.Qt.WindowType, optional): The Qt window flags.
                Defaults to Widget.
        """
        super().__init__(parent, flag)

        main_layout: QtWidgets.QVBoxLayout = QtWidgets.QVBoxLayout(self)
        main_layout.setContentsMargins(0, 0, 0, 0)

        self.__shape_list: ShapeListWidget = ShapeListWidget(self)
        main_layout.addWidget(self.__shape_list, True)

        main_layout.addWidget(widgets.HorizontalLine(self))

        form_layout: widgets.FormLayout = widgets.FormLayout(self)
        form_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.addLayout(form_layout)

        self.__placement: QtWidgets.QComboBox = QtWidgets.QComboBox(self)
        self.__placement.addItems(PLACEMENT_MODES)
        form_layout.addRow(widgets.FormLabel("Placement"), self.__placement)

        self.__orientation: QtWidgets.QComboBox = QtWidgets.QComboBox(self)
        self.__orientation.addItems(ORIENTATION_MODES)
        form_layout.addRow(widgets.FormLabel("Orientation"), self.__orientation)

        self.__radius: QtWidgets.QDoubleSpinBox = QtWidgets.QDoubleSpinBox(self)
        self.__radius.setRange(0.01, 1000.0)
        self.__radius.setSingleStep(0.1)
        self.__radius.setDecimals(2)
        self.__radius.setMinimumWidth(80)
        form_layout.addRow(widgets.FormLabel("Radius"), self.__radius)

        self.__offset_count: QtWidgets.QSpinBox = QtWidgets.QSpinBox(self)
        self.__offset_count.setRange(0, 100)
        self.__offset_count.setMinimumWidth(80)
        form_layout.addRow(
            widgets.FormLabel("Offset Null"), self.__offset_count
        )

        button_layout: QtWidgets.QHBoxLayout = QtWidgets.QHBoxLayout()
        button_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.addLayout(button_layout)

        create_button: QtWidgets.QPushButton = QtWidgets.QPushButton(
            "Create Controller", self
        )
        create_button.clicked.connect(self.create_requested.emit)
        button_layout.addWidget(create_button)

        replace_button: QtWidgets.QPushButton = QtWidgets.QPushButton(
            "Replace Shape", self
        )
        replace_button.clicked.connect(self.replace_shape_requested.emit)
        button_layout.addWidget(replace_button)

    def shape_list(self) -> ShapeListWidget:
        """Returns the shape preset list widget.

        Returns:
            ShapeListWidget: The shape preset list widget.
        """
        return self.__shape_list

    def shape(self) -> str:
        """Returns the selected shape preset identifier.

        Returns:
            str: The selected preset ID.
        """
        return self.__shape_list.selected_shape()

    def set_shape(self, value: str) -> None:
        """Sets the selected shape preset identifier.

        Args:
            value (str): The scoped preset ID to select.
        """
        self.__shape_list.set_selected_shape(value)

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
            int: The orientation mode index (0: World, 1: Target).
        """
        return self.__orientation.currentIndex()

    def set_orientation(self, value: int) -> None:
        """Sets the orientation mode index.

        Args:
            value (int): The orientation mode index to select.
        """
        self.__orientation.setCurrentIndex(value)

    def radius(self) -> float:
        """Returns the controller radius scale factor.

        Returns:
            float: The uniform CV scale factor.
        """
        return self.__radius.value()

    def set_radius(self, value: float) -> None:
        """Sets the controller radius scale factor.

        Args:
            value (float): The uniform CV scale factor to set.
        """
        self.__radius.setValue(value)

    def offset_count(self) -> int:
        """Returns the number of offset null transforms to create.

        Returns:
            int: The offset null count.
        """
        return self.__offset_count.value()

    def set_offset_count(self, value: int) -> None:
        """Sets the number of offset null transforms to create.

        Args:
            value (int): The offset null count to set.
        """
        self.__offset_count.setValue(value)


class LineWidthWidget(QtWidgets.QWidget):
    """Widget for setting viewport line width on selected controller curves.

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
        """Initializes the line width widget.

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

        self.__line_width: QtWidgets.QDoubleSpinBox = QtWidgets.QDoubleSpinBox(
            self
        )
        self.__line_width.setRange(-1.0, 100.0)
        self.__line_width.setSingleStep(0.5)
        self.__line_width.setDecimals(2)
        self.__line_width.setMinimumWidth(80)
        form_layout.addRow(widgets.FormLabel("Line Width"), self.__line_width)

        button: QtWidgets.QPushButton = QtWidgets.QPushButton(
            "Set Line Width", self
        )
        button.clicked.connect(self.apply_requested.emit)
        main_layout.addWidget(button)

    def line_width(self) -> float:
        """Returns the configured viewport line width.

        Returns:
            float: The curve line width value.
        """
        return self.__line_width.value()

    def set_line_width(self, value: float) -> None:
        """Sets the viewport line width value.

        Args:
            value (float): The curve line width value to set.
        """
        self.__line_width.setValue(value)


class WireframeColorWidget(QtWidgets.QWidget):
    """Widget for applying or clearing Index and RGB wireframe colors.

    Attributes:
        index_selected (QtCore.Signal): Emitted with the Maya color index
            (0-31) when an index palette button is clicked.
        apply_requested (QtCore.Signal): Emitted when the RGB apply button is
            clicked.
        clear_requested (QtCore.Signal): Emitted when the remove button is
            clicked.
    """

    index_selected: QtCore.Signal = QtCore.Signal(int)
    apply_requested: QtCore.Signal = QtCore.Signal()
    clear_requested: QtCore.Signal = QtCore.Signal()

    def __init__(
        self,
        parent: QtWidgets.QWidget | None = None,
        flag: QtCore.Qt.WindowType = QtCore.Qt.WindowType.Widget,
    ) -> None:
        """Initializes the wireframe color widget.

        Args:
            parent (QtWidgets.QWidget | None, optional): The parent widget.
                Defaults to None.
            flag (QtCore.Qt.WindowType, optional): The Qt window flags.
                Defaults to Widget.
        """
        super().__init__(parent, flag)

        main_layout: QtWidgets.QVBoxLayout = QtWidgets.QVBoxLayout(self)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(4)

        form_layout: widgets.FormLayout = widgets.FormLayout(self)
        form_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.addLayout(form_layout)

        self.__mode: QtWidgets.QComboBox = QtWidgets.QComboBox(self)
        self.__mode.addItems(COLOR_MODES)
        form_layout.addRow(widgets.FormLabel("Drawing Color"), self.__mode)

        self.__stack: widgets.AdaptiveStackedWidget = (
            widgets.AdaptiveStackedWidget(self)
        )
        main_layout.addWidget(self.__stack)

        # Page 0: Index Color
        index_palette: widgets.IndexColorPalette = widgets.IndexColorPalette(
            self
        )
        index_palette.index_selected.connect(self.index_selected.emit)
        self.__stack.addWidget(index_palette)

        # Page 1: RGB Color
        rgb_page: QtWidgets.QWidget = QtWidgets.QWidget(self)
        rgb_page_layout: QtWidgets.QVBoxLayout = QtWidgets.QVBoxLayout(rgb_page)
        rgb_page_layout.setContentsMargins(0, 0, 0, 0)
        rgb_page_layout.setSpacing(4)

        rgb_layout: QtWidgets.QHBoxLayout = QtWidgets.QHBoxLayout()
        rgb_layout.setContentsMargins(0, 0, 0, 0)
        rgb_page_layout.addLayout(rgb_layout)

        self.__color: widgets.ColorSelectButton = widgets.ColorSelectButton(
            rgb_page
        )
        self.__color.setFixedSize(COLOR_BUTTON_SIZE)
        rgb_layout.addWidget(self.__color)
        rgb_layout.addStretch(True)

        apply_button: QtWidgets.QPushButton = QtWidgets.QPushButton(
            "Apply", rgb_page
        )
        apply_button.setFixedSize(COLOR_ACTION_BUTTON_SIZE)
        apply_button.clicked.connect(self.apply_requested.emit)
        rgb_layout.addWidget(apply_button)

        clear_button: QtWidgets.QPushButton = QtWidgets.QPushButton(
            "Remove", rgb_page
        )
        clear_button.setFixedSize(COLOR_ACTION_BUTTON_SIZE)
        clear_button.clicked.connect(self.clear_requested.emit)
        rgb_layout.addWidget(clear_button)

        rgb_palette: widgets.ColorPalette = widgets.ColorPalette(
            None, 8, rgb_page
        )
        rgb_palette.clicked.connect(self.__color.set_color)
        rgb_page_layout.addWidget(rgb_palette)

        self.__stack.addWidget(rgb_page)
        self.__mode.currentIndexChanged.connect(self.__stack.setCurrentIndex)

    def color_mode(self) -> int:
        """Returns the selected drawing color mode index.

        Returns:
            int: The drawing color mode index (0: Index, 1: RGB).
        """
        return self.__mode.currentIndex()

    def set_color_mode(self, value: int) -> None:
        """Sets the drawing color mode index.

        Args:
            value (int): The drawing color mode index to select.
        """
        if 0 <= value < self.__mode.count():
            self.__mode.setCurrentIndex(value)

    def color(self) -> list[float]:
        """Returns the configured RGB wireframe override color.

        Returns:
            list[float]: The RGB color values in [0.0, 1.0] range.
        """
        return list(self.__color.color())

    def set_color(self, value: list[float]) -> None:
        """Sets the RGB wireframe override color.

        Args:
            value (list[float]): The RGB color values in [0.0, 1.0] range.
        """
        self.__color.set_color(value)


class OutlinerColorWidget(QtWidgets.QWidget):
    """Widget for applying or clearing RGB Outliner colors on nodes.

    Attributes:
        apply_requested (QtCore.Signal): Emitted when the apply button is
            clicked.
        clear_requested (QtCore.Signal): Emitted when the remove button is
            clicked.
    """

    apply_requested: QtCore.Signal = QtCore.Signal()
    clear_requested: QtCore.Signal = QtCore.Signal()

    def __init__(
        self,
        parent: QtWidgets.QWidget | None = None,
        flag: QtCore.Qt.WindowType = QtCore.Qt.WindowType.Widget,
    ) -> None:
        """Initializes the Outliner color widget.

        Args:
            parent (QtWidgets.QWidget | None, optional): The parent widget.
                Defaults to None.
            flag (QtCore.Qt.WindowType, optional): The Qt window flags.
                Defaults to Widget.
        """
        super().__init__(parent, flag)

        main_layout: QtWidgets.QVBoxLayout = QtWidgets.QVBoxLayout(self)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(4)

        main_layout.addWidget(QtWidgets.QLabel("Outliner Color", self))

        rgb_layout: QtWidgets.QHBoxLayout = QtWidgets.QHBoxLayout()
        rgb_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.addLayout(rgb_layout)

        self.__color: widgets.ColorSelectButton = widgets.ColorSelectButton(
            self
        )
        self.__color.setFixedSize(COLOR_BUTTON_SIZE)
        rgb_layout.addWidget(self.__color)
        rgb_layout.addStretch(True)

        apply_button: QtWidgets.QPushButton = QtWidgets.QPushButton(
            "Apply", self
        )
        apply_button.setFixedSize(COLOR_ACTION_BUTTON_SIZE)
        apply_button.clicked.connect(self.apply_requested.emit)
        rgb_layout.addWidget(apply_button)

        clear_button: QtWidgets.QPushButton = QtWidgets.QPushButton(
            "Remove", self
        )
        clear_button.setFixedSize(COLOR_ACTION_BUTTON_SIZE)
        clear_button.clicked.connect(self.clear_requested.emit)
        rgb_layout.addWidget(clear_button)

        rgb_palette: widgets.ColorPalette = widgets.ColorPalette(None, 8, self)
        rgb_palette.clicked.connect(self.__color.set_color)
        main_layout.addWidget(rgb_palette)

    def color(self) -> list[float]:
        """Returns the configured RGB Outliner override color.

        Returns:
            list[float]: The RGB color values in [0.0, 1.0] range.
        """
        return list(self.__color.color())

    def set_color(self, value: list[float]) -> None:
        """Sets the RGB Outliner override color.

        Args:
            value (list[float]): The RGB color values in [0.0, 1.0] range.
        """
        self.__color.set_color(value)


class MirrorControllerWidget(QtWidgets.QWidget):
    """Widget for mirroring controller hierarchies across a world plane.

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
        """Initializes the mirror controller widget.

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
            "Mirror Controller", self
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
        """Returns the search substring for resolving mirrored names.

        Returns:
            str: The search substring.
        """
        return self.__search.text()

    def set_search(self, value: str) -> None:
        """Sets the search substring for resolving mirrored names.

        Args:
            value (str): The search substring to set.
        """
        self.__search.setText(value)

    def replace(self) -> str:
        """Returns the replacement substring for resolving mirrored names.

        Returns:
            str: The replacement substring.
        """
        return self.__replace.text()

    def set_replace(self, value: str) -> None:
        """Sets the replacement substring for resolving mirrored names.

        Args:
            value (str): The replacement substring to set.
        """
        self.__replace.setText(value)


class UtilitiesWidget(QtWidgets.QWidget):
    """Widget providing quick-access controller CV transform utility buttons."""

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

        row_1: QtWidgets.QHBoxLayout = QtWidgets.QHBoxLayout()
        layout.addLayout(row_1)
        self._add_icon_button(
            row_1,
            ICON_SCALE_UP,
            f"Scale Up CVs (x {QUICK_SCALE_FACTOR})",
            partial(self.scale_cvs, QUICK_SCALE_FACTOR),
        )
        self._add_icon_button(
            row_1,
            ICON_SCALE_DOWN,
            f"Scale Down CVs (1 / {QUICK_SCALE_FACTOR})",
            partial(self.scale_cvs, 1.0 / QUICK_SCALE_FACTOR),
        )
        self._add_icon_button(
            row_1,
            ICON_ROTATE_X,
            "Rotate CVs X +90 Degrees",
            partial(self.rotate_cvs, 90.0, 0.0, 0.0),
        )
        self._add_icon_button(
            row_1,
            ICON_ROTATE_Y,
            "Rotate CVs Y +90 Degrees",
            partial(self.rotate_cvs, 0.0, 90.0, 0.0),
        )
        self._add_icon_button(
            row_1,
            ICON_ROTATE_Z,
            "Rotate CVs Z +90 Degrees",
            partial(self.rotate_cvs, 0.0, 0.0, 90.0),
        )
        row_1.addStretch(True)

    def _add_icon_button(
        self,
        layout: QtWidgets.QHBoxLayout,
        icon_name: str,
        tooltip: str,
        clicked_slot: object,
    ) -> widgets.IconButton:
        """Creates and appends an icon button to the specified layout.

        Args:
            layout (QtWidgets.QHBoxLayout): The target layout.
            icon_name (str): The icon filename to apply.
            tooltip (str): The tooltip text for the button.
            clicked_slot (object): The slot connected to left-click.

        Returns:
            widgets.IconButton: The created icon button widget.
        """
        button: widgets.IconButton = widgets.IconButton(self)
        button.set_icon(icon_name)
        button.setIconSize(UTILITY_ICON_SIZE)
        button.setToolTip(tooltip)
        button.clicked.connect(clicked_slot)
        layout.addWidget(button)
        return button

    @dcc.undo
    def scale_cvs(self, factor: float) -> None:
        """Scales curve CVs of selected transforms around their local pivot.

        Args:
            factor (float): Uniform scale multiplier applied to curve CVs.
        """
        selection: list[str] = cmds.ls(
            selection=True, type="transform", long=True
        )
        if not selection:
            _logger.error("Select at least one controller to scale.")
            return

        for node in selection:
            _scale_curve_cvs(node, factor)

        # _logger.info("Done.")

    @dcc.undo
    def rotate_cvs(self, rx: float, ry: float, rz: float) -> None:
        """Rotates curve CVs of selected transforms around their local pivot.

        Args:
            rx (float): Rotation angle around local X in degrees.
            ry (float): Rotation angle around local Y in degrees.
            rz (float): Rotation angle around local Z in degrees.
        """
        selection: list[str] = cmds.ls(
            selection=True, type="transform", long=True
        )
        if not selection:
            _logger.error("Select at least one controller to rotate.")
            return

        for node in selection:
            _rotate_curve_cvs(node, rx, ry, rz)

        # _logger.info("Done.")


class MainWindow(framework.ToolWindow[Settings]):
    """Main window for the Create Controller tool."""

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
        self.resize(360, 360)

        self.__favorites: list[str]
        self.__utilities: UtilitiesWidget
        self.__tab_widget: QtWidgets.QTabWidget
        self.__create_widget: CreateControllerWidget
        self.__line_width: LineWidthWidget
        self.__wireframe_color: WireframeColorWidget
        self.__outliner_color: OutlinerColorWidget
        self.__mirror_widget: MirrorControllerWidget

    def _create_tab_page(
        self,
        *tab_widgets: QtWidgets.QWidget,
        stretch: bool = True,
    ) -> QtWidgets.QWidget:
        """Creates a tab page containing widgets separated by horizontal lines.

        Args:
            *tab_widgets (QtWidgets.QWidget): Child widgets to stack
                vertically.
            stretch (bool, optional): True to append a bottom spacer so child
                widgets stay top-aligned. Defaults to True.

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

        if stretch:
            page_layout.addStretch(True)

        return page

    def _set_favorites(self, value: list[str]) -> None:
        """Applies loaded favorite preset IDs and refreshes the preset list.

        Args:
            value (list[str]): List of favorited preset identifiers.
        """
        self.__favorites = list(value)
        self.__create_widget.shape_list().reload_presets(self.__favorites)

    def _get_favorites(self) -> list[str]:
        """Returns the current list of favorited preset identifiers.

        Returns:
            list[str]: Favorited preset identifiers.
        """
        return list(self.__favorites)

    def create_ui(self, parent: QtWidgets.QWidget) -> None:
        """Creates the tool-specific user interface elements.

        Args:
            parent (QtWidgets.QWidget): The parent widget for UI containment.
        """
        self.__favorites = []

        layout: QtWidgets.QVBoxLayout = QtWidgets.QVBoxLayout(parent)
        layout.setContentsMargins(0, 0, 0, 0)

        self.__utilities = UtilitiesWidget(parent)
        layout.addWidget(self.__utilities)

        self.__tab_widget = QtWidgets.QTabWidget(parent)
        layout.addWidget(self.__tab_widget, True)

        self.__create_widget = CreateControllerWidget(parent)
        self.__create_widget.create_requested.connect(self.apply_create)
        self.__create_widget.replace_shape_requested.connect(
            self.apply_replace_shape
        )

        shape_list: ShapeListWidget = self.__create_widget.shape_list()
        shape_list.save_preset_requested.connect(self.apply_save_preset)
        shape_list.toggle_favorite_requested.connect(self.apply_toggle_favorite)
        shape_list.rename_preset_requested.connect(self.apply_rename_preset)
        shape_list.overwrite_preset_requested.connect(
            self.apply_overwrite_preset
        )
        shape_list.delete_preset_requested.connect(self.apply_delete_preset)
        shape_list.reload_presets(self.__favorites)

        self.__line_width = LineWidthWidget(parent)
        self.__line_width.apply_requested.connect(self.apply_line_width)

        self.__wireframe_color = WireframeColorWidget(parent)
        self.__wireframe_color.index_selected.connect(self.apply_index_color)
        self.__wireframe_color.apply_requested.connect(self.apply_color)
        self.__wireframe_color.clear_requested.connect(self.apply_clear_color)

        self.__outliner_color = OutlinerColorWidget(parent)
        self.__outliner_color.apply_requested.connect(self.apply_outliner_color)
        self.__outliner_color.clear_requested.connect(
            self.apply_clear_outliner_color
        )

        self.__mirror_widget = MirrorControllerWidget(parent)
        self.__mirror_widget.apply_requested.connect(self.apply_mirror)

        self.__tab_widget.addTab(
            self._create_tab_page(self.__create_widget, stretch=False),
            "Create",
        )
        self.__tab_widget.addTab(
            self._create_tab_page(
                self.__line_width,
                self.__wireframe_color,
                self.__outliner_color,
            ),
            "Edit",
        )
        self.__tab_widget.addTab(
            self._create_tab_page(self.__mirror_widget),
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
        settings.favorites.bind(
            setter=self._set_favorites,
            getter=self._get_favorites,
        )
        settings.shape.bind(
            setter=self.__create_widget.set_shape,
            getter=self.__create_widget.shape,
        )
        settings.source_filter.bind(
            setter=shape_list.set_source_filter,
            getter=shape_list.source_filter,
        )
        settings.favorites_only.bind(
            setter=shape_list.set_favorites_only,
            getter=shape_list.is_favorites_only,
        )
        settings.placement.bind(
            setter=self.__create_widget.set_placement,
            getter=self.__create_widget.placement,
        )
        settings.orientation.bind(
            setter=self.__create_widget.set_orientation,
            getter=self.__create_widget.orientation,
        )
        settings.radius.bind(
            setter=self.__create_widget.set_radius,
            getter=self.__create_widget.radius,
        )
        settings.offset_count.bind(
            setter=self.__create_widget.set_offset_count,
            getter=self.__create_widget.offset_count,
        )
        settings.line_width.bind(
            setter=self.__line_width.set_line_width,
            getter=self.__line_width.line_width,
        )
        settings.line_color_mode.bind(
            setter=self.__wireframe_color.set_color_mode,
            getter=self.__wireframe_color.color_mode,
        )
        settings.line_color.bind(
            setter=self.__wireframe_color.set_color,
            getter=self.__wireframe_color.color,
        )
        settings.outliner_color.bind(
            setter=self.__outliner_color.set_color,
            getter=self.__outliner_color.color,
        )
        settings.mirror_across.bind(
            setter=self.__mirror_widget.set_across,
            getter=self.__mirror_widget.across,
        )
        settings.mirror_function.bind(
            setter=self.__mirror_widget.set_function,
            getter=self.__mirror_widget.function,
        )
        settings.mirror_search.bind(
            setter=self.__mirror_widget.set_search,
            getter=self.__mirror_widget.search,
        )
        settings.mirror_replace.bind(
            setter=self.__mirror_widget.set_replace,
            getter=self.__mirror_widget.replace,
        )

    def _selected_curve_data(self) -> list[dcc.curve.CurveData]:
        """Loads curve data for the currently selected shape preset.

        Returns:
            list[dcc.curve.CurveData]: Loaded curve data, or an empty list if
                no valid preset is selected.
        """
        preset: dcc.curve.CurvePreset | None = (
            self.__create_widget.shape_list().selected_preset()
        )
        if preset is None:
            _logger.error("Select a controller shape preset from the list.")
            return []

        curves_data: list[dcc.curve.CurveData] = dcc.curve.load_curve_preset(
            preset.json_path
        )
        if not curves_data:
            _logger.error(
                "Failed to load curve preset: %s", preset.json_path.name
            )
            return []

        return curves_data

    def _resolve_curve_source(self) -> str:
        """Validates and returns the first selected NURBS curve transform.

        Returns:
            str: Full DAG path of the selected curve transform, or an empty
                string if validation fails.
        """
        selection: list[str] = cmds.ls(
            selection=True, type="transform", long=True
        )
        if not selection:
            _logger.error("Select a NURBS curve transform to save.")
            return ""

        node: str = selection[0]
        shapes: list[str] = (
            cmds.listRelatives(
                node, shapes=True, fullPath=True, type="nurbsCurve"
            )
            or []
        )
        if not shapes:
            _logger.error("Selected transform contains no NURBS curve shapes.")
            return ""

        return node

    @dcc.undo
    def apply_create(self) -> None:
        """Validates settings and creates controllers for the selection."""
        self.save_settings()

        curves_data: list[dcc.curve.CurveData] = self._selected_curve_data()
        if not curves_data:
            return

        settings: Settings = self.tool_settings()
        selection: list[str] = cmds.ls(selection=True, flatten=True, long=True)

        created: list[str] = create_controllers_from_selection(
            selection=selection,
            curves_data=curves_data,
            each=settings.placement.value() == PLACEMENT_EACH,
            align=settings.orientation.value() == ORIENTATION_TARGET,
            radius=settings.radius.value(),
            offset_count=settings.offset_count.value(),
        )
        if not created:
            _logger.error(
                "No supported components or objects found in selection."
            )
            return

        cmds.select(*created, replace=True)
        _logger.info("Done.")

    @dcc.undo
    def apply_replace_shape(self) -> None:
        """Replaces curve shapes on selected transforms with the active preset."""
        self.save_settings()

        curves_data: list[dcc.curve.CurveData] = self._selected_curve_data()
        if not curves_data:
            return

        selection: list[str] = cmds.ls(
            selection=True, type="transform", long=True
        )
        if not selection:
            _logger.error("Select at least one transform to replace shapes.")
            return

        radius: float = self.tool_settings().radius.value()
        for node in selection:
            dcc.curve.replace_shapes(node, curves_data, radius=radius)

        cmds.select(*selection, replace=True)
        _logger.info("Done.")

    def apply_save_preset(self) -> None:
        """Prompts for a name and saves the selected curve as a user preset."""
        node: str = self._resolve_curve_source()
        if not node:
            return

        default_name: str = node.split("|")[-1]
        preset_name: str
        accepted: bool
        preset_name, accepted = QtWidgets.QInputDialog.getText(
            self,
            "Save Curve Preset",
            "Preset Name:",
            QtWidgets.QLineEdit.EchoMode.Normal,
            default_name,
        )
        if not accepted:
            return

        clean_name: str = preset_name.strip()
        if not dcc.curve.is_valid_preset_name(clean_name):
            _logger.error("Invalid preset name: %s", preset_name)
            return

        existing_json: pathlib.Path = USER_PRESET_DIR / f"{clean_name}.json"
        if existing_json.exists():
            answer = QtWidgets.QMessageBox.question(
                self,
                "Overwrite Preset",
                f"User preset '{clean_name}' already exists. Overwrite?",
            )
            if answer != QtWidgets.QMessageBox.StandardButton.Yes:
                return

        try:
            saved: dcc.curve.CurvePreset = dcc.curve.save_curve_preset(
                node,
                clean_name,
                USER_PRESET_DIR,
                is_user=True,
            )
        except (OSError, ValueError) as exc:
            _logger.error("Failed to save preset: %s", exc)
            return

        shape_list: ShapeListWidget = self.__create_widget.shape_list()
        shape_list.reload_presets(self.__favorites)
        shape_list.set_selected_shape(saved.preset_id)
        self.save_settings()
        _logger.info("Saved preset: %s", saved.name)

    def apply_toggle_favorite(self, preset_id: str) -> None:
        """Toggles the favorite state of the specified preset.

        Args:
            preset_id (str): The target scoped preset identifier.
        """
        if preset_id in self.__favorites:
            self.__favorites.remove(preset_id)
        else:
            self.__favorites.append(preset_id)

        self.__create_widget.shape_list().reload_presets(self.__favorites)
        self.save_settings()

    def apply_rename_preset(self, preset_id: str) -> None:
        """Prompts for a new name and renames the specified user preset.

        Args:
            preset_id (str): The current scoped preset identifier.
        """
        shape_list: ShapeListWidget = self.__create_widget.shape_list()
        preset: dcc.curve.CurvePreset | None = shape_list.preset_by_id(
            preset_id
        )
        if preset is None or not preset.is_user:
            return

        new_name: str
        accepted: bool
        new_name, accepted = QtWidgets.QInputDialog.getText(
            self,
            "Rename Curve Preset",
            "New Name:",
            QtWidgets.QLineEdit.EchoMode.Normal,
            preset.name,
        )
        if not accepted:
            return

        clean_name: str = new_name.strip()
        if not clean_name or clean_name == preset.name:
            return

        try:
            renamed: dcc.curve.CurvePreset = dcc.curve.rename_curve_preset(
                preset, clean_name
            )
        except (OSError, ValueError) as exc:
            _logger.error("Failed to rename preset: %s", exc)
            return

        if preset_id in self.__favorites:
            idx: int = self.__favorites.index(preset_id)
            self.__favorites[idx] = renamed.preset_id

        shape_list.reload_presets(self.__favorites)
        shape_list.set_selected_shape(renamed.preset_id)
        self.save_settings()
        _logger.info("Renamed preset to: %s", renamed.name)

    def apply_overwrite_preset(self, preset_id: str) -> None:
        """Overwrites the specified user shape preset with the selected curve.

        Args:
            preset_id (str): The target scoped preset identifier.
        """
        shape_list: ShapeListWidget = self.__create_widget.shape_list()
        preset: dcc.curve.CurvePreset | None = shape_list.preset_by_id(
            preset_id
        )
        if preset is None or not preset.is_user:
            return

        node: str = self._resolve_curve_source()
        if not node:
            return

        answer = QtWidgets.QMessageBox.question(
            self,
            "Overwrite Preset",
            f"Overwrite user preset '{preset.name}' with selected curve?",
        )
        if answer != QtWidgets.QMessageBox.StandardButton.Yes:
            return

        try:
            dcc.curve.save_curve_preset(
                node,
                preset.name,
                USER_PRESET_DIR,
                is_user=True,
            )
        except (OSError, ValueError) as exc:
            _logger.error("Failed to overwrite preset: %s", exc)
            return

        shape_list.reload_presets(self.__favorites)
        shape_list.set_selected_shape(preset.preset_id)
        _logger.info("Overwrote preset: %s", preset.name)

    def apply_delete_preset(self, preset_id: str) -> None:
        """Prompts for confirmation and deletes the specified user preset.

        Args:
            preset_id (str): The target scoped preset identifier.
        """
        shape_list: ShapeListWidget = self.__create_widget.shape_list()
        preset: dcc.curve.CurvePreset | None = shape_list.preset_by_id(
            preset_id
        )
        if preset is None or not preset.is_user:
            return

        answer = QtWidgets.QMessageBox.question(
            self,
            "Delete Preset",
            f"Delete user preset '{preset.name}'?",
        )
        if answer != QtWidgets.QMessageBox.StandardButton.Yes:
            return

        try:
            dcc.curve.delete_curve_preset(preset)
        except (OSError, ValueError) as exc:
            _logger.error("Failed to delete preset: %s", exc)
            return

        if preset_id in self.__favorites:
            self.__favorites.remove(preset_id)

        shape_list.reload_presets(self.__favorites)
        self.save_settings()
        _logger.info("Deleted preset: %s", preset.name)

    @dcc.undo
    def apply_line_width(self) -> None:
        """Applies the configured line width to selected controller shapes."""
        self.save_settings()

        selection: list[str] = cmds.ls(
            selection=True, type="transform", long=True
        )
        if not selection:
            _logger.error("Select at least one controller to edit.")
            return

        width: float = self.tool_settings().line_width.value()
        for node in selection:
            shapes: list[str] = (
                cmds.listRelatives(node, shapes=True, fullPath=True) or []
            )
            for shape in shapes:
                if cmds.objExists(f"{shape}.lineWidth"):
                    cmds.setAttr(f"{shape}.lineWidth", width)

        _logger.info("Done.")

    @dcc.undo
    def apply_index_color(self, index: int) -> None:
        """Applies the selected Maya index color to selected nodes.

        Args:
            index (int): The Maya color index (0-31) to apply.
        """
        self.save_settings()
        result: utils.Result = dcc.node.set_drawing_index_color(index)
        result.log(_logger)

    @dcc.undo
    def apply_color(self) -> None:
        """Applies the configured RGB wireframe color to selected nodes."""
        self.save_settings()
        color: list[float] = self.tool_settings().line_color.value()
        result: utils.Result = dcc.node.set_drawing_rgb_color(color)
        result.log(_logger)

    @dcc.undo
    def apply_clear_color(self) -> None:
        """Disables wireframe color override on selected nodes."""
        self.save_settings()
        result: utils.Result = dcc.node.clear_drawing_color()
        result.log(_logger)

    @dcc.undo
    def apply_outliner_color(self) -> None:
        """Applies the configured RGB Outliner color to selected nodes."""
        self.save_settings()
        color: list[float] = self.tool_settings().outliner_color.value()
        result: utils.Result = dcc.node.set_outliner_color(color)
        result.log(_logger)

    @dcc.undo
    def apply_clear_outliner_color(self) -> None:
        """Clears Outliner color override on selected nodes."""
        self.save_settings()
        result: utils.Result = dcc.node.clear_outliner_color()
        result.log(_logger)

    @dcc.undo
    def apply_mirror(self) -> None:
        """Mirrors selected controller hierarchies across the chosen plane."""
        self.save_settings()

        selection: list[str] = cmds.ls(
            selection=True, type="transform", long=True
        )
        if not selection:
            _logger.error("Select at least one controller to mirror.")
            return

        settings: Settings = self.tool_settings()
        created: list[str] = mirror_controllers(
            selection=selection,
            across=settings.mirror_across.value(),
            behavior=(
                settings.mirror_function.value() == MIRROR_FUNCTION_BEHAVIOR
            ),
            search=settings.mirror_search.value(),
            replace=settings.mirror_replace.value(),
        )
        if not created:
            _logger.error("Could not mirror the selected controllers.")
            return

        cmds.select(*created, replace=True)
        _logger.info("Done.")


def _build_preset_icon(
    preset: dcc.curve.CurvePreset,
    is_favorite: bool,
) -> QtGui.QIcon:
    """Builds a QIcon for a preset with optional favorite and user badges.

    Args:
        preset (dcc.curve.CurvePreset): The target curve preset metadata.
        is_favorite (bool): Whether the preset is marked as a favorite.

    Returns:
        QtGui.QIcon: Rendered icon with overlay indicators.
    """
    size: int = ICON_SIZE.width()
    pixmap: QtGui.QPixmap = QtGui.QPixmap(size, size)
    pixmap.fill(QtCore.Qt.GlobalColor.transparent)

    painter: QtGui.QPainter = QtGui.QPainter(pixmap)
    painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)

    if preset.icon_path.is_file():
        src: QtGui.QPixmap = QtGui.QPixmap(str(preset.icon_path))
        if not src.isNull():
            scaled: QtGui.QPixmap = src.scaled(
                ICON_SIZE,
                QtCore.Qt.AspectRatioMode.KeepAspectRatio,
                QtCore.Qt.TransformationMode.SmoothTransformation,
            )
            pos_x: int = (size - scaled.width()) // 2
            pos_y: int = (size - scaled.height()) // 2
            painter.drawPixmap(pos_x, pos_y, scaled)

    if is_favorite:
        star_src: QtGui.QPixmap = QtGui.QPixmap(
            dcc.get_icon_path(ICON_STAR_HOLD)
        )
        if not star_src.isNull():
            scaled_star: QtGui.QPixmap = star_src.scaled(
                FAVORITE_BADGE_SIZE,
                QtCore.Qt.AspectRatioMode.KeepAspectRatio,
                QtCore.Qt.TransformationMode.SmoothTransformation,
            )
            painter.drawPixmap(1, 1, scaled_star)

    if preset.is_user:
        badge_size: int = USER_BADGE_SIZE
        margin: int = 1
        badge_rect: QtCore.QRect = QtCore.QRect(
            size - badge_size - margin,
            size - badge_size - margin,
            badge_size,
            badge_size,
        )

        painter.setPen(QtCore.Qt.PenStyle.NoPen)
        painter.setBrush(QtGui.QColor(0, 0, 0, 170))
        painter.drawRoundedRect(badge_rect, 2, 2)

        font: QtGui.QFont = painter.font()
        font.setPixelSize(9)
        font.setBold(True)
        painter.setFont(font)
        painter.setPen(QtGui.QColor(255, 255, 255, 235))
        painter.drawText(
            badge_rect,
            QtCore.Qt.AlignmentFlag.AlignCenter,
            USER_BADGE_LABEL,
        )

    painter.end()
    return QtGui.QIcon(pixmap)


def _compose_world_matrix(
    position: OpenMaya.MVector,
    rotation: OpenMaya.MMatrix | None,
) -> OpenMaya.MMatrix:
    """Combines a world-space position and optional rotation into a matrix.

    Args:
        position (OpenMaya.MVector): World-space translation vector.
        rotation (OpenMaya.MMatrix | None): World-space orthonormal rotation
            matrix, or None for identity rotation.

    Returns:
        OpenMaya.MMatrix: Combined world-space transformation matrix.
    """
    matrix: OpenMaya.MMatrix = (
        OpenMaya.MMatrix(rotation)
        if rotation is not None
        else OpenMaya.MMatrix()
    )
    matrix[12] = position.x
    matrix[13] = position.y
    matrix[14] = position.z
    return matrix


def _resolve_target_matrices(
    selection: list[str],
    each: bool = False,
    align: bool = True,
) -> list[OpenMaya.MMatrix]:
    """Resolves target world matrices from selected items.

    Creates a single identity matrix at world origin when selection is empty.

    Args:
        selection (list[str]): Flattened list of selected Maya objects or
            components.
        each (bool, optional): True to return one matrix per item, False to
            return a single averaged center matrix. Defaults to False.
        align (bool, optional): True to match target component or loop frame,
            False for world orientation. Defaults to True.

    Returns:
        list[OpenMaya.MMatrix]: List of resolved world matrices.
    """
    if not selection:
        return [OpenMaya.MMatrix()]

    samples: list[dcc.component.ComponentSample] = (
        dcc.component.collect_samples(selection)
    )
    if not samples:
        return []

    if each:
        matrices: list[OpenMaya.MMatrix] = []
        for sample in samples:
            rot_mat: OpenMaya.MMatrix | None = (
                dcc.space.aim_matrix(sample.aim_vec, sample.up_vec)
                if align
                else None
            )
            matrices.append(_compose_world_matrix(sample.position, rot_mat))

        return matrices

    center: OpenMaya.MVector = OpenMaya.MVector(0.0, 0.0, 0.0)
    for sample in samples:
        center += sample.position

    center /= float(len(samples))
    rot_mat = (
        dcc.component.resolve_center_orientation(samples) if align else None
    )
    return [_compose_world_matrix(center, rot_mat)]


def _scale_curve_cvs(node_name: str, radius: float) -> None:
    """Uniformly scales curve CVs around the transform's rotate pivot.

    Args:
        node_name (str): The controller transform node name or DAG path.
        radius (float): Uniform scale factor for curve CVs.
    """
    if radius == 1.0:
        return

    shapes: list[str] = dcc.curve.resolve_curves([node_name])
    if not shapes:
        return

    pivot: list[float] = cmds.xform(
        node_name, query=True, worldSpace=True, rotatePivot=True
    )
    pivot_pos: tuple[float, float, float] = (pivot[0], pivot[1], pivot[2])
    for shape in shapes:
        cmds.scale(
            radius,
            radius,
            radius,
            f"{shape}.cv[*]",
            pivot=pivot_pos,
            objectSpace=True,
            relative=True,
        )


def _rotate_curve_cvs(
    node_name: str,
    rx: float,
    ry: float,
    rz: float,
) -> None:
    """Rotates curve CVs around the transform's rotate pivot.

    Args:
        node_name (str): The controller transform node name or DAG path.
        rx (float): Rotation angle around local X in degrees.
        ry (float): Rotation angle around local Y in degrees.
        rz (float): Rotation angle around local Z in degrees.
    """
    shapes: list[str] = dcc.curve.resolve_curves([node_name])
    if not shapes:
        return

    pivot: list[float] = cmds.xform(
        node_name, query=True, worldSpace=True, rotatePivot=True
    )
    pivot_pos: tuple[float, float, float] = (pivot[0], pivot[1], pivot[2])
    for shape in shapes:
        cmds.rotate(
            rx,
            ry,
            rz,
            f"{shape}.cv[*]",
            pivot=pivot_pos,
            objectSpace=True,
            relative=True,
        )


def _create_offset_hierarchy(
    base_name: str,
    offset_count: int,
) -> tuple[str | None, str | None]:
    """Creates nested offset transform nodes for a controller.

    Args:
        base_name (str): Base name used for naming offset nodes.
        offset_count (int): Number of nested offset null transforms to create.

    Returns:
        tuple[str | None, str | None]: A tuple of (top_node, bottom_node), or
            (None, None) when offset_count is zero or less.
    """
    top_node: str | None = None
    parent_node: str | None = None

    for index in range(offset_count):
        offset_name: str = f"{base_name}Offset{index}_null"
        if parent_node:
            parent_node = cmds.createNode(
                "transform",
                name=offset_name,
                parent=parent_node,
                skipSelect=True,
            )
        else:
            parent_node = cmds.createNode(
                "transform",
                name=offset_name,
                skipSelect=True,
            )
            top_node = parent_node

    return top_node, parent_node


def create_controller(
    curves_data: list[dcc.curve.CurveData],
    node_name: str = DEFAULT_NAME,
    radius: float = 1.0,
    offset_count: int = 0,
    target_matrix: OpenMaya.MMatrix | None = None,
) -> str:
    """Creates a single controller with optional offset groups.

    Args:
        curves_data (list[dcc.curve.CurveData]): Serialized NURBS curve
            definitions.
        node_name (str, optional): Desired transform node name.
            Defaults to DEFAULT_NAME.
        radius (float, optional): Uniform scale factor for curve CVs.
            Defaults to 1.0.
        offset_count (int, optional): Number of nested offset null transforms.
            Defaults to 0.
        target_matrix (OpenMaya.MMatrix | None, optional): World matrix to
            snap the controller hierarchy to. Defaults to None.

    Returns:
        str: Full DAG path of the created controller transform node, or an
            empty string if curve creation failed.
    """
    resolved_name: str = node_name.strip() or DEFAULT_NAME
    top_node: str | None
    parent_node: str | None
    top_node, parent_node = _create_offset_hierarchy(
        resolved_name, offset_count
    )

    controller: str = dcc.curve.create_curve(resolved_name, None, curves_data)
    if not controller:
        if top_node and cmds.objExists(top_node):
            cmds.delete(top_node)
        return ""

    _scale_curve_cvs(controller, radius)

    if parent_node:
        controller = cmds.parent(controller, parent_node)[0]
        root_node: str = top_node or controller
    else:
        root_node = controller

    if target_matrix is not None:
        cmds.xform(root_node, matrix=list(target_matrix), worldSpace=True)

    return cmds.ls(controller, long=True)[0]


def create_controllers_from_selection(
    selection: list[str],
    curves_data: list[dcc.curve.CurveData],
    each: bool = False,
    align: bool = True,
    node_name: str = DEFAULT_NAME,
    radius: float = 1.0,
    offset_count: int = 0,
) -> list[str]:
    """Creates controllers aligned to selected items or at world origin.

    Args:
        selection (list[str]): Flattened list of selected Maya objects or
            components.
        curves_data (list[dcc.curve.CurveData]): Serialized NURBS curve
            definitions.
        each (bool, optional): True to create one controller per selected item,
            False to create one at the combined center. Defaults to False.
        align (bool, optional): True to match target component or loop frame,
            False for world orientation. Defaults to True.
        node_name (str, optional): Desired transform node name.
            Defaults to DEFAULT_NAME.
        radius (float, optional): Uniform scale factor for curve CVs.
            Defaults to 1.0.
        offset_count (int, optional): Number of nested offset null transforms.
            Defaults to 0.

    Returns:
        list[str]: Full DAG paths of the created controller transforms.
    """
    matrices: list[OpenMaya.MMatrix] = _resolve_target_matrices(
        selection, each=each, align=align
    )
    if not matrices:
        return []

    created: list[str] = []
    for target_matrix in matrices:
        controller: str = create_controller(
            curves_data=curves_data,
            node_name=node_name,
            radius=radius,
            offset_count=offset_count,
            target_matrix=target_matrix,
        )
        if controller:
            created.append(controller)

    return created


def _mirror_signs(across: int) -> tuple[float, float, float]:
    """Returns axis reflection signs for the specified world mirror plane.

    Args:
        across (int): Mirror plane index (0: XY, 1: YZ, 2: XZ).

    Returns:
        tuple[float, float, float]: Reflection multipliers (sx, sy, sz).
    """
    if across == 0:
        return (1.0, 1.0, -1.0)
    if across == 2:
        return (1.0, -1.0, 1.0)
    return (-1.0, 1.0, 1.0)


def _compute_mirrored_matrix(
    world_matrix: OpenMaya.MMatrix,
    across: int,
    behavior: bool,
) -> OpenMaya.MMatrix:
    """Computes a right-handed mirrored world matrix without negative scale.

    Args:
        world_matrix (OpenMaya.MMatrix): Source node world matrix.
        across (int): Mirror plane index (0: XY, 1: YZ, 2: XZ).
        behavior (bool): True for Behavior mirroring (axis flip preserving
            right-handedness), False for Orientation mirroring (world rotation
            preserved).

    Returns:
        OpenMaya.MMatrix: Orthonormal mirrored world transformation matrix.
    """
    sx: float
    sy: float
    sz: float
    sx, sy, sz = _mirror_signs(across)

    x_axis: OpenMaya.MVector = OpenMaya.MVector(
        world_matrix[0], world_matrix[1], world_matrix[2]
    ).normal()
    y_axis: OpenMaya.MVector = OpenMaya.MVector(
        world_matrix[4], world_matrix[5], world_matrix[6]
    ).normal()
    z_axis: OpenMaya.MVector = (x_axis ^ y_axis).normal()
    y_axis = (z_axis ^ x_axis).normal()

    if behavior:
        rx: float = -sx
        ry: float = -sy
        rz: float = -sz
        x_axis = OpenMaya.MVector(x_axis.x * rx, x_axis.y * ry, x_axis.z * rz)
        y_axis = OpenMaya.MVector(y_axis.x * rx, y_axis.y * ry, y_axis.z * rz)
        z_axis = OpenMaya.MVector(z_axis.x * rx, z_axis.y * ry, z_axis.z * rz)

    px: float = world_matrix[12] * sx
    py: float = world_matrix[13] * sy
    pz: float = world_matrix[14] * sz

    return OpenMaya.MMatrix(
        [
            [x_axis.x, x_axis.y, x_axis.z, 0.0],
            [y_axis.x, y_axis.y, y_axis.z, 0.0],
            [z_axis.x, z_axis.y, z_axis.z, 0.0],
            [px, py, pz, 1.0],
        ]
    )


def _filter_top_level_transforms(nodes: list[str]) -> list[str]:
    """Filters out descendant transforms when an ancestor is also selected.

    Args:
        nodes (list[str]): Full DAG paths of selected transform nodes.

    Returns:
        list[str]: Top-level transform DAG paths preserving selection order.
    """
    unique: list[str] = list(dict.fromkeys(nodes))
    node_set: set[str] = set(unique)
    roots: list[str] = []

    for node in unique:
        parts: list[str] = node.split("|")
        has_selected_ancestor: bool = False
        for idx in range(2, len(parts)):
            ancestor: str = "|".join(parts[:idx])
            if ancestor in node_set:
                has_selected_ancestor = True
                break

        if not has_selected_ancestor:
            roots.append(node)

    return roots


def _set_world_matrix_unlocked(
    node: str,
    matrix: OpenMaya.MMatrix,
) -> None:
    """Applies a world matrix to a transform while preserving attribute locks.

    Args:
        node (str): Target transform DAG path.
        matrix (OpenMaya.MMatrix): World matrix to apply.
    """
    attrs: tuple[str, ...] = (
        "tx",
        "ty",
        "tz",
        "rx",
        "ry",
        "rz",
        "sx",
        "sy",
        "sz",
    )
    locked: list[str] = []
    for attr in attrs:
        plug: str = f"{node}.{attr}"
        if cmds.getAttr(plug, lock=True):
            cmds.setAttr(plug, lock=False)
            locked.append(plug)

    try:
        cmds.xform(
            node,
            matrix=[matrix[i] for i in range(16)],
            worldSpace=True,
        )
    finally:
        for plug in locked:
            cmds.setAttr(plug, lock=True)


def _reset_local_transform_unlocked(node: str) -> None:
    """Resets a transform's local TRS to identity while preserving locks.

    Args:
        node (str): Target transform DAG path.
    """
    defaults: tuple[tuple[str, float], ...] = (
        ("tx", 0.0),
        ("ty", 0.0),
        ("tz", 0.0),
        ("rx", 0.0),
        ("ry", 0.0),
        ("rz", 0.0),
        ("sx", 1.0),
        ("sy", 1.0),
        ("sz", 1.0),
    )
    locked: list[str] = []
    for attr, _ in defaults:
        plug: str = f"{node}.{attr}"
        if cmds.getAttr(plug, lock=True):
            cmds.setAttr(plug, lock=False)
            locked.append(plug)

    try:
        for attr, value in defaults:
            cmds.setAttr(f"{node}.{attr}", value)
    finally:
        for plug in locked:
            cmds.setAttr(plug, lock=True)


def _collect_transform_pairs(
    src_node: str,
    dup_node: str,
) -> list[tuple[str, str]]:
    """Collects paired source and duplicated transforms in top-down order.

    Args:
        src_node (str): Source transform DAG path.
        dup_node (str): Duplicated transform DAG path.

    Returns:
        list[tuple[str, str]]: Ordered list of (src_path, dup_path) tuples.
    """
    pairs: list[tuple[str, str]] = [(src_node, dup_node)]

    src_children: list[str] = [
        child
        for child in (
            cmds.listRelatives(src_node, children=True, fullPath=True) or []
        )
        if cmds.nodeType(child) == "transform"
    ]
    dup_children: list[str] = [
        child
        for child in (
            cmds.listRelatives(dup_node, children=True, fullPath=True) or []
        )
        if cmds.nodeType(child) == "transform"
    ]

    for src_child, dup_child in zip(src_children, dup_children):
        pairs.extend(_collect_transform_pairs(src_child, dup_child))

    return pairs


def _resolve_mirrored_parent(
    src_root: str,
    search: str,
    replace: str,
) -> str | None:
    """Finds a matching mirrored parent node if one exists in the scene.

    Args:
        src_root (str): Full DAG path of the source root transform.
        search (str): Search substring for side replacement.
        replace (str): Replacement substring for side replacement.

    Returns:
        str | None: Full DAG path of the mirrored parent if found, or None to
            keep the original parent.
    """
    if not search or search == replace:
        return None

    parents: list[str] = (
        cmds.listRelatives(src_root, parent=True, fullPath=True) or []
    )
    if not parents:
        return None

    parent_short: str = parents[0].split("|")[-1]
    if search not in parent_short:
        return None

    candidate_name: str = parent_short.replace(search, replace)
    matches: list[str] = cmds.ls(candidate_name, type="transform", long=True)
    if len(matches) == 1:
        return matches[0]

    return None


def _rename_by_pattern(
    node: str,
    source_name: str,
    search: str,
    replace: str,
) -> str:
    """Renames a node by replacing the search substring in the source name.

    Args:
        node (str): Target node DAG path.
        source_name (str): Short name of the original source node.
        search (str): Substring to search for.
        replace (str): Replacement substring.

    Returns:
        str: Full DAG path of the node after optional renaming.
    """
    if not search or search == replace:
        return node

    if search not in source_name:
        return node

    new_name: str = source_name.replace(search, replace)
    if not new_name or new_name == source_name:
        return node

    renamed: str = cmds.rename(node, new_name)
    return cmds.ls(renamed, long=True)[0]


def _mirror_curve_cvs(
    src_shape: str,
    dst_shape: str,
    across: int,
) -> None:
    """Copies and mirrors world-space CV positions from source to target curve.

    Args:
        src_shape (str): Full DAG path of the source nurbsCurve shape.
        dst_shape (str): Full DAG path of the destination nurbsCurve shape.
        across (int): Mirror plane index (0: XY, 1: YZ, 2: XZ).
    """
    sx: float
    sy: float
    sz: float
    sx, sy, sz = _mirror_signs(across)

    src_fn: OpenMaya.MFnNurbsCurve = OpenMaya.MFnNurbsCurve(
        dcc.node.to_dag_path(src_shape)
    )
    dst_fn: OpenMaya.MFnNurbsCurve = OpenMaya.MFnNurbsCurve(
        dcc.node.to_dag_path(dst_shape)
    )

    src_cvs: OpenMaya.MPointArray = src_fn.cvPositions(OpenMaya.MSpace.kWorld)
    mirrored_cvs: OpenMaya.MPointArray = OpenMaya.MPointArray()
    for pt in src_cvs:
        mirrored_cvs.append(
            OpenMaya.MPoint(pt.x * sx, pt.y * sy, pt.z * sz, pt.w)
        )

    dst_fn.setCVPositions(mirrored_cvs, OpenMaya.MSpace.kWorld)
    dst_fn.updateCurve()


def mirror_controller(
    root: str,
    across: int = 1,
    behavior: bool = True,
    search: str = "_L_",
    replace: str = "_R_",
) -> str:
    """Mirrors a controller hierarchy across a world plane without OPM.

    When mirroring in Behavior mode on a directly selected controller transform
    that contains NURBS curve shapes, an offset null transform is automatically
    inserted above the mirrored controller so its local channels stay zeroed.

    Args:
        root (str): Full DAG path of the source root transform.
        across (int, optional): Mirror plane index (0: XY, 1: YZ, 2: XZ).
            Defaults to 1.
        behavior (bool, optional): True for Behavior mirroring, False for
            Orientation mirroring. Defaults to True.
        search (str, optional): Substring to replace in mirrored node names.
            Defaults to "_L_".
        replace (str, optional): Replacement substring for mirrored node names.
            Defaults to "_R_".

    Returns:
        str: Full DAG path of the top-level mirrored transform node.
    """
    src_root: str = cmds.ls(root, long=True)[0]
    dup_root: str = cmds.duplicate(src_root, returnRootsOnly=True)[0]
    dup_root = cmds.ls(dup_root, long=True)[0]

    transform_pairs: list[tuple[str, str]] = _collect_transform_pairs(
        src_root, dup_root
    )

    # Record mirrored target matrices and curve shape UUID pairs up front.
    node_records: list[tuple[str, str, OpenMaya.MMatrix]] = []
    curve_records: list[tuple[str, str]] = []
    for src_node, dup_node in transform_pairs:
        src_uuid: str = cmds.ls(src_node, uuid=True)[0]
        dup_uuid: str = cmds.ls(dup_node, uuid=True)[0]
        raw_mat: list[float] = cmds.xform(
            src_node, query=True, matrix=True, worldSpace=True
        )
        mirrored_mat: OpenMaya.MMatrix = _compute_mirrored_matrix(
            OpenMaya.MMatrix(raw_mat), across=across, behavior=behavior
        )
        node_records.append((src_uuid, dup_uuid, mirrored_mat))

        src_shapes: list[str] = dcc.curve.resolve_curves([src_node])
        dup_shapes: list[str] = dcc.curve.resolve_curves([dup_node])
        for src_shape, dup_shape in zip(src_shapes, dup_shapes):
            curve_records.append(
                (
                    cmds.ls(src_shape, uuid=True)[0],
                    cmds.ls(dup_shape, uuid=True)[0],
                )
            )

    # Reparent under mirrored parent if a matching opposite parent exists.
    mirrored_parent: str | None = _resolve_mirrored_parent(
        src_root, search, replace
    )
    if mirrored_parent:
        dup_root_uuid: str = node_records[0][1]
        current_dup_root: str = cmds.ls(dup_root_uuid, long=True)[0]
        cmds.parent(current_dup_root, mirrored_parent)

    # Rename duplicated transforms bottom-up to preserve DAG hierarchy.
    for src_uuid, dup_uuid, _ in reversed(node_records):
        src_path: str = cmds.ls(src_uuid, long=True)[0]
        src_short: str = src_path.split("|")[-1]
        dup_path: str = cmds.ls(dup_uuid, long=True)[0]
        dup_path = _rename_by_pattern(dup_path, src_short, search, replace)
        dcc.node.normalize_shape_name(dup_path)

    # Insert an offset null above directly selected curve roots in Behavior mode.
    root_has_curves: bool = bool(dcc.curve.resolve_curves([src_root]))
    result_root_uuid: str = node_records[0][1]

    if behavior and root_has_curves:
        dup_root_path: str = cmds.ls(node_records[0][1], long=True)[0]
        dup_root_short: str = dup_root_path.split("|")[-1]
        dup_parents: list[str] = (
            cmds.listRelatives(dup_root_path, parent=True, fullPath=True) or []
        )
        if dup_parents:
            offset_null: str = cmds.createNode(
                "transform",
                name=f"{dup_root_short}Offset0_null",
                parent=dup_parents[0],
                skipSelect=True,
            )
        else:
            offset_null = cmds.createNode(
                "transform",
                name=f"{dup_root_short}Offset0_null",
                skipSelect=True,
            )

        offset_null = cmds.ls(offset_null, long=True)[0]
        _set_world_matrix_unlocked(offset_null, node_records[0][2])
        cmds.parent(dup_root_path, offset_null)
        dup_root_path = cmds.ls(node_records[0][1], long=True)[0]
        _reset_local_transform_unlocked(dup_root_path)
        result_root_uuid = cmds.ls(offset_null, uuid=True)[0]

        for _, dup_uuid, target_mat in node_records[1:]:
            dup_path = cmds.ls(dup_uuid, long=True)[0]
            _set_world_matrix_unlocked(dup_path, target_mat)
    else:
        for _, dup_uuid, target_mat in node_records:
            dup_path = cmds.ls(dup_uuid, long=True)[0]
            _set_world_matrix_unlocked(dup_path, target_mat)

    # Mirror curve CV positions in world space after transforms are finalized.
    for src_shape_uuid, dup_shape_uuid in curve_records:
        src_shape_path: str = cmds.ls(src_shape_uuid, long=True)[0]
        dup_shape_path: str = cmds.ls(dup_shape_uuid, long=True)[0]
        _mirror_curve_cvs(src_shape_path, dup_shape_path, across=across)

    return cmds.ls(result_root_uuid, long=True)[0]


def mirror_controllers(
    selection: list[str],
    across: int = 1,
    behavior: bool = True,
    search: str = "_L_",
    replace: str = "_R_",
) -> list[str]:
    """Mirrors selected controller hierarchies across a world plane.

    Args:
        selection (list[str]): Selected transform node names or DAG paths.
        across (int, optional): Mirror plane index (0: XY, 1: YZ, 2: XZ).
            Defaults to 1.
        behavior (bool, optional): True for Behavior mirroring, False for
            Orientation mirroring. Defaults to True.
        search (str, optional): Substring to replace in mirrored node names.
            Defaults to "_L_".
        replace (str, optional): Replacement substring for mirrored node names.
            Defaults to "_R_".

    Returns:
        list[str]: Full DAG paths of the created top-level mirrored transforms.
    """
    long_nodes: list[str] = cmds.ls(*selection, type="transform", long=True)
    roots: list[str] = _filter_top_level_transforms(long_nodes)
    if not roots:
        return []

    created: list[str] = []
    for root in roots:
        mirrored: str = mirror_controller(
            root=root,
            across=across,
            behavior=behavior,
            search=search,
            replace=replace,
        )
        if mirrored:
            created.append(mirrored)

    return created


def main(unique_id: str = "") -> None:
    """Initializes and displays the main application window.

    Args:
        unique_id (str, optional): A unique identifier for restoring
            window states. Defaults to "".
    """
    window: MainWindow = MainWindow(unique_id=unique_id)
    window.show()
