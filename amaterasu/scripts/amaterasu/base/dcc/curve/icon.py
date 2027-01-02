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
"""Provides functions for generating 2D/3D icons from Maya NURBS curves."""

from __future__ import annotations

import math
import pathlib

from maya.api import OpenMaya

from amaterasu.base.dcc.curve.query import resolve_curves
from amaterasu.base.dcc.node.dag import to_dag_path
from amaterasu.base.qt import QtCore, QtGui


def _sample_curve_local_points(
    shape_path: str,
) -> list[tuple[float, float, float]]:
    """Samples local-space 3D points along a single NURBS curve shape.

    Args:
        shape_path (str): Full DAG path to a nurbsCurve shape node.

    Returns:
        list[tuple[float, float, float]]: Ordered local-space XYZ coordinates.
    """
    dag_path: OpenMaya.MDagPath = to_dag_path(shape_path)
    curve_fn: OpenMaya.MFnNurbsCurve = OpenMaya.MFnNurbsCurve(dag_path)
    degree: int = curve_fn.degree
    form: int = curve_fn.form

    if degree == 1:
        cvs: OpenMaya.MPointArray = curve_fn.cvPositions(
            OpenMaya.MSpace.kObject
        )
        points: list[tuple[float, float, float]] = [
            (pt.x, pt.y, pt.z)
            for pt in cvs  # type: ignore
        ]
        if (
            form != OpenMaya.MFnNurbsCurve.kOpen
            and points
            and points[0] != points[-1]
        ):
            points.append(points[0])

        return points

    spans: int = curve_fn.numSpans
    samples: int = max(32, spans * 4)
    min_u: float
    max_u: float
    min_u, max_u = curve_fn.knotDomain

    points = []
    for idx in range(samples):
        ratio: float = idx / float(samples - 1)
        param: float = min_u + (max_u - min_u) * ratio
        pt: OpenMaya.MPoint = curve_fn.getPointAtParam(
            param, OpenMaya.MSpace.kObject
        )
        points.append((pt.x, pt.y, pt.z))

    if form != OpenMaya.MFnNurbsCurve.kOpen and points:
        points.append(points[0])

    return points


def generate_curve_icon(
    node_name: str,
    save_path: pathlib.Path | str,
    size: int = 64,
    padding: float = 6.0,  # 8.0
) -> bool:
    """Generates a 2D or 3D isometric PNG icon from a Maya NURBS curve.

    Args:
        node_name (str): Transform or shape node name containing NURBS curves.
        save_path (pathlib.Path | str): Output file path for the PNG image.
        size (int, optional): Width and height of the square icon in pixels.
            Defaults to 64.
        padding (float, optional): Margin around the drawn curve in pixels.
            Defaults to 6.0.

    Returns:
        bool: True if the icon was generated and saved, False otherwise.
    """
    shapes: list[str] = resolve_curves([node_name])
    if not shapes:
        return False

    lines_3d: list[list[tuple[float, float, float]]] = []
    min_x: float = float("inf")
    min_y: float = float("inf")
    min_z: float = float("inf")
    max_x: float = float("-inf")
    max_y: float = float("-inf")
    max_z: float = float("-inf")

    for shape in shapes:
        pts_3d: list[tuple[float, float, float]] = _sample_curve_local_points(
            shape
        )
        if not pts_3d:
            continue

        for px, py, pz in pts_3d:
            min_x = min(min_x, px)
            max_x = max(max_x, px)
            min_y = min(min_y, py)
            max_y = max(max_y, py)
            min_z = min(min_z, pz)
            max_z = max(max_z, pz)

        lines_3d.append(pts_3d)

    if not lines_3d:
        return False

    size_x: float = max_x - min_x
    size_y: float = max_y - min_y
    size_z: float = max_z - min_z
    epsilon: float = 1e-4

    cos30: float = math.cos(math.radians(30.0))
    sin30: float = math.sin(math.radians(30.0))

    lines_2d: list[list[QtCore.QPointF]] = []
    min_px: float = float("inf")
    min_py: float = float("inf")
    max_px: float = float("-inf")
    max_py: float = float("-inf")

    for pts_3d in lines_3d:
        pts_2d: list[QtCore.QPointF] = []
        for x, y, z in pts_3d:
            if size_z < epsilon:
                proj_x: float = x
                proj_y: float = -y
            elif size_x < epsilon:
                proj_x = z
                proj_y = -y
            elif size_y < epsilon:
                proj_x = x
                proj_y = z
            else:
                proj_x = (x - z) * cos30
                proj_y = -(y - (x + z) * sin30)

            pts_2d.append(QtCore.QPointF(proj_x, proj_y))
            min_px = min(min_px, proj_x)
            max_px = max(max_px, proj_x)
            min_py = min(min_py, proj_y)
            max_py = max(max_py, proj_y)

        lines_2d.append(pts_2d)

    width: float = max_px - min_px
    height: float = max_py - min_py
    scale: float = (size - padding * 2.0) / max(width, height, 1e-4)

    offset_x: float = (size - width * scale) / 2.0 - min_px * scale
    offset_y: float = (size - height * scale) / 2.0 - min_py * scale

    pixmap: QtGui.QPixmap = QtGui.QPixmap(size, size)
    pixmap.fill(QtCore.Qt.GlobalColor.transparent)

    painter: QtGui.QPainter = QtGui.QPainter(pixmap)
    painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)

    pen: QtGui.QPen = QtGui.QPen(QtGui.QColor("#bdbdbd"))
    pen.setWidth(3)  # 2
    pen.setCapStyle(QtCore.Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(QtCore.Qt.PenJoinStyle.RoundJoin)
    painter.setPen(pen)

    for pts_2d in lines_2d:
        polygon: QtGui.QPolygonF = QtGui.QPolygonF(
            [
                QtCore.QPointF(
                    pt.x() * scale + offset_x,
                    pt.y() * scale + offset_y,
                )
                for pt in pts_2d
            ]
        )
        painter.drawPolyline(polygon)

    # Draw 2D / 3D badge in the bottom-right corner
    # is_3d: bool = (
    #     (size_x >= epsilon) and (size_y >= epsilon) and (size_z >= epsilon)
    # )
    # label_text: str = "3D" if is_3d else "2D"

    # font: QtGui.QFont = painter.font()
    # font.setPixelSize(12)
    # font.setBold(True)
    # painter.setFont(font)

    # metrics: QtGui.QFontMetrics = painter.fontMetrics()
    # text_width: int = metrics.boundingRect(label_text).width()
    # text_height: int = metrics.height()

    # badge_w: int = text_width + 8
    # badge_h: int = text_height + 4
    # margin: int = 4
    # badge_x: int = size - badge_w - margin
    # badge_y: int = size - badge_h - margin

    # painter.setPen(QtCore.Qt.PenStyle.NoPen)
    # painter.setBrush(QtGui.QColor(0, 0, 0, 150))
    # painter.drawRoundedRect(badge_x, badge_y, badge_w, badge_h, 4, 4)

    # painter.setPen(QtGui.QColor(255, 255, 255, 230))
    # painter.drawText(
    #     badge_x,
    #     badge_y,
    #     badge_w,
    #     badge_h,
    #     QtCore.Qt.AlignmentFlag.AlignCenter,
    #     label_text,
    # )
    painter.end()

    output_path: pathlib.Path = pathlib.Path(save_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    return pixmap.save(str(output_path), "PNG")
