"""Unregistered QPainter symbol proposals; run to export PNG and SVG previews."""

import os
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QPointF, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QFont, QFontDatabase, QImage, QPainter, QPen, QPolygonF
from PySide6.QtSvg import QSvgGenerator
from PySide6.QtWidgets import QApplication

INK = "#1a1a1a"
VIOLET = "#b77fd0"
BLUE = "#3e6f91"


def pen(color=INK, width=1.6):
    return QPen(QColor(color), width, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)


def line(p, x0, y0, x1, y1):
    p.drawLine(QPointF(x0, y0), QPointF(x1, y1))


def translation_stage(p):
    p.setPen(pen())
    p.setBrush(QColor("#e2e5e6"))
    p.drawRect(QRectF(-17, -7, 34, 14))
    for y in (-4, 4):
        line(p, -16, y, 16, y)
    p.setBrush(QColor("#fafaf8"))
    p.drawRect(QRectF(-9, -10, 18, 20))
    for x in (-5, 5):
        for y in (-6, 6):
            p.drawEllipse(QPointF(x, y), 0.9, 0.9)
    p.setPen(pen(BLUE, 1.3))
    line(p, -14, 16, 14, 16)
    p.drawPolyline(QPolygonF([QPointF(-10, 13), QPointF(-14, 16), QPointF(-10, 19)]))
    p.drawPolyline(QPolygonF([QPointF(10, 13), QPointF(14, 16), QPointF(10, 19)]))


def photodetector(p):
    p.setPen(pen(VIOLET, 1.6))
    line(p, -21, 0, -8, 0)
    p.drawPolyline(QPolygonF([QPointF(-13, -3), QPointF(-8, 0), QPointF(-13, 3)]))
    p.setPen(pen())
    p.setBrush(QColor("#e5e7e7"))
    p.drawRect(QRectF(-7, -10, 17, 20))
    p.setBrush(QColor("#bfdce7"))
    p.drawRect(QRectF(-7, -6, 4, 12))
    p.setPen(pen(BLUE, 1.3))
    path = QPolygonF([QPointF(10, 2), QPointF(13, 2), QPointF(15, -4),
                      QPointF(17, 5), QPointF(19, 0), QPointF(22, 0)])
    p.drawPolyline(path)


def counter(p):
    p.setPen(pen())
    p.setBrush(QColor("#e5e7e7"))
    p.drawRect(QRectF(-19, -12, 38, 24))
    p.setBrush(QColor("#fbfbf8"))
    p.drawRect(QRectF(-14, -8, 28, 9))
    p.setFont(QFont("Arial", 5))
    p.drawText(QRectF(-14, -8, 28, 9), Qt.AlignCenter, "123")
    p.setPen(pen(BLUE, 1.2))
    p.drawPolyline(QPolygonF([QPointF(-14, 7), QPointF(-10, 7), QPointF(-10, 3),
                             QPointF(-6, 3), QPointF(-6, 7), QPointF(2, 7),
                             QPointF(2, 3), QPointF(6, 3), QPointF(6, 7), QPointF(14, 7)]))


DRAFTS = [("Translation stage", "位移台 · 导轨与滑台", translation_stage),
          ("Photodetector", "光电探测器 · 入光窗口与模拟信号", photodetector),
          ("Counter (type pending)", "计数器 · 类型待源文件确认", counter)]


def paint_preview(p):
    p.fillRect(QRectF(0, 0, 920, 430), QColor("white"))
    p.setPen(QColor(INK))
    p.setFont(QFont("Microsoft YaHei", 15))
    p.drawText(QRectF(28, 18, 860, 36), "新器件 Symbol 草案（尚未接入软件）")
    p.setFont(QFont("Microsoft YaHei", 10))
    p.setPen(QColor("#686868"))
    p.drawText(QRectF(28, 58, 460, 26), "左：列表尺寸   右：放大细节")
    for i, (name, caption, draw) in enumerate(DRAFTS):
        y = 132 + i * 108
        p.save()
        p.translate(49, y)
        p.scale(30 / 46, 30 / 46)
        draw(p)
        p.restore()
        p.setFont(QFont("Arial", 11))
        p.setPen(QColor(INK))
        p.drawText(QRectF(77, y - 15, 340, 30), name)
        p.setFont(QFont("Microsoft YaHei", 10))
        p.setPen(QColor("#686868"))
        p.drawText(QRectF(77, y + 15, 420, 28), caption)
        p.save()
        p.translate(735, y)
        p.scale(2.1, 2.1)
        draw(p)
        p.restore()


if __name__ == "__main__":
    app = QApplication.instance() or QApplication([])
    for filename in ("arial.ttf", "msyh.ttc"):
        font_path = Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts" / filename
        if font_path.exists():
            QFontDatabase.addApplicationFont(str(font_path))
    folder = Path(__file__).resolve().parent
    image = QImage(1840, 860, QImage.Format_ARGB32)
    image.fill(QColor("white"))
    painter = QPainter(image)
    painter.setRenderHint(QPainter.Antialiasing)
    painter.scale(2, 2)
    paint_preview(painter)
    painter.end()
    assert image.save(str(folder / "component-symbol-drafts.png"))
    svg = QSvgGenerator()
    svg.setFileName(str(folder / "component-symbol-drafts.svg"))
    svg.setSize(QSize(920, 430))
    svg.setViewBox(QRectF(0, 0, 920, 430))
    painter = QPainter(svg)
    paint_preview(painter)
    painter.end()
    print("Symbol previews exported.")
