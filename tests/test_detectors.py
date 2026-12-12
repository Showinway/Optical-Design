"""Run directly: python tests/test_detectors.py (Qt checks run offscreen)."""
import math
import os
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from optolayout.detectors import (counter_response, detector_response, device_summary,
                                 normalize_device_optics)
from optolayout.model import Beam, Component, Layout, SchElement, SchLink


class DetectorTests(unittest.TestCase):
    def detector(self, **optics):
        return Component("d", "spdm25b", 0, 0, optics=optics)

    def test_missing_inputs_never_fabricate_readings(self):
        r = detector_response(self.detector())
        self.assertIsNone(r["expected_cps"])
        self.assertIsNone(r["signal_cps"])
        self.assertIsNone(r["expected_counts"])

    def test_calibration_and_explicit_time(self):
        c = self.detector(input_power_pw=1, wavelength_nm=850, dark_cps=4, integration_s=2)
        r = detector_response(c)
        signal = 1e-12 * 850e-9 / (6.62607015e-34 * 299792458) * .5
        self.assertAlmostEqual(r["signal_cps"], signal)
        self.assertAlmostEqual(r["expected_cps"], signal + 4)
        self.assertAlmostEqual(r["expected_counts"], (signal + 4) * 2)
        self.assertIn("850", r["efficiency_source"])
        self.assertEqual(detector_response(self.detector(input_power_pw=1, wavelength_nm=1064))["efficiency_pct"], 2)

    def test_no_efficiency_interpolation_or_dark_bound_as_reading(self):
        c = self.detector(input_power_pw=1, wavelength_nm=780, integration_s=1)
        self.assertIsNone(detector_response(c)["signal_cps"])
        c.optics["efficiency_pct"] = 60
        r = detector_response(c)
        self.assertIsNotNone(r["signal_cps"])
        self.assertIsNone(r["expected_cps"])
        self.assertIsNone(r["expected_counts"])
        self.assertIn("dark", device_summary(c).lower())

    def test_time_is_not_invented_and_high_rate_is_not_clipped(self):
        r = detector_response(self.detector(input_power_pw=100, wavelength_nm=850, dark_cps=0))
        self.assertGreater(r["expected_cps"], 15e6)
        self.assertIsNone(r["expected_counts"])
        self.assertTrue(r["warnings"])

    def test_validation_and_unknown_fields(self):
        for key in ("input_power_pw", "wavelength_nm", "efficiency_pct", "dark_cps", "integration_s"):
            for value in (-1, math.nan, math.inf, "bad", True):
                with self.subTest(key=key, value=value), self.assertRaises(ValueError):
                    normalize_device_optics("spdm25b", {key: value})
        for values in ({"efficiency_pct": 101}, {"wavelength_nm": 0}, {"integration_s": 0}):
            with self.assertRaises(ValueError):
                normalize_device_optics("spdm25b", values)
        result = normalize_device_optics("spdm25b", {"dark_cps": ""}, {"vendor": "keep", "dark_cps": 2})
        self.assertEqual(result, {"vendor": "keep"})
        self.assertTrue(detector_response(self.detector(input_power_pw="bad"))["errors"])
        self.assertIsNone(detector_response(self.detector(input_power_pw=1e308, wavelength_nm=850))["signal_cps"])

    def test_counter_links_schematic_ids_and_gate_overrides_detector_time(self):
        lay = Layout()
        el = SchElement("s_detector", "single_photon", part="spdm25b", label="SPD1",
                        optics={"input_power_pw": 1, "wavelength_nm": 850, "dark_cps": 0, "integration_s": 7})
        lay.schematic.elements[el.id] = el
        counter = Component("counter", "lbspcm4", 0, 0,
                            optics={"gate_s": 2, "channels": {"CH1": el.id, "CH3": "deleted"}})
        r = counter_response(counter, lay)
        self.assertEqual(r["channels"]["CH1"]["expected_counts"], r["channels"]["CH1"]["expected_cps"] * 2)
        self.assertEqual(r["channels"]["CH2"]["status"], "Unlinked")
        self.assertEqual(r["channels"]["CH3"]["status"], "Detector missing")
        loaded = Layout.from_dict(lay.to_dict())
        self.assertEqual(loaded.schematic.elements[el.id].optics, el.optics)
        counter.optics.pop("gate_s")
        self.assertIsNone(counter_response(counter, lay)["channels"]["CH1"]["expected_counts"])

    def test_schematic_settings_own_layout_response(self):
        lay = Layout()
        el = SchElement("s", "single_photon", part="spdm25b", optics={"input_power_pw": 0, "wavelength_nm": 850, "dark_cps": 3})
        lay.schematic.elements["s"] = el
        c = self.detector(input_power_pw=999, wavelength_nm=850, dark_cps=8)
        c.sch_id = "s"
        self.assertEqual(detector_response(c, lay)["expected_cps"], 3)

    def linked_detector(self, wavelength=850):
        lay = Layout()
        detector = SchElement("spd", "single_photon", part="spdm25b", optics={"input_power_pw": 1, "dark_cps": 0})
        lay.schematic.elements.update(spd=detector, source=SchElement("source", "laser"))
        lay.schematic.links["in"] = SchLink("in", "source", "spd", wavelength_nm=wavelength)
        return lay, detector

    def test_single_incoming_wavelength_and_counter_inference(self):
        lay, detector = self.linked_detector()
        r = detector_response(detector, lay)
        self.assertEqual(r["wavelength_nm"], 850)
        self.assertEqual(r["efficiency_pct"], 50)
        self.assertIsNotNone(r["expected_cps"])
        cnt = Component("cnt", "lbspcm4", 0, 0, optics={"gate_s": 1, "channels": {"CH1": "spd"}})
        self.assertEqual(counter_response(cnt, lay)["channels"]["CH1"]["expected_cps"], r["expected_cps"])
        lay.schematic.links["in"].wavelength_nm = 405
        r = detector_response(detector, lay)
        self.assertIsNone(r["signal_cps"])
        self.assertIn("efficiency", r["missing"][0])

    def test_explicit_mismatch_warns_and_layout_only_beam_infers(self):
        lay, detector = self.linked_detector(405)
        detector.optics["wavelength_nm"] = 850
        r = detector_response(detector, lay)
        self.assertTrue(any("Wavelength mismatch" in w for w in r["warnings"]))
        self.assertIn("Wavelength mismatch", device_summary(detector, lay))
        component = self.detector(input_power_pw=1)
        lay.components[component.id] = component
        lay.components["laser"] = Component("laser", "laser", 0, 0)
        lay.beams["layout"] = Beam("layout", "laser", component.id, wavelength_nm=1064)
        self.assertEqual(detector_response(component, lay)["wavelength_nm"], 1064)

    def test_unknown_multiple_and_upstream_broadband_do_not_infer(self):
        lay, detector = self.linked_detector(None)
        self.assertIsNone(detector_response(detector, lay)["wavelength_nm"])
        lay.schematic.links["in"].wavelength_nm = 850
        lay.schematic.links["two"] = SchLink("two", "source", "spd", wavelength_nm=850)
        self.assertIsNone(detector_response(detector, lay)["wavelength_nm"])
        del lay.schematic.links["two"]
        lay.schematic.elements["source"].kind = "white_light"
        self.assertIsNone(detector_response(detector, lay)["wavelength_nm"])
        lay.schematic.elements["source"].kind = "filter"
        lay.schematic.elements["white"] = SchElement("white", "white_light")
        lay.schematic.links["up"] = SchLink("up", "white", "source", wavelength_nm=850)
        lay.schematic.links["cycle"] = SchLink("cycle", "source", "white", wavelength_nm=850)
        r = detector_response(detector, lay)
        self.assertIsNone(r["wavelength_nm"])
        self.assertTrue(any("Broadband" in w for w in r["warnings"]))


class DeviceDialogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PySide6.QtWidgets import QApplication
        cls.app = QApplication.instance() or QApplication([])

    def test_preview_validation_and_cancel_preserve_original(self):
        from PySide6.QtWidgets import QDialogButtonBox
        from optolayout.detector_ui import DeviceDialog
        c = Component("d", "spdm25b", 0, 0, optics={"vendor": "keep"})
        dialog = DeviceDialog(c, Layout())
        self.assertIn("Unavailable", dialog.result.text())
        dialog.fields["input_power_pw"].setText("NaN")
        self.assertFalse(dialog.buttons.button(QDialogButtonBox.Ok).isEnabled())
        dialog.fields["input_power_pw"].setText("1")
        dialog.fields["wavelength_nm"].setText("850")
        dialog.fields["dark_cps"].setText("0")
        self.assertIn("Ideal signal", dialog.result.text())
        dialog.reject()
        self.assertEqual(c.optics, {"vendor": "keep"})

    def test_counter_missing_link_remains_visible(self):
        from optolayout.detector_ui import DeviceDialog
        c = Component("c", "lbspcm4", 0, 0, optics={"channels": {"CH1": "gone"}})
        dialog = DeviceDialog(c, Layout())
        self.assertEqual(dialog.channels["CH1"].currentData(), "gone")
        self.assertIn("Detector missing", dialog.result.text())
        dialog.reject()

    def test_unsaved_preview_keeps_values_and_infers_connection(self):
        from optolayout.detector_ui import DeviceDialog
        lay, detector = DetectorTests().linked_detector()
        c = Component("d", "spdm25b", 0, 0, sch_id=detector.id)
        dialog = DeviceDialog(c, lay)
        self.assertIn("Single incoming", dialog.result.text())
        before = dialog.result.text()
        dialog.fields["input_power_pw"].setText("2")
        self.assertNotEqual(dialog.result.text(), before)
        self.assertEqual(detector.optics["input_power_pw"], 1)
        dialog.fields["wavelength_nm"].setText("1064")
        self.assertIn("Wavelength mismatch", dialog.result.text())
        dialog.reject()

    def test_apply_uses_schematic_undo_command_and_preserves_unknown_keys(self):
        from types import SimpleNamespace
        from PySide6.QtGui import QUndoStack
        from PySide6.QtWidgets import QDialog
        from optolayout.detector_ui import DeviceDialog, open_device_dialog
        lay = Layout()
        el = SchElement("s", "single_photon", part="spdm25b", optics={"vendor": "keep"})
        lay.schematic.elements[el.id] = el
        c = Component("d", "spdm25b", 0, 0, sch_id=el.id, optics=el.optics.copy())
        lay.components[c.id] = c

        class FakeSchematicScene:
            sch = lay.schematic
            undo = QUndoStack()

            def set_fields(self, eid, fields):
                for key, value in fields.items():
                    setattr(self.sch.elements[eid], key, value)
                    setattr(c, key, value.copy() if isinstance(value, dict) else value)

        sch = FakeSchematicScene()
        scene = SimpleNamespace(layout=lay, sch_scene=sch)

        def accept(dialog):
            dialog.fields["input_power_pw"].setText("1")
            dialog.fields["wavelength_nm"].setText("850")
            dialog.fields["dark_cps"].setText("0")
            DeviceDialog.accept(dialog)
            return QDialog.Accepted

        with patch.object(DeviceDialog, "exec", accept):
            self.assertTrue(open_device_dialog(scene, c.id))
        self.assertEqual(el.optics["vendor"], "keep")
        self.assertEqual(c.optics, el.optics)
        self.assertEqual(sch.undo.count(), 1)
        sch.undo.undo()
        self.assertEqual(el.optics, {"vendor": "keep"})
        self.assertEqual(c.optics, el.optics)
        sch.undo.redo()
        self.assertEqual(el.optics["input_power_pw"], 1)


if __name__ == "__main__":
    unittest.main()
