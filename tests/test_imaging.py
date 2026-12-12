"""Run directly with Python; Qt checks use the offscreen platform."""
import math
import os
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from optolayout.imaging import (IMAGING_SPECS, OBJECTIVE_DEFAULTS, ccd_response, imaging_optics, imaging_summary,
                               normalize_imaging_optics, objective_response)
from optolayout.model import Component, Layout, SchElement


class ImagingTests(unittest.TestCase):
    def test_geometry_and_verified_objective_engraving_defaults(self):
        for typ in IMAGING_SPECS:
            self.assertEqual(normalize_imaging_optics(typ, {}), {})
        objective = objective_response(Component("o", "objective_hp50", 0, 0))
        self.assertIsNone(objective["acceptance_half_angle_deg"])
        self.assertIsNone(objective["airy_radius_um"])
        ccd = ccd_response(Component("c", "ccd_hsc410", 0, 0))
        self.assertIsNone(ccd["sensor_width_mm"])
        self.assertIn("generic CCD", imaging_summary(Component("c", "ccd_hsc410", 0, 0)))
        self.assertIn("Unspecified", imaging_summary(Component("l", "laser_lbl_model", 0, 0)))
        effective = imaging_optics(Component("o", "objective_hp50", 0, 0))
        self.assertEqual(effective, OBJECTIVE_DEFAULTS)
        self.assertEqual(effective["na"], .75)
        self.assertEqual(effective["magnification"], 50)
        self.assertEqual(effective["working_distance_mm"], 4)
        self.assertEqual(effective["focal_length_mm"], 200 / 50)
        self.assertNotIn("immersion_n", effective)
        self.assertIn("derived", IMAGING_SPECS["objective_hp50"])

    def test_ideal_objective_calculations_and_partial_unknowns(self):
        c = Component("o", "objective_hp50", 0, 0,
                      optics={"na": .5, "immersion_n": 1, "wavelength_nm": 500})
        r = objective_response(c)
        self.assertAlmostEqual(r["acceptance_half_angle_deg"], 30)
        self.assertAlmostEqual(r["airy_radius_um"], .61)
        self.assertIn("ideal", imaging_summary(c).lower())
        c.optics.pop("immersion_n")
        self.assertIsNone(objective_response(c)["acceptance_half_angle_deg"])
        self.assertIsNotNone(objective_response(c)["airy_radius_um"])

    def test_sensor_dimensions_need_explicit_pixels_and_pitch(self):
        c = Component("c", "ccd_hsc410", 0, 0,
                      optics={"pixels_x": 2048, "pixels_y": 1024, "pixel_size_um": 6.5})
        r = ccd_response(c)
        self.assertAlmostEqual(r["sensor_width_mm"], 13.312)
        self.assertAlmostEqual(r["sensor_height_mm"], 6.656)
        c.optics.pop("pixels_y")
        self.assertIsNone(ccd_response(c)["sensor_height_mm"])
        self.assertNotIn("expected_electrons", r)

    def test_numeric_validation_unknown_keys_and_clearing(self):
        fields = {
            "objective_hp50": ("na", "immersion_n", "magnification", "focal_length_mm", "tube_focal_length_mm",
                                "working_distance_mm", "wavelength_nm", "wavelength_min_nm", "wavelength_max_nm"),
            "ccd_hsc410": ("pixels_x", "pixels_y", "pixel_size_um", "exposure_ms", "full_well_e"),
            "laser_lbl_model": ("wavelength_nm",),
        }
        for typ, keys in fields.items():
            for key in keys:
                for value in (0, -1, math.nan, math.inf, True, "bad"):
                    with self.subTest(typ=typ, key=key, value=value), self.assertRaises(ValueError):
                        normalize_imaging_optics(typ, {key: value})
        for values in ({"na": 1.1, "immersion_n": 1},
                       {"transmission_pct": 101},
                       {"wavelength_min_nm": 600, "wavelength_max_nm": 500}):
            with self.assertRaises(ValueError):
                normalize_imaging_optics("objective_hp50", values)
        for values in ({"pixels_x": 1.5}, {"quantum_efficiency_pct": 101}, {"read_noise_e": -1}):
            with self.assertRaises(ValueError):
                normalize_imaging_optics("ccd_hsc410", values)
        self.assertEqual(normalize_imaging_optics("objective_hp50", {"transmission_pct": 0}),
                         {"transmission_pct": 0})
        self.assertEqual(normalize_imaging_optics("ccd_hsc410", {"read_noise_e": 0}), {"read_noise_e": 0})
        self.assertEqual(normalize_imaging_optics("laser_lbl_model", {"wavelength_nm": ""},
                                                {"vendor": "keep", "wavelength_nm": 532}), {"vendor": "keep"})
        cleared = normalize_imaging_optics("objective_hp50", {"na": ""})
        self.assertEqual(cleared, {"na": None})
        self.assertIsNone(imaging_optics(Component("o", "objective_hp50", 0, 0, optics=cleared))["na"])
        for values in ({"wavelength_min_nm": 400}, {"wavelength_max_nm": 800}):
            with self.assertRaises(ValueError):
                normalize_imaging_optics("objective_hp50", values)

    def test_schematic_is_authoritative_and_save_preserves_unknowns(self):
        lay = Layout()
        el = SchElement("s", "objective", part="objective_hp50", optics={"na": .5, "vendor": "keep"})
        lay.schematic.elements[el.id] = el
        c = Component("o", "objective_hp50", 0, 0, sch_id="s", optics={"na": .1, "wavelength_nm": 500})
        lay.components[c.id] = c
        self.assertIsNone(objective_response(c, lay)["airy_radius_um"])
        loaded = Layout.from_dict(lay.to_dict())
        self.assertEqual(loaded.schematic.elements[el.id].optics, el.optics)

    def test_invalid_saved_values_and_calculation_overflow_are_reported(self):
        for response, typ, optics in (
                (objective_response, "objective_hp50", {"na": "NaN"}),
                (objective_response, "objective_hp50", {"na": 1e-308, "wavelength_nm": 1e308}),
                (ccd_response, "ccd_hsc410", {"pixels_x": 1.5}),
                (ccd_response, "ccd_hsc410", {"pixels_x": 1e308, "pixel_size_um": 1e308})):
            with self.subTest(typ=typ, optics=optics):
                self.assertTrue(response(Component("c", typ, 0, 0, optics=optics))["errors"])


class ImagingDialogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PySide6.QtWidgets import QApplication
        cls.app = QApplication.instance() or QApplication([])

    def test_preview_is_live_and_cancel_preserves_settings(self):
        from PySide6.QtWidgets import QDialogButtonBox
        from optolayout.imaging_ui import ImagingDialog
        c = Component("o", "objective_hp50", 0, 0, optics={"vendor": "keep"})
        dialog = ImagingDialog(c, Layout())
        dialog.fields["na"].setText(".5")
        dialog.fields["immersion_n"].setText("1")
        dialog.fields["wavelength_nm"].setText("500")
        self.assertIn("0.61", dialog.result.text())
        dialog.fields["na"].setText("2")
        self.assertFalse(dialog.buttons.button(QDialogButtonBox.Ok).isEnabled())
        dialog.reject()
        self.assertEqual(c.optics, {"vendor": "keep"})

    def test_ccd_preview_dimensions_and_laser_no_default(self):
        from optolayout.imaging_ui import ImagingDialog
        dialog = ImagingDialog(Component("c", "ccd_hsc410", 0, 0), Layout())
        for key, value in (("pixels_x", "2048"), ("pixels_y", "1024"), ("pixel_size_um", "6.5")):
            dialog.fields[key].setText(value)
        self.assertIn("13.312", dialog.result.text())
        laser = ImagingDialog(Component("l", "laser_lbl_model", 0, 0), Layout())
        self.assertEqual(laser.fields["wavelength_nm"].text(), "")
        self.assertIn("Unspecified", laser.result.text())
        self.assertFalse(laser.apply_wavelength.isChecked())

    def test_apply_is_undoable_preserves_unknowns_and_groups_explicit_propagation(self):
        from PySide6.QtGui import QUndoStack
        from PySide6.QtWidgets import QDialog
        from optolayout.imaging_ui import ImagingDialog, open_imaging_dialog
        from optolayout.schematic import SchSetFieldsCmd
        lay = Layout()
        el = SchElement("s", "variable_laser", part="laser_lbl_model", optics={"vendor": "keep"})
        other = SchElement("other", "variable_laser", part="laser_lbl_model")
        lay.schematic.elements.update(s=el, other=other)
        c = Component("l", "laser_lbl_model", 0, 0, sch_id="s")
        lay.components[c.id] = c

        class FakeScene:
            sch = lay.schematic
            undo = QUndoStack()

            def set_fields(self, eid, values):
                for key, value in values.items():
                    setattr(self.sch.elements[eid], key, value)
                    if eid == "s":
                        setattr(c, key, value.copy() if isinstance(value, dict) else value)

        sch = FakeScene()
        calls = []

        def propagate(cid, wl):
            calls.append((cid, wl))
            sch.undo.push(SchSetFieldsCmd(sch, {"other": ({"optics": other.optics.copy()},
                                                        {"optics": {"wavelength_nm": wl}})}, "Path"))

        scene = SimpleNamespace(layout=lay, sch_scene=sch, apply_source_wavelength=propagate)

        def accept(dialog):
            dialog.fields["wavelength_nm"].setText("532")
            dialog.apply_wavelength.setChecked(True)
            ImagingDialog.accept(dialog)
            return QDialog.Accepted

        with patch.object(ImagingDialog, "exec", accept):
            self.assertTrue(open_imaging_dialog(scene, c.id))
        self.assertEqual(calls, [("l", 532)])
        self.assertEqual(el.optics, {"vendor": "keep", "wavelength_nm": 532})
        self.assertEqual(sch.undo.count(), 1)
        self.assertEqual(Layout.from_dict(lay.to_dict()).schematic.elements["s"].optics, el.optics)
        sch.undo.undo()
        self.assertEqual(el.optics, {"vendor": "keep"})
        self.assertEqual(other.optics, {})
        sch.undo.redo()
        self.assertEqual(c.optics, el.optics)
        sch.layout = lay
        sch.apply_source_wavelength = propagate

        def clear(dialog):
            dialog.fields["wavelength_nm"].setText("")
            dialog.apply_wavelength.setChecked(True)
            ImagingDialog.accept(dialog)
            return QDialog.Accepted

        with patch.object(ImagingDialog, "exec", clear):
            self.assertTrue(open_imaging_dialog(sch, "s"))
        self.assertEqual(calls[-1], ("s", None))
        self.assertEqual(el.optics, {"vendor": "keep"})
        sch.undo.undo()
        self.assertEqual(el.optics["wavelength_nm"], 532)
        self.assertEqual(other.optics["wavelength_nm"], 532)

    def test_editing_source_does_not_propagate_without_opt_in(self):
        from PySide6.QtGui import QUndoStack
        from PySide6.QtWidgets import QDialog
        from optolayout.imaging_ui import ImagingDialog, open_imaging_dialog
        lay = Layout()
        el = SchElement("s", "variable_laser", part="laser_lbl_model")
        lay.schematic.elements[el.id] = el

        class FakeScene:
            layout = lay
            sch = lay.schematic
            undo = QUndoStack()

            def set_fields(self, eid, values):
                for key, value in values.items():
                    setattr(self.sch.elements[eid], key, value)

            def apply_source_wavelength(self, cid, wl):
                raise AssertionError("Propagation requires opt-in")

        def accept(dialog):
            dialog.fields["wavelength_nm"].setText("785")
            ImagingDialog.accept(dialog)
            return QDialog.Accepted

        scene = FakeScene()
        with patch.object(ImagingDialog, "exec", accept):
            self.assertTrue(open_imaging_dialog(scene, "s"))
        self.assertEqual(el.optics["wavelength_nm"], 785)
        self.assertEqual(scene.undo.count(), 1)


if __name__ == "__main__":
    unittest.main()
