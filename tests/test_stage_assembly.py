"""Stage movement, local mounting, undo, persistence and optical-port rules."""

import math
import os
import sys
import tempfile
from copy import deepcopy
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication, QMessageBox

from optolayout.app import MainWindow
from optolayout.assembly import (C_MM_PER_PS, local_pose, mounting_height, optical_link_error,
                                stage_for, stage_summary, stage_xy)
from optolayout.model import Component, Layout, SchElement, SchLink
from optolayout.scene import SetFieldsCmd
from optolayout.schematic import SchDeleteCmd, SchSetFieldsCmd, sch_icon
from optolayout.stage_ui import StageDialog, open_stage_dialog


def close(a, b):
    assert math.isclose(a, b, abs_tol=1e-7), (a, b)


def build():
    w = MainWindow()
    w.scene.layout.table.width, w.scene.layout.table.height = 1600, 1000
    for eid, kind, part in (("stage", "translation_stage", "stage_em_lss90"),
                            ("mirror", "mirror", "mirror_1in"),
                            ("odl", "delay_line", "delay_odl600"),
                            ("spd", "single_photon", "spdm25b"),
                            ("cnt", "photon_counter", "lbspcm4")):
        w.sch_scene.add_element(SchElement(eid, kind, label=eid, part=part, auto_angle=False))
    lay = w.scene.layout
    s, m = lay.component_for("stage"), lay.component_for("mirror")
    w.scene.set_fields(s.id, dict(x=500, y=300, angle=30, pinned=True))
    old = dict(mount={}, x=m.x, y=m.y, angle=m.angle, pinned=m.pinned, auto_angle=m.auto_angle)
    pose = dict(stage_id="stage", x_mm=10, y_mm=20, angle_deg=15, height_mm=50.8)
    new = dict(mount=pose, x=m.x, y=m.y, angle=m.angle, pinned=True, auto_angle=False)
    w.scene.undo.push(SetFieldsCmd(w.scene, {m.id: (old, new)}, "Mount test optic"))
    return w, s, m


def test_mounted_movement_and_save():
    w, s, m = build()
    lay = w.scene.layout
    xy = stage_xy(s, 10, 20)
    close(m.x, xy[0]); close(m.y, xy[1]); close(m.angle, 45)
    close(mounting_height(lay, m, "grid"), 95.8)
    assert s.id not in w.scene.clashes or m.id not in w.scene.clashes
    el = lay.schematic.elements["stage"]
    w.scene.undo.push(SchSetFieldsCmd(w.sch_scene, {el.id: ({"optics": {}}, {"optics": {"position_mm": 50}})}, "Slide"))
    xy = stage_xy(s, 60, 20)
    close(m.x, xy[0]); close(m.y, xy[1])
    w.scene.undo.undo()
    close(m.x, stage_xy(s, 10, 20)[0])
    w.scene.undo.redo()
    before = deepcopy(m.mount)
    w.scene.undo.push(SetFieldsCmd(w.scene, {s.id: ({"x": s.x, "angle": s.angle}, {"x": 600, "angle": 90})}, "Move base"))
    close(m.x, 620); close(m.y, 240); close(m.angle, 105)
    assert m.mount == before
    w.scene.undo.undo()
    close(m.x, stage_xy(s, 60, 20)[0])
    # Dragging a child changes only its local pose; another slide preserves that pose.
    w.scene.set_fields(m.id, {"x": m.x + 5})
    local = local_pose(s, m)
    close(local["x_mm"], m.mount["x_mm"])
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "stage.json"
        lay.save(path)
        loaded = Layout.load(path)
        assert loaded.component_for("mirror").mount == m.mount
        assert loaded.component_for("stage").optics == s.optics
    legacy = Layout.from_dict({"components": [{"id": "m", "type": "mirror_1in", "x": 1, "y": 2}]})
    assert legacy.components["m"].mount == {}
    assert "mount" not in legacy.to_dict()["components"][0]
    w.scene.undo.setClean(); w.close()


