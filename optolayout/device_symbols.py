"""User-approved schematic glyphs for stages and photon-counting devices."""

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QPen, QPolygonF


def _pen(color="#1a1a1a", width=1.6):
    return QPen(QColor(color), width, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)


def _line(p, x0, y0, x1, y1):
    p.drawLine(QPointF(x0, y0), QPointF(x1, y1))


def stage_symbol(p):
    p.setPen(_pen())
    p.setBrush(QColor("#e2e5e6"))
    p.drawRect(QRectF(-17, -7, 34, 14))
    for y in (-4, 4):
        _line(p, -16, y, 16, y)
    p.setBrush(QColor("#fafaf8"))
    p.drawRect(QRectF(-9, -10, 18, 20))
    for x in (-5, 5):
        for y in (-6, 6):
            p.drawEllipse(QPointF(x, y), 0.9, 0.9)
    p.setPen(_pen("#3e6f91", 1.3))
    _line(p, -14, 16, 14, 16)
    p.drawPolyline(QPolygonF([QPointF(-10, 13), QPointF(-14, 16), QPointF(-10, 19)]))
    p.drawPolyline(QPolygonF([QPointF(10, 13), QPointF(14, 16), QPointF(10, 19)]))


def detector_symbol(p):
    p.setPen(_pen("#b77fd0", 1.6))
    _line(p, -21, 0, -8, 0)
    p.drawPolyline(QPolygonF([QPointF(-13, -3), QPointF(-8, 0), QPointF(-13, 3)]))
    p.setPen(_pen())
    p.setBrush(QColor("#e5e7e7"))
    p.drawRect(QRectF(-7, -10, 17, 20))
    p.setBrush(QColor("#bfdce7"))
    p.drawRect(QRectF(-7, -6, 4, 12))
    p.setPen(_pen("#3e6f91", 1.3))
    p.drawPolyline(QPolygonF([QPointF(10, 2), QPointF(13, 2), QPointF(15, -4),
                             QPointF(17, 5), QPointF(19, 0), QPointF(22, 0)]))


def counter_symbol(p):
    p.setPen(_pen())
    p.setBrush(QColor("#e5e7e7"))
    p.drawRect(QRectF(-19, -12, 38, 24))
    p.setBrush(QColor("#fbfbf8"))
    p.drawRect(QRectF(-14, -8, 28, 9))
    f = QFont("Arial")
    f.setPixelSize(7)
    p.setFont(f)
    p.drawText(QRectF(-14, -8, 28, 9), Qt.AlignCenter, "123")
    p.setPen(_pen("#3e6f91", 1.2))
    p.drawPolyline(QPolygonF([QPointF(-14, 7), QPointF(-10, 7), QPointF(-10, 3),
                             QPointF(-6, 3), QPointF(-6, 7), QPointF(2, 7),
                             QPointF(2, 3), QPointF(6, 3), QPointF(6, 7), QPointF(14, 7)]))


def objective_symbol(p):
    p.setPen(_pen("#b77fd0", 1.3))
    for y in (-5, 0, 5):
        _line(p, -22, y, -12, y)
    p.setPen(_pen(width=1.5))
    p.setBrush(QColor("#e2e5e6"))
    p.drawRect(QRectF(-12, -10, 14, 20))
    p.drawPolygon(QPolygonF([QPointF(2, -10), QPointF(11, -5), QPointF(11, 5), QPointF(2, 10)]))
    _line(p, -8, -10, -8, 10)
    p.setBrush(QColor("#bfdce7"))
    p.drawRect(QRectF(9, -5, 3, 10))
    p.setPen(_pen("#b77fd0", 1.3))
    for y in (-4, 0, 4):
        _line(p, 13, y, 22, 0)


def sample_symbol(p):
    p.setPen(_pen(width=1.5))
    p.setBrush(QColor("#d5d9dd"))
    p.drawRect(QRectF(-16, 3, 32, 11))
    p.setBrush(QColor("#bfdce7"))
    p.drawRect(QRectF(-4, -3, 8, 7))
    p.setPen(_pen("#7e52b6", 1.8))
    _line(p, -19, -14, -1, -3)
    p.drawPolyline(QPolygonF([QPointF(-7, -3), QPointF(-1, -3), QPointF(-4, -8)]))
    p.setPen(_pen("#238154", 1.8))
    _line(p, 2, -3, 19, -14)
    p.drawPolyline(QPolygonF([QPointF(13, -14), QPointF(19, -14), QPointF(16, -9)]))


def ccd_symbol(p):
    p.setPen(_pen("#b77fd0", 1.5))
    _line(p, -22, 0, -13, 0)
    _line(p, -16, -3, -13, 0)
    _line(p, -16, 3, -13, 0)
    p.setPen(_pen(width=1.5))
    p.setBrush(QColor("#e2e5e6"))
    p.drawRect(QRectF(-10, -12, 29, 24))
    p.setBrush(QColor("#bfdce7"))
    p.drawRect(QRectF(-13, -6, 5, 12))
    p.setBrush(QColor("#fbfbf8"))
    p.drawRect(QRectF(-3, -8, 16, 16))
    p.setPen(_pen("#3e6f91", 1.0))
    for x in (1, 5, 9):
        _line(p, x, -8, x, 8)
    for y in (-4, 0, 4):
        _line(p, -3, y, 13, y)
