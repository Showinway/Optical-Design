"""New CAD pieces retain scale and move only with their own carriage."""

import os
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import numpy as np
import pyvista as pv
from PySide6.QtWidgets import QApplication

from optolayout import view3d
from optolayout.assembly import STAGES, mounting_height, update_mounts
from optolayout.model import Component, Layout, Table


def test_models():
    for typ, stem in (("stage_em_lss90", "EM-LSS90-300C1"), ("delay_odl600", "ODL600_M-Step")):
        c = Component("stage", typ, 650, 250, optics={"position_mm": 0})
        z = 87.7 if typ == "delay_odl600" else 0
        before = view3d.part_model(typ, z, c)
        assert len(before) == 2
        c.optics["position_mm"] = 100
        after = view3d.part_model(typ, z, c)
        np.testing.assert_allclose(after[0][0].points, before[0][0].points)
        np.testing.assert_allclose(after[1][0].points, before[1][0].points + [100, 0, 0], atol=1e-4)
        raw = view3d._vendor(stem + "_carriage.step")
        np.testing.assert_allclose(before[1][0].points, raw.points - [0, 0, z], atol=1e-4)
    for typ, stem in (("spdm25b", "SPDM25B"), ("lbspcm4", "LBSPCM-4")):
        m = view3d.part_model(typ, 50.8)[0][0]
        raw = view3d._vendor(stem + ".step")
        np.testing.assert_array_equal(m.points, raw.points)
        assert m.n_cells < 20000


def test_world_geometry():
    s = Component("stage", "stage_em_lss90", 650, 300, angle=90, sch_id="s", optics={"position_mm": 50})
    m = Component("optic", "mirror_1in", 0, 0, mount=dict(stage_id="s", x_mm=0, y_mm=0,
                  angle_deg=0, height_mm=50.8), auto_angle=False)
    lay = Layout(table=Table(width=1500, height=1000), components={s.id: s, m.id: m})
    update_mounts(lay)
    assert (m.x, m.y, m.angle) == (650, 250, 90)
    assert mounting_height(lay, m, "grid") == 95.8
    p = pv.Plotter(off_screen=True)
    try:
        acts = view3d.populate(p, lay)
        assert len(acts[s.id]) == 2
        expected = view3d._place(view3d.part_model(m.type, 95.8)[0][0], m.angle, m.x, m.y, 95.8)
        np.testing.assert_allclose(acts[m.id][0].mapper.dataset.bounds, expected.bounds, atol=1e-4)
        assert p.actors["posts"].mapper.dataset.bounds.z_min >= 45 - 1e-3
    finally:
        p.close()


def test_fallback():
    saved_dir, saved_cache = view3d.MESH_DIR, dict(view3d._mesh_cache)
    try:
        view3d.MESH_DIR = Path(tempfile.mkdtemp())
        view3d._mesh_cache.clear()
        for typ in (*STAGES, "spdm25b", "lbspcm4"):
            parts = view3d.part_model(typ, 50.8)
            assert parts and all(m.n_points for m, _, _ in parts)
            assert parts[0][1] != "#888888"
    finally:
        view3d.MESH_DIR = saved_dir
        view3d._mesh_cache.clear()
        view3d._mesh_cache.update(saved_cache)


if __name__ == "__main__":
    app = QApplication.instance() or QApplication([])
    test_models()
    test_world_geometry()
    test_fallback()
    print("New device CAD, moving carriage, mounted optic height and fallback PASS")
