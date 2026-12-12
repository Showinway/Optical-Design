"""Create a component/interaction example and previews, without experiment data."""

import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import pyvista as pv
from PySide6.QtGui import QFont, QFontDatabase
from PySide6.QtWidgets import QApplication

from optolayout.app import MainWindow
from optolayout.imaging_ui import ImagingDialog
from optolayout.model import Beam, Component, Layout, SchElement, SchLink, Table
from optolayout.symbols import SYMBOLS
from optolayout.view3d import populate


def demo_layout():
    lay = Layout(table=Table(name="Objective, CCD and free-wavelength source", width=1450, height=650))
    configs = [
        ("tls", "variable_laser", "laser_lbl_model", "TLS1", 250, 300, 0, {"wavelength_nm": 532.25}),
        ("obj", "objective", "objective_hp50", "OBJ1", 650, 300, 0,
         {"wavelength_nm": 532.25, "immersion_n": 1.0}),
        ("ccd", "ccd", "ccd_hsc410", "CCD1", 1000, 300, 180, {}),
    ]
    for i, (eid, kind, typ, label, x, y, angle, optics) in enumerate(configs):
        el = SchElement(eid, kind, x=i * 160, y=0, label=label, part=typ, optics=optics,
                        notes="Component demonstration only; source wavelength and air index are example settings.")
        lay.schematic.elements[eid] = el
        c = Component("c_" + eid, typ, x, y, angle=angle, label=label, sch_id=eid,
                      part_number=SYMBOLS[typ].default_part, optics=optics.copy(), pinned=True)
        lay.components[c.id] = c
    for i, (a, b) in enumerate((("tls", "obj"), ("obj", "ccd"))):
        bid = "k" + str(i)
        lay.schematic.links[bid] = SchLink(bid, a, b, color="#2e9e3e", wavelength_nm=532.25)
        lay.beams[bid] = Beam(bid, "c_" + a, "c_" + b, color="#2e9e3e", wavelength_nm=532.25)
    return lay


if __name__ == "__main__":
    app = QApplication.instance() or QApplication([])
    for name in ("arial.ttf", "segoeui.ttf", "msyh.ttc"):
        QFontDatabase.addApplicationFont(str(Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts" / name))
    app.setFont(QFont("Segoe UI", 9))
    folder = ROOT / "docs" / "objective-ccd-laser-v1-2026-11-27"
    folder.mkdir(parents=True, exist_ok=True)
    lay = demo_layout()
    lay.save(ROOT / "examples" / "objective_ccd_variable_laser.json")
    w = MainWindow()
    w.scene.set_layout(lay)
    w.sch_scene.set_layout(lay)
    w.scene.sync_from_schematic()
    w.resize(1500, 1000)
    w.tabs.setCurrentIndex(0)
    w.show()
    app.processEvents()
    w.fit_current()
    app.processEvents()
    w.sch_scene.el_items["tls"].setSelected(True)
    w.grab().save(str(folder / "schematic-preview.png"))
    w.tabs.setCurrentIndex(1)
    w.fit_current()
    app.processEvents()
    w.scene.clearSelection()
    w.scene.comp_items["c_obj"].setSelected(True)
    w.grab().save(str(folder / "layout-preview.png"))
    for cid, name in (("c_tls", "laser-settings.png"), ("c_obj", "objective-settings.png"),
                      ("c_ccd", "ccd-settings.png")):
        dialog = ImagingDialog(lay.components[cid], lay, w, can_apply_wavelength=True)
        dialog.show()
        app.processEvents()
        dialog.grab().save(str(folder / name))
        dialog.close()
    w.scene.undo.setClean()
    w.close()
    plotter = pv.Plotter(off_screen=True, window_size=(1500, 1000))
    plotter.set_background("#f4f5f7")
    populate(plotter, lay)
    plotter.view_isometric()
    plotter.camera.zoom(1.1)
    plotter.screenshot(str(folder / "3d-preview.png"))
    plotter.close()
    print("Imaging example and 6 previews generated.")
