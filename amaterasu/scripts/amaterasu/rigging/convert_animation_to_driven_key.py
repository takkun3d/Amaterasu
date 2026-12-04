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
"""Converts keyframe animation into set driven keys."""

from __future__ import annotations

from dataclasses import dataclass

from maya import cmds

from amaterasu.base import dcc, framework, utils, widgets
from amaterasu.base.qt import QtCore, QtWidgets

__product__: str = "Convert Animation To Driven Key"
__version__: str = "1.20"
_logger: utils.Logger = utils.get_logger(__product__)


@dataclass(frozen=True)
class DrivenKeyData:
    """Stores keyframe and tangent parameters for driven key conversion.

    Attributes:
        driven_attr (str): The destination attribute plug name.
        driver_value (float): The driver attribute value at this key.
        value (float): The driven attribute value at this key.
        in_tangent_type (str): The incoming tangent type.
        out_tangent_type (str): The outgoing tangent type.
        in_x (float): The incoming tangent X component scaled for driven keys.
        in_y (float): The incoming tangent Y component.
        out_x (float): The outgoing tangent X component scaled for driven keys.
        out_y (float): The outgoing tangent Y component.
    """

    driven_attr: str
    driver_value: float
    value: float
    in_tangent_type: str
    out_tangent_type: str
    in_x: float
    in_y: float
    out_x: float
    out_y: float


class Settings(framework.ToolSettings):
    """Settings for the Convert Animation To Driven Key tool.

    Attributes:
        window_geo (framework.Variant[str]): The saved window geometry.
        driver (framework.Variant[str]): The driver attribute plug name.
        min_value (framework.Variant[float]): The minimum driver value.
        max_value (framework.Variant[float]): The maximum driver value.
    """

    window_geo: framework.Variant[str] = framework.Variant("")
    driver: framework.Variant[str] = framework.Variant("")
    min_value: framework.Variant[float] = framework.Variant(0.0)
    max_value: framework.Variant[float] = framework.Variant(1.0)


class MainWindow(framework.StandardToolWindow[Settings]):
    """Main window for the Convert Animation To Driven Key tool."""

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

    def create_ui(self, parent: QtWidgets.QWidget) -> None:
        """Creates the tool-specific user interface elements.

        Args:
            parent (QtWidgets.QWidget): The parent widget for UI containment.
        """
        main_layout: widgets.FormLayout = widgets.FormLayout(parent)

        driver = widgets.PlugPicker(parent, multi_select=False)
        main_layout.addRow(widgets.FormLabel("Driver"), driver)

        min_value = QtWidgets.QDoubleSpinBox(parent)
        min_value.setDecimals(2)
        min_value.setRange(-9999.0, 9999.0)
        main_layout.addRow(widgets.FormLabel("Min"), min_value)

        max_value = QtWidgets.QDoubleSpinBox(parent)
        max_value.setDecimals(2)
        max_value.setRange(-9999.0, 9999.0)
        main_layout.addRow(widgets.FormLabel("Max"), max_value)

        settings: Settings = self.tool_settings()
        settings.window_geo.bind(
            setter=self.restoreGeometry,
            getter=self.saveGeometry,
            encoder=utils.qt_to_ascii,
            decoder=utils.ascii_to_qt,
        )
        settings.driver.bind(
            setter=driver.set_text,
            getter=driver.text,
        )
        settings.min_value.bind(
            setter=min_value.setValue,
            getter=min_value.value,
        )
        settings.max_value.bind(
            setter=max_value.setValue,
            getter=max_value.value,
        )

    @dcc.undo
    def apply(self) -> None:
        """Validates inputs and converts animation to driven keys."""
        self.save_settings()

        drivens: list[str] = cmds.ls(selection=True) or []
        if not drivens:
            _logger.error(
                "Select at least one node to convert animation to driven keys."
            )
            return

        settings: Settings = self.tool_settings()
        if apply(
            settings.driver.value(),
            drivens,
            settings.min_value.value(),
            settings.max_value.value(),
        ):
            _logger.info("Done.")


