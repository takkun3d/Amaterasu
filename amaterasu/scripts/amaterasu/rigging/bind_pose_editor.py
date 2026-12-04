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
"""Manages bind poses by adding, removing, and combining dagPose members."""

from __future__ import annotations

from maya import cmds

from amaterasu.base import dcc, framework, utils, widgets
from amaterasu.base.qt import QtCore, QtWidgets

__product__: str = "Bind Pose Editor"
__version__: str = "1.10"
_logger: utils.Logger = utils.get_logger(__product__)


class Settings(framework.ToolSettings):
    """Settings for the Bind Pose Editor tool.

    Attributes:
        window_geo (framework.Variant[str]): The saved window geometry.
    """

    window_geo: framework.Variant[str] = framework.Variant("")


# TODO: Consider moving to amaterasu.base (e.g., widgets).
class NodeListWidget(QtWidgets.QListWidget):
    """List widget for displaying and renaming Maya scene nodes.

    Signals:
        node_renamed (str, str): Emitted when a node is renamed with
            (old_name, new_name).
    """

    node_renamed: QtCore.Signal = QtCore.Signal(str, str)

    def __init__(self, parent: QtWidgets.QWidget | None = None) -> None:
        """Initializes the node list widget.

        Args:
            parent (QtWidgets.QWidget | None, optional): The parent widget.
                Defaults to None.
        """
        super().__init__(parent)
        self.itemChanged.connect(self.on_item_changed)

    def add_node(self, node: str) -> QtWidgets.QListWidgetItem:
        """Adds a single editable node item to the list.

        Args:
            node (str): The Maya node name to add.

        Returns:
            QtWidgets.QListWidgetItem: The created list widget item.
        """
        item: QtWidgets.QListWidgetItem = QtWidgets.QListWidgetItem(node)
        item.setFlags(item.flags() | QtCore.Qt.ItemFlag.ItemIsEditable)
        item.setData(QtCore.Qt.ItemDataRole.UserRole, node)
        self.addItem(item)
        return item

    def add_nodes(self, nodes: list[str]) -> list[QtWidgets.QListWidgetItem]:
        """Adds multiple editable node items to the list.

        Args:
            nodes (list[str]): The list of Maya node names to add.

        Returns:
            list[QtWidgets.QListWidgetItem]: The created list widget items.
        """
        return [self.add_node(node) for node in nodes]

    def texts(self) -> list[str]:
        """Returns the text of all items in the list.

        Returns:
            list[str]: A list of item texts.
        """
        return [self.item(i).text() for i in range(self.count())]

    def selected_texts(self) -> list[str]:
        """Returns the text of currently selected items in the list.

        Returns:
            list[str]: A list of selected item texts.
        """
        return [item.text() for item in self.selectedItems()]

    def revert_text(self, item: QtWidgets.QListWidgetItem, text: str) -> None:
        """Reverts the item text without triggering itemChanged signals.

        Args:
            item (QtWidgets.QListWidgetItem): The target list widget item.
            text (str): The text string to restore.
        """
        self.blockSignals(True)
        try:
            item.setText(text)
        finally:
            self.blockSignals(False)

    @dcc.undo
    def on_item_changed(self, item: QtWidgets.QListWidgetItem) -> None:
        """Renames the corresponding Maya node when an item text is edited.

        Args:
            item (QtWidgets.QListWidgetItem): The modified list widget item.
        """
        old_name: str = item.data(QtCore.Qt.ItemDataRole.UserRole)
        new_name: str = item.text()
        if old_name == new_name or not new_name.strip():
            self.revert_text(item, old_name)
            return

        if not cmds.objExists(old_name):
            self.revert_text(item, old_name)
            return

        try:
            renamed: str = cmds.rename(old_name, new_name)
            self.blockSignals(True)
            try:
                item.setText(renamed)
                item.setData(QtCore.Qt.ItemDataRole.UserRole, renamed)
            finally:
                self.blockSignals(False)

            self.node_renamed.emit(old_name, renamed)

        except RuntimeError as e:
            _logger.error("Failed to rename node: %s", e)
            self.revert_text(item, old_name)


