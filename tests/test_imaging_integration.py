"""Palette, actual beam drawing, wavelength updates, geometry and compatibility."""

import os
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import numpy as np
from PySide6.QtCore import QTimer, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from optolayout import view3d
from optolayout.app import MainWindow
from optolayout.assembly import optical_link_error
from optolayout.imaging_ui import ImagingDialog, open_imaging_dialog
from optolayout.imaging import objective_response
from optolayout.model import Layout, SchElement, SchLink
from optolayout.schematic import MODE_LINK, SchDeleteCmd
from optolayout.wavelengths import inherited_wavelength, propagation_changes


def build():
    w = MainWindow()
    for eid, kind, x in (("tls", "variable_laser", 0), ("obj", "objective", 160), ("ccd", "ccd", 320)):
        w.sch_scene.add_element(SchElement(eid, kind, x=x, label=eid.upper()))
    w.tabs.setCurrentIndex(0)
    w.resize(1400, 900)
    w.show()
    QApplication.processEvents()
    w.sch_page.view.fit()
    return w


def test_beam_drawing_and_ui():
    w = build()
    sch = w.sch_scene.sch
    assert sch.elements["tls"].optics.get("wavelength_nm") is None
    assert inherited_wavelength(sch, "tls", 405) is None
    sch.elements["tls"].optics = {"wavelength_nm": 532.25}
    w.scene.sync_from_schematic()
    pg = w.sch_page
    pg.set_mode(MODE_LINK)
    for eid in ("tls", "obj", "ccd"):
        point = pg.view.mapFromScene(w.sch_scene.el_items[eid].scenePos())
        QTest.mouseClick(pg.view.viewport(), Qt.LeftButton, pos=point)
    assert len(sch.links) == 2
    assert {b.wavelength_nm for b in sch.links.values()} == {532.25}
    assert {b.wavelength_nm for b in w.scene.layout.beams.values()} == {532.25}
    # The CCD is a terminal, not a pass-through camera box.
    point = pg.view.mapFromScene(w.sch_scene.el_items["obj"].scenePos())
    QTest.mouseClick(pg.view.viewport(), Qt.LeftButton, pos=point)
    assert len(sch.links) == 2 and pg.view.link_from is None
    # Custom connection wavelengths are visible, editable and undoable.
    link = next(iter(sch.links.values()))
    pg.props.show_obj(link)
    assert "532.25" in pg.props.wavelength.currentText()
    pg.props.wavelength_value.setText("633.125")
    pg.props._custom_wl_changed()
    assert link.wavelength_nm == 633.125
    w.scene.undo.undo()
    assert link.wavelength_nm == 532.25
    link.wavelength_nm = 532.123456789
    pg.props.show_obj(link)
    pg.props._custom_wl_changed()  # simply leaving the field must not round its value
    assert link.wavelength_nm == 532.123456789
    link.wavelength_nm = 532.25
    pg.props.show_obj(link)
    for invalid in ("nan", "-1", "inf"):
        pg.props.wavelength_value.setText(invalid)
        pg.props._custom_wl_changed()
        assert link.wavelength_nm == 532.25
    pg.props.show_obj(sch.elements["ccd"])
    assert pg.props.device_btn.isVisible()
    # Source edit + requested path update is one undoable action in the real app.
    c = w.scene.layout.component_for("tls")
    def accept():
        dlg = QApplication.activeModalWidget()
        assert isinstance(dlg, ImagingDialog)
        dlg.fields["wavelength_nm"].setText("780.5")
        dlg.apply_wavelength.setChecked(True)
        dlg.accept()
    QTimer.singleShot(0, accept)
    assert open_imaging_dialog(w.scene, c.id, w)
    assert {b.wavelength_nm for b in sch.links.values()} == {780.5}
    w.scene.undo.undo()
    assert sch.elements["tls"].optics["wavelength_nm"] == 532.25
    assert {b.wavelength_nm for b in sch.links.values()} == {532.25}
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "imaging.json"
        w.scene.layout.save(path)
        loaded = Layout.load(path)
        assert {e.kind for e in loaded.schematic.elements.values()} == {"objective", "ccd", "variable_laser"}
        assert loaded.schematic.elements["tls"].optics["wavelength_nm"] == 532.25
    # Last connection deletion must update Layout too, and Undo restores it.
    links = list(sch.links)
    w.scene.undo.push(SchDeleteCmd(w.sch_scene, [], links))
    assert not sch.links and not w.scene.layout.beams
    w.scene.undo.undo()
    assert len(sch.links) == len(w.scene.layout.beams) == 2
    w.scene.undo.setClean()
    w.close()