def collect_driven_key_data(
    anim_curves: list[str],
    fps: float,
) -> tuple[list[DrivenKeyData], list[str]]:
    """Collects keyframe and tangent data from the specified animation curves.

    Args:
        anim_curves (list[str]): Animation curve node names to inspect.
        fps (float): Scene frame rate used to convert tangent X values.

    Returns:
        tuple[list[DrivenKeyData], list[str]]: A tuple containing the collected
            driven key data list and the list of animation curves to delete.
    """
    key_data_list: list[DrivenKeyData] = []
    delete_curves: list[str] = []

    for anim_curve in anim_curves:
        key_times: list[float] = cmds.keyframe(anim_curve, query=True)  # type: ignore
        if not key_times:
            continue

        driven_attrs: list[str] = cmds.listConnections(
            anim_curve, source=False, destination=True, plugs=True
        )
        if not driven_attrs:
            continue

        key_values: list[float] = cmds.keyframe(
            anim_curve, query=True, valueChange=True
        )  # type: ignore
        in_types: list[str] = cmds.keyTangent(
            anim_curve, query=True, inTangentType=True
        )  # type: ignore
        out_types: list[str] = cmds.keyTangent(
            anim_curve, query=True, outTangentType=True
        )  # type: ignore
        in_xs: list[float] = cmds.keyTangent(anim_curve, query=True, ix=True)  # type: ignore
        in_ys: list[float] = cmds.keyTangent(anim_curve, query=True, iy=True)  # type: ignore
        out_xs: list[float] = cmds.keyTangent(anim_curve, query=True, ox=True)  # type: ignore
        out_ys: list[float] = cmds.keyTangent(anim_curve, query=True, oy=True)  # type: ignore
        for driven_attr in driven_attrs:
            for (
                key_time,
                key_value,
                in_type,
                out_type,
                in_x,
                in_y,
                out_x,
                out_y,
            ) in zip(
                key_times,
                key_values,
                in_types,
                out_types,
                in_xs,
                in_ys,
                out_xs,
                out_ys,
            ):
                key_data_list.append(
                    DrivenKeyData(
                        driven_attr=driven_attr,
                        driver_value=key_time,
                        value=key_value,
                        in_tangent_type=in_type,
                        out_tangent_type=out_type,
                        in_x=in_x * fps,
                        in_y=in_y,
                        out_x=out_x * fps,
                        out_y=out_y,
                    )
                )

        delete_curves.append(anim_curve)

    return key_data_list, delete_curves


def apply(
    driver: str,
    drivens: list[str],
    min_value: float = 0.0,
    max_value: float = 1.0,
) -> bool:
    """Converts keyframe animations on driven nodes into driven keys.

    Remaps the existing animation frame range to the specified driver value
    range, recreates all keys as driven keys linked to the driver attribute,
    and preserves keyframe tangents.

    Args:
        driver (str): The driver attribute plug in "node.attribute" format.
        drivens (list[str]): Target node names containing keyframe animation.
        min_value (float, optional): The mapped minimum driver value.
            Defaults to 0.0.
        max_value (float, optional): The mapped maximum driver value.
            Defaults to 1.0.

    Returns:
        bool: True if conversion succeeded, False otherwise.
    """
    if not driver or "." not in driver or not cmds.objExists(driver):
        _logger.error(f"Invalid driver attribute: {driver}")
        return False

    all_keys: list[float] = cmds.keyframe(drivens, query=True, shape=True)  # type: ignore
    if not all_keys:
        _logger.error("No animation curves found on the selected driven nodes.")
        return False

    fps: float = dcc.scene.get_fps()
    min_frame: float = min(all_keys)
    max_frame: float = max(all_keys)

    cmds.keyframe(
        drivens,  # type: ignore
        shape=True,
        relative=True,
        timeChange=min_value - min_frame,  # type: ignore
    )
    frame_range: float = max_frame - min_frame
    if frame_range != 0.0:
        time_scale: float = (max_value - min_value) / frame_range
        cmds.scaleKey(
            drivens,  # type: ignore
            shape=True,
            timePivot=min_value,  # type: ignore
            timeScale=time_scale,
        )

    anim_curves: list[str] = cmds.keyframe(
        drivens,  # type: ignore
        query=True,
        shape=True,
        name=True,
    )
    key_data_list: list[DrivenKeyData]
    delete_curves: list[str]
    key_data_list, delete_curves = collect_driven_key_data(anim_curves, fps)
    if not key_data_list:
        _logger.error("No valid animation curves found to convert.")
        return False

    cmds.delete(*delete_curves)
    for key_data in key_data_list:
        cmds.setDrivenKeyframe(
            key_data.driven_attr,
            currentDriver=driver,
            value=key_data.value,
            driverValue=key_data.driver_value,
        )

    for key_data in key_data_list:
        cmds.keyTangent(
            key_data.driven_attr,
            edit=True,
            float=(key_data.driver_value, key_data.driver_value),
            inTangentType=key_data.in_tangent_type,
            outTangentType=key_data.out_tangent_type,
            ix=key_data.in_x,
            iy=key_data.in_y,
            ox=key_data.out_x,
            oy=key_data.out_y,
        )

    cmds.dgdirty(allPlugs=True)
    return True


def main(unique_id: str = "") -> None:
    """Initializes and displays the main application window.

    Args:
        unique_id (str, optional): A unique identifier for restoring
            window states. Defaults to "".
    """
    window: MainWindow = MainWindow(unique_id=unique_id)
    window.show()
