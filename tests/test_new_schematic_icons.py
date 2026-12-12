"""Regression checks for the four user-approved schematic palette symbols."""

import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(os.environ.get("OPTOLAYOUT_ROOT", Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(ROOT))

from PySide6.QtGui import QColor, QImage, QPainter
from PySide6.QtWidgets import QApplication

from optolayout.schematic import SCH_SYMBOLS

app = QApplication.instance() or QApplication([])
SIZE = 240
SCALE = 5
CENTER = SIZE // 2


def render(kind: str) -> QImage:
    image = QImage(SIZE, SIZE, QImage.Format_ARGB32)
    image.fill(QColor("white"))
    painter = QPainter(image)
    painter.setRenderHint(QPainter.Antialiasing)
    painter.translate(CENTER, CENTER)
    painter.scale(SCALE, SCALE)
    SCH_SYMBOLS[kind](painter)
    painter.end()
    return image


def count_color(image: QImage, color: str, *, x0=0, x1=SIZE, y0=0, y1=SIZE, tolerance=8) -> int:
    target = QColor(color)
    count = 0
    for y in range(y0, y1):
        for x in range(x0, x1):
            pixel = image.pixelColor(x, y)
            if max(abs(pixel.red() - target.red()), abs(pixel.green() - target.green()),
                   abs(pixel.blue() - target.blue())) <= tolerance:
                count += 1
    return count


def local_pixel(image: QImage, x: float, y: float) -> QColor:
    return image.pixelColor(round(CENTER + x * SCALE), round(CENTER + y * SCALE))


def test_attenuator_has_four_ordered_gray_bands():
    image = render("attenuator")
    values = [local_pixel(image, 0, y).red() for y in (-9, -3, 3, 9)]
    assert values[0] < values[1] < values[2] < values[3]


def test_grating_has_reflected_ray_and_vertical_back_edge():
    image = render("grating")
    assert count_color(image, "#b77fd0", x0=0, x1=CENTER, y0=0, y1=CENTER) > 20
    for y in (-9, 0, 9):
        pixel = local_pixel(image, 8, y)
        assert max(pixel.red(), pixel.green(), pixel.blue()) < 80


def test_spectrometer_contains_blue_spectrum_curve():
    image = render("spectrometer")
    assert count_color(image, "#3e6f91") > 20


def test_filter_changes_purple_input_to_green_output():
    image = render("filter")
    assert count_color(image, "#b77fd0", x0=0, x1=CENTER) > 20
    assert count_color(image, "#2e9e3e", x0=CENTER, x1=SIZE) > 20


if __name__ == "__main__":
    for test in (test_attenuator_has_four_ordered_gray_bands,
                 test_grating_has_reflected_ray_and_vertical_back_edge,
                 test_spectrometer_contains_blue_spectrum_curve,
                 test_filter_changes_purple_input_to_green_output):
        test()
    print("new schematic icons ok")