def test_mixed_sources_and_bidirectional_objective():
    w = build()
    sch = w.sch_scene.sch
    sch.elements["tls"].optics = {"wavelength_nm": 405.2}
    w.sch_scene.add_link(SchLink("a", "tls", "obj", wavelength_nm=405.2))
    w.sch_scene.add_link(SchLink("b", "obj", "ccd", wavelength_nm=405.2))
    w.sch_scene.add_element(SchElement("other", "laser"))
    w.sch_scene.add_link(SchLink("c", "other", "obj", wavelength_nm=626))
    assert inherited_wavelength(sch, "obj", 405) is None
    changed = propagation_changes(sch, "tls", 800)
    assert set(changed) == {"a"}  # leaves the mixed-source output and other source untouched
    assert not optical_link_error(sch.elements["obj"], sch.elements["ccd"])
    assert optical_link_error(sch.elements["ccd"], sch.elements["obj"])
    assert optical_link_error(sch.elements["obj"], sch.elements["tls"])
    # A passive objective accepts either traversal direction with ordinary optical parts.
    assert not optical_link_error(sch.elements["obj"], sch.elements["other"])
    assert not optical_link_error(sch.elements["other"], sch.elements["obj"])
    sch.elements["obj"].optics = {"wavelength_nm": 900, "wavelength_min_nm": 400, "wavelength_max_nm": 700}
    response = objective_response(sch.elements["obj"], w.scene.layout)
    assert any("outside" in warning for warning in response["warnings"])
    w.scene.undo.setClean()
    w.close()


def test_cad_and_fallback():
    from optolayout.mounts3d import footprint, optic_height
    cases = (("objective_hp50", "Objective-HP50", 96), ("ccd_hsc410", "CCD-HSC410", 321.5),
             ("laser_lbl_model", "Laser-LBL", 210))
    for typ, stem, width in cases:
        raw = view3d._vendor(stem + ".step")
        assert raw is not None and 0 < raw.n_cells < 20000
        drawn = view3d.part_model(typ, 50.8)[0][0]
        np.testing.assert_array_equal(drawn.points, raw.points)
        assert abs((raw.bounds.x_max - raw.bounds.x_min) - width) < .2
        fp = footprint(typ)
        assert fp and abs((fp[1] - fp[0]) - width) < .2
        if typ != "objective_hp50":
            assert abs(raw.bounds.z_min + optic_height(typ, "grid")) < .1
    original_dir, original_cache = view3d.MESH_DIR, dict(view3d._mesh_cache)
    try:
        view3d.MESH_DIR = Path(tempfile.mkdtemp())
        view3d._mesh_cache.clear()
        for typ, _, _ in cases:
            pieces = view3d.part_model(typ, 50.8)
            assert pieces and pieces[0][1] != "#888888"
    finally:
        view3d.MESH_DIR = original_dir
        view3d._mesh_cache.clear()
        view3d._mesh_cache.update(original_cache)


if __name__ == "__main__":
    app = QApplication.instance() or QApplication([])
    for test in (test_beam_drawing_and_ui, test_mixed_sources_and_bidirectional_objective, test_cad_and_fallback):
        test()
    print("Imaging integration, free wavelengths, optical ports, persistence and CAD PASS")