class DagPoseManager(QtWidgets.QWidget):
    """Widget for managing scene dagPose nodes.

    Signals:
        pose_selected (str): Emitted when a dagPose item is selected.
    """

    pose_selected: QtCore.Signal = QtCore.Signal(str)

    def __init__(
        self,
        parent: QtWidgets.QWidget | None = None,
        flag: QtCore.Qt.WindowType = QtCore.Qt.WindowType.Widget,
    ) -> None:
        """Initializes the dagPose manager widget.

        Args:
            parent (QtWidgets.QWidget | None, optional): The parent widget.
                Defaults to None.
            flag (QtCore.Qt.WindowType, optional): The Qt window flags.
                Defaults to Widget.
        """
        super().__init__(parent, flag)

        main_layout: QtWidgets.QVBoxLayout = QtWidgets.QVBoxLayout(self)
        main_layout.setContentsMargins(0, 0, 0, 0)

        header_layout: QtWidgets.QHBoxLayout = QtWidgets.QHBoxLayout()
        header_layout.setSpacing(0)
        main_layout.addLayout(header_layout)

        label: QtWidgets.QLabel = QtWidgets.QLabel("DAG Pose", self)
        header_layout.addWidget(label)
        header_layout.addStretch(True)

        button: widgets.IconButton = widgets.IconButton(self)
        button.set_icon("a_add.png")
        button.setToolTip("Create new dag pose")
        button.clicked.connect(self.create_dag_pose)
        header_layout.addWidget(button)

        button = widgets.IconButton(self)
        button.set_icon("a_reset.png")
        button.setToolTip("Reset dag pose")
        button.clicked.connect(self.reset_dag_pose)
        header_layout.addWidget(button)

        button = widgets.IconButton(self)
        button.set_icon("a_human.png")
        button.setToolTip("Go to bind pose")
        button.clicked.connect(self.go_to_bind_pose)
        header_layout.addWidget(button)

        button = widgets.IconButton(self)
        button.set_icon("a_group_human.png")
        button.setToolTip("Combine dag pose")
        button.clicked.connect(self.combine_dag_pose)
        header_layout.addWidget(button)

        button = widgets.IconButton(self)
        button.set_icon("a_trash.png")
        button.setToolTip("Delete dag pose")
        button.clicked.connect(self.delete_dag_pose)
        header_layout.addWidget(button)

        button = widgets.IconButton(self)
        button.set_icon("a_update.png")
        button.setToolTip("Update UI")
        button.clicked.connect(self.update_ui)
        header_layout.addWidget(button)

        self.__list: NodeListWidget = NodeListWidget(self)
        self.__list.setSelectionMode(
            QtWidgets.QAbstractItemView.SelectionMode.ExtendedSelection
        )
        self.__list.setAlternatingRowColors(True)
        self.__list.itemSelectionChanged.connect(self.selection_changed)
        self.__list.node_renamed.connect(lambda *args: self.selection_changed())
        main_layout.addWidget(self.__list)

        self.update_ui()

    def update_ui(self) -> None:
        """Refreshes the list with all dagPose nodes in the scene."""
        self.__list.clear()
        self.__list.add_nodes(cmds.ls(type="dagPose") or [])

    @dcc.undo
    def selection_changed(self) -> None:
        """Selects the first chosen dagPose node and emits pose_selected."""
        selection: list[str] = self.__list.selected_texts()
        if selection:
            cmds.select(selection[0], replace=True)
            self.pose_selected.emit(selection[0])
        else:
            self.pose_selected.emit("")

    @dcc.undo
    def create_dag_pose(self) -> None:
        """Creates a new dagPose node from the selected transforms."""
        selection: list[str] = cmds.ls(selection=True, type="transform") or []
        if not selection:
            _logger.error("Select transform nodes to create a bind pose.")
            return

        dag_pose: str = cmds.dagPose(selection, save=True, selection=True)  # type: ignore

        self.__list.clearSelection()
        item: QtWidgets.QListWidgetItem = self.__list.add_node(dag_pose)
        item.setSelected(True)
        self.__list.scrollToItem(item)

    @dcc.undo
    def reset_dag_pose(self) -> None:
        """Resets the selected dagPose nodes to the current pose."""
        dag_poses: list[str] = self.__list.selected_texts()
        if not dag_poses:
            return

        for dag_pose in dag_poses:
            members: list[str] = get_members(dag_pose)
            if members:
                cmds.dagPose(*members, name=dag_pose, reset=True)

    @dcc.undo
    def go_to_bind_pose(self) -> None:
        """Restores the scene transforms to the selected bind poses."""
        dag_poses: list[str] = self.__list.selected_texts()
        if not dag_poses:
            return

        for dag_pose in dag_poses:
            cmds.dagPose(dag_pose, restore=True)

    @dcc.undo
    def combine_dag_pose(self) -> None:
        """Combines multiple selected dagPose nodes into a single node."""
        dag_poses: list[str] = self.__list.selected_texts()
        if len(dag_poses) < 2:
            _logger.error("Select two or more items from the list to combine.")
            return

        dag_pose: str = combine_bind_pose(dag_poses[0], dag_poses[1:])

        items: list[QtWidgets.QListWidgetItem] = self.__list.selectedItems()
        self.__list.clearSelection()
        for item in items:
            self.__list.takeItem(self.__list.row(item))

        item: QtWidgets.QListWidgetItem = self.__list.add_node(dag_pose)
        item.setSelected(True)

    @dcc.undo
    def delete_dag_pose(self) -> None:
        """Deletes the selected dagPose nodes from the scene and list."""
        dag_poses: list[str] = self.__list.selected_texts()
        if not dag_poses:
            return

        cmds.delete(*dag_poses)

        items: list[QtWidgets.QListWidgetItem] = self.__list.selectedItems()
        self.__list.clearSelection()
        for item in items:
            self.__list.takeItem(self.__list.row(item))


