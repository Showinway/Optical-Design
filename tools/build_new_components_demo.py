"""Generate a runnable example and previews for the four new component types."""

import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import pyvista as pv
from PySide6.QtGui import QFont, QFontDatabase
from PySide6.QtWidgets import QApplication

from optolayout.app import MainWindow, export_scene
from optolayout.assembly import update_mounts
from optolayout.detector_ui import DeviceDialog
from optolayout.model import Beam, Component, Layout, SchElement, SchLink, Table
from optolayout.stage_ui import StageDialog
from optolayout.symbols import SYMBOLS
from optolayout.view3d import populate


def build_example():
    lay = Layout(table=Table(name="Stages and photon counting demo", width=2000, height=1100))
    items = [
        ("laser", "laser", "beam_entry", 190, 280, 0, {}, {}),
        ("stage", "translation_stage", "stage_em_lss90", 550, 300, 0, {"position_mm": 30, "reference_mm": 0}, {}),
        ("m1", "mirror", "mirror_half_in", 0, 0, 0, {}, dict(stage_id="stage", x_mm=-20, y_mm=-20, angle_deg=225, height_mm=50.8)),
        ("m2", "mirror", "mirror_half_in", 0, 0, 0, {}, dict(stage_id="stage", x_mm=-20, y_mm=20, angle_deg=135, height_mm=50.8)),
        ("spd", "single_photon", "spdm25b", 190, 320, 0,
         {"input_power_pw": 0.001, "dark_cps": 0, "integration_s": 1}, {}),
        ("counter", "photon_counter", "lbspcm4", 1650, 300, 0,
         {"gate_s": 1, "channels": {"CH1": "spd"}}, {}),
        ("odl", "delay_line", "delay_odl600", 950, 800, 0,
         {"position_mm": 100, "reference_mm": 0}, {}),
    ]
    for i, (eid, kind, typ, x, y, angle, optics, mount) in enumerate(items):
        label = {"laser": "IN", "stage": "STG1", "odl": "ODL1", "spd": "SPD1", "counter": "CNT1"}.get(eid, eid.upper())
        notes = "Demo assumptions only: 0.001 pW input, zero dark rate for this example; not device calibration." if eid == "spd" else ""
        el = SchElement(eid, kind, x=(i % 5) * 130, y=(i // 5) * 150, label=label,
                        part=typ, angle=angle, auto_angle=False, optics=optics, notes=notes)
        if eid == "stage":
            el.y = -120  # mechanical support is not an inline optical element
        lay.schematic.elements[eid] = el
        c = Component("c_" + eid, typ, x, y, angle=angle, label=label, part_number=SYMBOLS[typ].default_part,
                      sch_id=eid, pinned=True, auto_angle=False, optics=optics.copy(), mount=mount)
        lay.components[c.id] = c
    for i, (a, b) in enumerate((("laser", "m1"), ("m1", "m2"), ("m2", "spd"))):
        bid = f"k{i}"
        lay.schematic.links[bid] = SchLink(bid, a, b, color="#b0122b", wavelength_nm=850)
        lay.beams[bid] = Beam(bid, "c_" + a, "c_" + b, color="#b0122b", wavelength_nm=850)
    update_mounts(lay)
    return lay


if __name__ == "__main__":
    app = QApplication.instance() or QApplication([])
    for name in ("arial.ttf", "segoeui.ttf", "msyh.ttc"):
        QFontDatabase.addApplicationFont(str(Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts" / name))
    app.setFont(QFont("Segoe UI", 9))
    out = ROOT / "docs" / "stages-photon-v1-2026-11-27"
    out.mkdir(parents=True, exist_ok=True)
    lay = build_example()
    path = ROOT / "examples" / "stages_and_photon_counting.json"
    lay.save(path)
    # Do not open the example on disk: preview should not create an experiment logbook.
    w = MainWindow()
    w.scene.set_layout(lay)
    w.sch_scene.set_layout(lay)
    w.scene.sync_from_schematic()
    w.resize(1500, 1000)
    w.tabs.setCurrentIndex(1)
    w.show()
    app.processEvents()
    w.fit_current()
    app.processEvents()
    w.scene.comp_items["c_stage"].setSelected(True)
    w.grab().save(str(out / "layout-preview.png"))
    w.tabs.setCurrentIndex(0)
    w.fit_current()
    app.processEvents()
    w.grab().save(str(out / "schematic-preview.png"))
    for cid, filename in (("c_spd", "detector-settings.png"), ("c_counter", "counter-settings.png")):
        dlg = DeviceDialog(lay.components[cid], lay, w)
        dlg.show()
        app.processEvents()
        dlg.grab().save(str(out / filename))
        dlg.close()
    dlg = StageDialog(w.scene, lay.components["c_stage"], w)
    dlg.show()
    app.processEvents()
    dlg.grab().save(str(out / "stage-settings.png"))
    dlg.close()
    w.scene.undo.setClean()
    w.close()
    p = pv.Plotter(off_screen=True, window_size=(1500, 1000))
    p.set_background("#f4f5f7")
    populate(p, lay, studio=False)
    p.view_isometric()
    p.camera.zoom(1.1)
    p.screenshot(str(out / "3d-preview.png"))
    p.close()
    print("Example and 6 UI/3D previews generated.")
