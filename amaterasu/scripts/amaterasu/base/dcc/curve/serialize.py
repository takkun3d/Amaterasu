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
"""Provides serialization and preset storage utilities for Maya NURBS curves."""

from __future__ import annotations

import json
import pathlib
import re

from maya.api import OpenMaya

from amaterasu.base.dcc.curve.icon import generate_curve_icon
from amaterasu.base.dcc.curve.preset import (
    CurveData,
    CurvePreset,
    make_preset_id,
)
from amaterasu.base.dcc.curve.query import resolve_curves
from amaterasu.base.dcc.node.dag import to_dag_path

_INVALID_NAME_PATTERN: re.Pattern[str] = re.compile(r'[\\/:*?"<>|]')

_FORM_TO_INT: dict[int, int] = {
    OpenMaya.MFnNurbsCurve.kOpen: 0,
    OpenMaya.MFnNurbsCurve.kClosed: 1,
    OpenMaya.MFnNurbsCurve.kPeriodic: 2,
}


def is_valid_preset_name(name: str) -> bool:
    """Checks whether a preset name is safe for use as a filename.

    Args:
        name (str): Candidate preset name.

    Returns:
        bool: True if non-empty and free of reserved filesystem characters.
    """
    stripped: str = name.strip()
    if not stripped or stripped in (".", ".."):
        return False

    return _INVALID_NAME_PATTERN.search(stripped) is None


def extract_curve_data(node_name: str) -> list[CurveData]:
    """Extracts local-space NURBS curve data from a transform or curve node.

    Args:
        node_name (str): Transform or shape node name containing NURBS curves.

    Returns:
        list[CurveData]: Extracted curve definitions for all non-intermediate
            NURBS curve shapes.
    """
    shapes: list[str] = resolve_curves([node_name])
    curves_data: list[CurveData] = []

    for shape in shapes:
        dag_path: OpenMaya.MDagPath = to_dag_path(shape)
        curve_fn: OpenMaya.MFnNurbsCurve = OpenMaya.MFnNurbsCurve(dag_path)
        degree: int = curve_fn.degree
        form: int = _FORM_TO_INT.get(curve_fn.form, 0)
        cvs: OpenMaya.MPointArray = curve_fn.cvPositions(
            OpenMaya.MSpace.kObject
        )

        cv_count: int = curve_fn.numSpans if form == 2 else len(cvs)
        points: list[list[float]] = [
            [float(cvs[idx].x), float(cvs[idx].y), float(cvs[idx].z)]
            for idx in range(cv_count)
        ]

        curve_info: CurveData = {
            "degree": degree,
            "points": points,
            "form": form,
        }
        if form != 2:
            knots: list[float] = [float(k) for k in curve_fn.knots()]
            curve_info["knots"] = knots

        curves_data.append(curve_info)

    return curves_data


def load_curve_preset(json_path: pathlib.Path | str) -> list[CurveData]:
    """Loads serialized NURBS curve definitions from a JSON preset file.

    Args:
        json_path (pathlib.Path | str): Path to the preset JSON file.

    Returns:
        list[CurveData]: Loaded curve data list, or an empty list if missing
            or invalid.
    """
    path: pathlib.Path = pathlib.Path(json_path)
    if not path.is_file():
        return []

    try:
        with path.open("r", encoding="utf-8") as handle:
            raw: object = json.load(handle)
    except (OSError, json.JSONDecodeError):
        return []

    if not isinstance(raw, list):
        return []

    return raw  # type: ignore[return-value]