class DagPoseMemberManager(QtWidgets.QWidget):
    """Widget for managing member nodes of a specific dagPose."""

    def __init__(
        self,
        parent: QtWidgets.QWidget | None = None,
        flag: QtCore.Qt.WindowType = QtCore.Qt.WindowType.Widget,
    ) -> None:
        """Initializes the dagPose member manager widget.

        Args:
            parent (QtWidgets.QWidget | None, optional): The parent widget.
                Defaults to None.
            flag (QtCore.Qt.WindowType, optional): The Qt window flags.
                Defaults to Widget.
        """
        super().__init__(parent, flag)
        self.__current_pose: str = ""

        main_layout: QtWidgets.QVBoxLayout = QtWidgets.QVBoxLayout(self)
        main_layout.setContentsMargins(0, 0, 0, 0)

        header_layout: QtWidgets.QHBoxLayout = QtWidgets.QHBoxLayout()
        header_layout.setSpacing(0)
        main_layout.addLayout(header_layout)

        label: QtWidgets.QLabel = QtWidgets.QLabel("Members", self)
        header_layout.addWidget(label)
        header_layout.addStretch(True)

        button: widgets.IconButton = widgets.IconButton(self)
        button.set_icon("a_add.png")
        button.setToolTip("Add members")
        button.clicked.connect(self.add_member)
        header_layout.addWidget(button)

        button = widgets.IconButton(self)
        button.set_icon("a_remove.png")
        button.setToolTip("Remove members")
        button.clicked.connect(self.remove_member)
        header_layout.addWidget(button)

        button = widgets.IconButton(self)
        button.set_icon("a_human.png")
        button.setToolTip("Go to bind pose")
        button.clicked.connect(self.go_to_bind_pose)
        header_layout.addWidget(button)

        self.__list: NodeListWidget = NodeListWidget(self)
        self.__list.setSelectionMode(
            QtWidgets.QAbstractItemView.SelectionMode.ExtendedSelection
        )
        self.__list.setAlternatingRowColors(True)
        self.__list.itemSelectionChanged.connect(self.selection_changed)
        main_layout.addWidget(self.__list)

    def update_ui(self, bind_pose: str = "") -> None:
        """Updates the member list for the specified dagPose node.

        Args:
            bind_pose (str, optional): The target dagPose node name.
                Defaults to "".
        """
        self.__list.clear()
        self.__current_pose = bind_pose
        if not bind_pose:
            return

        self.__list.add_nodes(get_members(bind_pose))

    @dcc.undo
    def selection_changed(self) -> None:
        """Selects the Maya scene nodes matching the selected list items."""
        selection: list[str] = self.__list.selected_texts()
        if selection:
            cmds.select(*selection, replace=True)
        else:
            cmds.select(clear=True)

    @dcc.undo
    def add_member(self) -> None:
        """Adds selected transform nodes to the current dagPose."""
        if not self.__current_pose:
            return

        selection: list[str] = cmds.ls(selection=True, type="transform") or []
        if not selection:
            _logger.error("Select transform nodes to add to the bind pose.")
            return

        existing_members: set[str] = set(self.__list.texts())
        new_members: list[str] = [
            node for node in selection if node not in existing_members
        ]
        if not new_members:
            return

        cmds.dagPose(
            *new_members,
            name=self.__current_pose,
            addToPose=True,
            selection=True,
        )
        self.__list.add_nodes(new_members)

    @dcc.undo
    def remove_member(self) -> None:
        """Removes selected items from the current dagPose."""
        selected_items: list[QtWidgets.QListWidgetItem] = (
            self.__list.selectedItems()
        )
        if not self.__current_pose or not selected_items:
            return

        members: list[str] = self.__list.selected_texts()
        cmds.dagPose(
            *members, name=self.__current_pose, remove=True, selection=True
        )

        current_members: set[str] = set(get_members(self.__current_pose))
        self.__list.clearSelection()
        for item in selected_items:
            if item.text() in current_members:
                _logger.warning("Cannot remove member: %s", item.text())
                continue

            self.__list.takeItem(self.__list.row(item))

    @dcc.undo
    def go_to_bind_pose(self) -> None:
        """Restores the selected member nodes to their bind pose."""
        if not self.__current_pose:
            return

        go_to_bind_pose(self.__current_pose, self.__list.selected_texts())