def test_settings_and_delete_undo():
    w, s, m = build()
    def edit_stage():
        dlg = QApplication.activeModalWidget()
        assert isinstance(dlg, StageDialog)
        assert dlg.position.minimum() == -150 and dlg.position.maximum() == 150
        dlg.position.setValue(42)
        dlg.accept()
    QTimer.singleShot(0, edit_stage)
    assert open_stage_dialog(w.scene, s.id, w)
    close(s.optics["position_mm"], 42)
    w.scene.undo.undo()
    assert s.optics == {}
    w.tabs.setCurrentIndex(0)
    w.sch_scene.clearSelection()
    w.sch_scene.el_items["stage"].setSelected(True)
    def keep_optics():
        box = QApplication.activeModalWidget()
        assert isinstance(box, QMessageBox)
        next(b for b in box.buttons() if b.text() == "Keep optics (unmount)").click()
    QTimer.singleShot(0, keep_optics)
    before = (m.x, m.y, m.angle)
    w.a_delete.trigger()
    assert "stage" not in w.sch_scene.sch.elements and m.mount == {}
    assert (m.x, m.y, m.angle) == before
    w.scene.undo.undo()
    assert stage_for(w.scene.layout, m).sch_id == "stage"
    assert (m.x, m.y, m.angle) == before
    w.scene.undo.setClean(); w.close()


def test_symbols_and_physics():
    w, s, m = build()
    lay = w.scene.layout
    for kind in ("translation_stage", "delay_line", "single_photon", "photon_counter"):
        assert not sch_icon(kind).isNull()
    spd, cnt = lay.schematic.elements["spd"], lay.schematic.elements["cnt"]
    assert optical_link_error(lay.schematic.elements["mirror"], spd) == ""
    assert optical_link_error(spd, lay.schematic.elements["mirror"])
    assert optical_link_error(spd, cnt)
    assert optical_link_error(lay.schematic.elements["stage"], spd)
    odl = lay.component_for("odl")
    odl.optics = {"position_mm": 1, "reference_mm": 0}
    assert f"{2 / C_MM_PER_PS:g} ps" in stage_summary(odl, lay)
    w.sch_scene.add_link(SchLink("detect", "mirror", "spd", wavelength_nm=405))
    el = lay.schematic.elements["mirror"]
    old = dict(kind=el.kind, part=el.part)
    w.scene.undo.push(SchSetFieldsCmd(w.sch_scene, {el.id: (old, dict(kind="photon_counter", part="lbspcm4"))}, "Change terminal"))
    assert "detect" not in lay.schematic.links
    assert "detect" not in lay.beams
    w.scene.undo.undo()
    assert "detect" in lay.schematic.links and lay.schematic.elements["mirror"].kind == "mirror"
    w.scene.undo.setClean(); w.close()


def test_delete_legacy_child_and_group_move():
    w, s, m = build()
    before = m.mount.copy()
    old = (m.x, m.y, s.x, s.y)
    # Intentionally put the child first, as multi-selection order is not stable.
    w.scene.undo.push(SetFieldsCmd(w.scene, {
        m.id: ({"x": m.x, "y": m.y}, {"x": m.x + 20, "y": m.y + 10}),
        s.id: ({"x": s.x, "y": s.y}, {"x": s.x + 20, "y": s.y + 10})}, "Group move"))
    assert m.mount == before, (m.mount, before)
    close(m.x, old[0] + 20); close(m.y, old[1] + 10)
    w.scene.undo.undo()
    assert m.mount == before, (m.mount, before)
    close(m.x, old[0]); close(m.y, old[1])
    legacy = Component("legacy", "lens_1in", s.x, s.y, mount=dict(stage_id="stage", x_mm=0, y_mm=0,
                       angle_deg=0, height_mm=50.8), auto_angle=False)
    w.scene.add_component(legacy)
    w.tabs.setCurrentIndex(0)
    w.sch_scene.clearSelection()
    w.sch_scene.el_items["stage"].setSelected(True)
    def delete_all():
        box = QApplication.activeModalWidget()
        next(b for b in box.buttons() if b.text() == "Delete mounted optics too").click()
    QTimer.singleShot(0, delete_all)
    w.a_delete.trigger()
    assert s.id not in w.scene.layout.components and m.id not in w.scene.layout.components
    assert "legacy" not in w.scene.layout.components
    w.scene.undo.undo()
    assert w.scene.layout.components["legacy"].mount["stage_id"] == "stage"
    assert w.scene.layout.component_for("mirror").mount == before
    w.scene.undo.setClean(); w.close()


if __name__ == "__main__":
    app = QApplication.instance() or QApplication([])
    for test in (test_mounted_movement_and_save, test_settings_and_delete_undo, test_symbols_and_physics,
                 test_delete_legacy_child_and_group_move):
        test()
    print("Stage assembly: movement, dialog, undo/delete, save/load and port checks PASS")