def save_curve_preset(
    node_name: str,
    preset_name: str,
    save_dir: pathlib.Path | str,
    is_user: bool = True,
    icon_size: int = 64,
) -> CurvePreset:
    """Extracts NURBS curve data from a node and saves JSON and PNG files.

    Args:
        node_name (str): Transform node name or DAG path with NURBS curves.
        preset_name (str): Base filename for the saved preset.
        save_dir (pathlib.Path | str): Destination directory for preset files.
        is_user (bool, optional): Whether to tag the returned preset as a user
            preset. Defaults to True.
        icon_size (int, optional): Generated icon resolution in pixels.
            Defaults to 64.

    Returns:
        CurvePreset: Metadata for the newly saved preset.

    Raises:
        ValueError: If preset_name is invalid or node_name has no NURBS curves.
    """
    clean_name: str = preset_name.strip()
    if not is_valid_preset_name(clean_name):
        raise ValueError(f"Invalid preset name: '{preset_name}'.")

    curves_data: list[CurveData] = extract_curve_data(node_name)
    if not curves_data:
        raise ValueError(f"No NURBS curves found under '{node_name}'.")

    target_dir: pathlib.Path = pathlib.Path(save_dir)
    target_dir.mkdir(parents=True, exist_ok=True)

    json_path: pathlib.Path = target_dir / f"{clean_name}.json"
    with json_path.open("w", encoding="utf-8") as handle:
        json.dump(curves_data, handle, indent=4)

    icon_path: pathlib.Path = target_dir / f"{clean_name}.png"
    generate_curve_icon(node_name, icon_path, size=icon_size)

    return CurvePreset(
        preset_id=make_preset_id(clean_name, is_user=is_user),
        name=clean_name,
        json_path=json_path,
        icon_path=icon_path,
        is_user=is_user,
    )


def rename_curve_preset(
    preset: CurvePreset,
    new_name: str,
) -> CurvePreset:
    """Renames an existing user curve preset and its accompanying icon file.

    Args:
        preset (CurvePreset): The existing preset metadata.
        new_name (str): The new preset name.

    Returns:
        CurvePreset: Updated preset metadata.

    Raises:
        ValueError: If the preset is read-only or the new name is invalid.
        FileExistsError: If a preset with new_name already exists in the same
            directory.
    """
    if not preset.is_user:
        raise ValueError("Cannot rename a built-in system preset.")

    clean_name: str = new_name.strip()
    if not is_valid_preset_name(clean_name):
        raise ValueError(f"Invalid preset name: '{new_name}'.")

    new_json: pathlib.Path = preset.json_path.with_name(f"{clean_name}.json")
    new_icon: pathlib.Path = preset.icon_path.with_name(f"{clean_name}.png")

    if new_json != preset.json_path and new_json.exists():
        raise FileExistsError(f"Preset '{clean_name}' already exists.")

    if preset.json_path.is_file():
        preset.json_path.rename(new_json)

    if preset.icon_path.is_file():
        preset.icon_path.rename(new_icon)

    return CurvePreset(
        preset_id=make_preset_id(clean_name, is_user=True),
        name=clean_name,
        json_path=new_json,
        icon_path=new_icon,
        is_user=True,
    )


def delete_curve_preset(preset: CurvePreset) -> None:
    """Deletes a user curve preset JSON file and its accompanying PNG icon.

    Args:
        preset (CurvePreset): The user preset metadata to delete.

    Raises:
        ValueError: If attempting to delete a built-in system preset.
    """
    if not preset.is_user:
        raise ValueError("Cannot delete a built-in system preset.")

    if preset.json_path.is_file():
        preset.json_path.unlink()

    if preset.icon_path.is_file():
        preset.icon_path.unlink()


def list_curve_presets(
    system_dir: pathlib.Path | str | None = None,
    user_dir: pathlib.Path | str | None = None,
) -> list[CurvePreset]:
    """Lists available built-in and user curve presets from disk.

    Args:
        system_dir (pathlib.Path | str | None, optional): Directory containing
            built-in system JSON/PNG presets. Defaults to None.
        user_dir (pathlib.Path | str | None, optional): Directory containing
            user-saved JSON/PNG presets. Defaults to None.

    Returns:
        list[CurvePreset]: Combined list of system presets followed by user
            presets, sorted alphabetically by name within each group.
    """
    presets: list[CurvePreset] = []
    sources: list[tuple[pathlib.Path | str | None, bool]] = [
        (system_dir, False),
        (user_dir, True),
    ]

    for directory, is_user in sources:
        if directory is None:
            continue

        dir_path: pathlib.Path = pathlib.Path(directory)
        if not dir_path.is_dir():
            continue

        json_files: list[pathlib.Path] = sorted(
            dir_path.glob("*.json"),
            key=lambda p: p.stem.lower(),
        )
        for json_path in json_files:
            name: str = json_path.stem
            presets.append(
                CurvePreset(
                    preset_id=make_preset_id(name, is_user=is_user),
                    name=name,
                    json_path=json_path,
                    icon_path=json_path.with_suffix(".png"),
                    is_user=is_user,
                )
            )

    return presets