class MainWindow(framework.ToolWindow[Settings]):
    """Main window for the Bind Pose Editor tool."""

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
        self.resize(500, 400)

    def create_ui(self, parent: QtWidgets.QWidget) -> None:
        """Creates the tool-specific user interface elements.

        Args:
            parent (QtWidgets.QWidget): The parent widget for UI containment.
        """
        main_layout: QtWidgets.QHBoxLayout = QtWidgets.QHBoxLayout(parent)
        main_layout.setContentsMargins(0, 0, 0, 0)

        dag_pose_mgr: DagPoseManager = DagPoseManager(parent)
        main_layout.addWidget(dag_pose_mgr)

        members_mgr: DagPoseMemberManager = DagPoseMemberManager(parent)
        main_layout.addWidget(members_mgr)

        dag_pose_mgr.pose_selected.connect(members_mgr.update_ui)

        settings: Settings = self.tool_settings()
        settings.window_geo.bind(
            setter=self.restoreGeometry,
            getter=self.saveGeometry,
            encoder=utils.qt_to_ascii,
            decoder=utils.ascii_to_qt,
        )


# TODO: Consider moving to amaterasu.base (e.g., dcc.rig).
def get_members(bind_pose: str) -> list[str]:
    """Returns member transform nodes belonging to the given dagPose.

    Args:
        bind_pose (str): The target dagPose node name.

    Returns:
        list[str]: A list of member node names.
    """
    return cmds.dagPose(bind_pose, query=True, members=True) or []  # type: ignore


# TODO: Consider moving to amaterasu.base (e.g., dcc.rig).
def go_to_bind_pose(bind_pose: str, targets: list[str] | None = None) -> None:
    """Restores specified target members to their bind pose transforms.

    Args:
        bind_pose (str): The target dagPose node name.
        targets (list[str] | None, optional): Specific member nodes to
            restore. If empty or None, no members are changed. Defaults to None.
    """
    if not targets:
        return

    target_set: set[str] = set(targets)
    members: list[str] = get_members(bind_pose)
    matrix_dict: dict[str, list[float]] = {}
    for member in members:
        if member in target_set:
            continue

        matrix_dict[member] = cmds.xform(
            member,
            query=True,
            matrix=True,
            objectSpace=True,
        )  # type: ignore

    cmds.dagPose(bind_pose, restore=True)

    for member, matrix in matrix_dict.items():
        cmds.xform(member, matrix=matrix, objectSpace=True)  # type: ignore


# TODO: Consider moving to amaterasu.base (e.g., dcc.rig).
def combine_bind_pose(base_bind_pose: str, source_bind_poses: list[str]) -> str:
    """Merges multiple dagPose nodes into a single unified bind pose.

    Args:
        base_bind_pose (str): The primary dagPose node name to keep.
        source_bind_poses (list[str]): Additional dagPose nodes to merge.

    Returns:
        str: The name of the newly created combined dagPose node.
    """
    members: set[str] = set(get_members(base_bind_pose))
    cmds.dagPose(base_bind_pose, restore=True)
    cmds.delete(base_bind_pose)

    for source_bind_pose in source_bind_poses:
        members |= set(get_members(source_bind_pose))
        cmds.dagPose(source_bind_pose, restore=True)
        cmds.delete(source_bind_pose)

    return cmds.dagPose(
        *list(members),
        name=base_bind_pose,
        save=True,
        selection=True,
        bindPose=True,
    )  # type: ignore


def main(unique_id: str = "") -> None:
    """Initializes and displays the main application window.

    Args:
        unique_id (str, optional): A unique identifier for restoring
            window states. Defaults to "".
    """
    window: MainWindow = MainWindow(unique_id=unique_id)
    window.show()
