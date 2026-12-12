"""Editable optical specifications, independent of the placed model."""

import json
import math

from PySide6.QtCore import QSettings
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QDialogButtonBox,
                              QFormLayout, QLineEdit, QMessageBox, QPushButton, QWidget)

from .model import WAVELENGTH_COLORS


# Field tuple: key, label, optional choices. A blank value clears an optional specification.
def field(key, label, *choices):
    return key, label, choices


WAVE = field("wavelength_nm", "Wavelength (nm)")
LOW = field("low_nm", "Lower wavelength (nm)")
HIGH = field("high_nm", "Upper wavelength (nm)")
BAND = (field("wavelength_min_nm", "Band minimum (nm)"), field("wavelength_max_nm", "Band maximum (nm)"))
TRANSMISSION = field("transmission_pct", "Transmission (%)")
LASER = ((WAVE, field("power_mw", "Average power (mW)")),
         (field("operation", "Operation", "CW", "Pulsed"), *BAND, field("pulse_width_fs", "Pulse width (fs)"),
          field("repetition_mhz", "Repetition rate (MHz)"), field("linewidth_mhz", "Linewidth (MHz)")))
WAVEPLATE = ((WAVE, field("fast_axis_deg", "Fast-axis angle (°)")), BAND)
STAGE = ((field("position_mm", "Position (mm)"), field("step_mm", "Step size (mm)")),
         (field("reference_mm", "Reference position (mm)"),))

SPECS = {
    "laser": LASER,
    "variable_laser": LASER,
    "white_light": (BAND, (field("color_temperature_k", "Color temperature (K)"), field("power_mw", "Power (mW)"))),
    "filter": ((field("mode", "Filter type", "longpass", "shortpass", "bandpass", "notch"), LOW, HIGH),
               (TRANSMISSION, field("blocking_od", "Blocking OD"))),
    "attenuator": ((TRANSMISSION,), BAND),
    "mirror": ((field("reflectance_pct", "Reflectance (%)"), *BAND),
               (field("gdd_fs2", "Group-delay dispersion (fs²)"),)),
    "lens": ((field("focal_length_mm", "Focal length (mm)"),), BAND),
    "objective": ((field("magnification", "Magnification (×)"), field("na", "Numerical aperture"),
                   field("working_distance_mm", "Working distance (mm)")),
                  (*BAND, field("immersion_n", "Immersion index"), field("tube_focal_length_mm", "Tube lens (mm)"),
                   field("focal_length_mm", "Focal length (mm)"), WAVE, TRANSMISSION)),
    "hwp": WAVEPLATE,
    "qwp": WAVEPLATE,
    "pbs": (BAND, tuple(field(k, label) for k, label in (("tp_pct", "p transmission (%)"),
             ("ts_pct", "s transmission (%)"), ("rp_pct", "p reflection (%)"),
             ("rs_pct", "s reflection (%)"), ("extinction_ratio", "Extinction ratio")))),
    "bs": ((field("reflection_pct", "Reflection (%)"), TRANSMISSION), BAND),
    "aom": ((WAVE, field("rf_mhz", "Drive frequency (MHz)"), field("order", "Diffraction order")),
            (field("efficiency_pct", "Diffraction efficiency (%)"), field("rise_ns", "Rise time (ns)"), *BAND)),
    "shutter": ((field("state", "State", "Open", "Closed", "Triggered"),),
                (field("opening_ms", "Opening time (ms)"), field("closing_ms", "Closing time (ms)"))),
    "fiber": ((WAVE, field("fiber_type", "Fibre type", "Single-mode", "Multimode", "PM")),
              (field("na", "Numerical aperture"), field("core_um", "Core diameter (µm)"),
               field("mfd_um", "Mode-field diameter (µm)"), field("efficiency_pct", "Coupling efficiency (%)"))),
    "iris": ((field("aperture_mm", "Clear aperture (mm)"),), ()),
    "photodiode": ((WAVE, field("responsivity_a_w", "Responsivity (A/W)"), field("gain_v_a", "Gain (V/A)")),
                  (*BAND, field("bandwidth_mhz", "Bandwidth (MHz)"))),
    "translation_stage": STAGE,
    "delay_line": STAGE,
    "single_photon": ((WAVE, field("efficiency_pct", "Detection efficiency (%)"), field("integration_s", "Integration (s)")),
                      (field("dark_cps", "Dark counts (cps)"), field("input_power_pw", "Input power (pW)"))),
    "photon_counter": ((field("gate_s", "Counting window (s)"),), ()),
    "ccd": ((field("exposure_ms", "Exposure (ms)"), field("pixels_x", "Pixels X"),
             field("pixels_y", "Pixels Y"), field("pixel_size_um", "Pixel size (µm)")),
            (field("quantum_efficiency_pct", "Quantum efficiency (%)"), field("full_well_e", "Full well (e⁻)"),
             field("read_noise_e", "Read noise (e⁻)"), field("sensor_depth_mm", "Sensor depth (mm)"))),
    "sample_holder": ((field("excitation_nm", "Excitation (nm)"), field("emission_nm", "Emission peak (nm)")),
                      (field("emission_width_nm", "Emission bandwidth (nm)"), field("efficiency_pct", "Collection efficiency (%)"))),
    "dump": (BAND, (field("max_power_mw", "Rated power (mW)"),)),
    "grating": ((field("lines_per_mm", "Groove density (lines/mm)"), field("order", "Diffraction order")),
                (field("blaze_nm", "Blaze wavelength (nm)"), field("incidence_deg", "Reference incidence (°)"))),
    "spectrometer": ((LOW, HIGH, field("resolution_nm", "Optical resolution (nm)")),
                     (field("integration_ms", "Integration (ms)"), field("slit_um", "Entrance slit (µm)"))),
}

BUILTINS = {
    "filter": {"450 nm longpass": {"mode": "longpass", "low_nm": 450},
               "532 nm / 10 nm bandpass": {"mode": "bandpass", "low_nm": 527, "high_nm": 537}},
    "attenuator": {f"{percent}% transmission": {"transmission_pct": percent} for percent in (10, 30, 50, 100)},
    "bs": {f"{r}:{100-r} (R:T)": {"reflection_pct": r, "transmission_pct": 100-r} for r in (50, 70)},
    "spectrometer": {"CCT10 · 200–1000 nm": {"low_nm": 200, "high_nm": 1000}},
    "lens": {"100 mm converging": {"focal_length_mm": 100},
             "50 mm converging": {"focal_length_mm": 50},
             "−50 mm diverging": {"focal_length_mm": -50}},
    "pbs": {"PBS251 · visible": {"wavelength_min_nm": 420, "wavelength_max_nm": 680}},
    "iris": {f"{diameter} mm aperture": {"aperture_mm": diameter} for diameter in (1, 3, 5)},
    "shutter": {"Open": {"state": "Open"}, "Closed": {"state": "Closed"}},
    "objective": {"50× / NA 0.75": {"magnification": 50, "na": 0.75, "working_distance_mm": 4,
                                   "tube_focal_length_mm": 200, "focal_length_mm": 4}},
    "white_light": {"SLS401 xenon": {"wavelength_min_nm": 240, "wavelength_max_nm": 2400,
                                    "color_temperature_k": 5800}},
    "grating": {"1200 lines/mm · 400 nm blaze": {"lines_per_mm": 1200, "blaze_nm": 400, "order": 1},
                "830 lines/mm": {"lines_per_mm": 830, "order": 1}},
}
for kind in ("laser", "variable_laser", "hwp", "qwp"):
    BUILTINS[kind] = {label: {"wavelength_nm": nm} for label, (nm, _) in WAVELENGTH_COLORS.items() if nm}

FILTER_LABELS = {"longpass": "Longpass", "shortpass": "Shortpass", "bandpass": "Bandpass", "notch": "Notch / band-stop"}
SIGNED = {"position_mm", "reference_mm", "fast_axis_deg", "gdd_fs2", "order", "incidence_deg"}
INTEGERS = {"pixels_x", "pixels_y", "order"}


class SpecEditor(QWidget):
    def __init__(self, element, part, part_number, parent=None, settings=None):
        super().__init__(parent)
        self.kind = element.kind
        self.original = element.optics.copy()
        self.part, self.part_number = part, part_number
        self.settings = settings or QSettings("optolayout", "Optical Layout Designer")
        self.key = "optical_presets/" + self.kind
        try:
            self.user = json.loads(self.settings.value(self.key, "{}", type=str))
            if not isinstance(self.user, dict):
                self.user = {}
        except (TypeError, ValueError):
            self.user = {}
        self.form = QFormLayout(self)
        self.form.setContentsMargins(0, 0, 0, 0)
        self.preset = QComboBox()
        self.preset.addItem("Custom / current values", None)
        self._add_presets()
        self.form.addRow("Specification", self.preset)
        primary, advanced = SPECS[self.kind]
        self.fields = {}
        self.advanced = {key for key, _, _ in advanced}
        for key, label, choices in primary + advanced:
            if choices:
                widget = QComboBox()
                widget.addItem("Unspecified", "")
                for choice in choices:
                    widget.addItem(FILTER_LABELS.get(choice, choice), choice)
                widget.activated.connect(lambda _i: self._edited())
            else:
                widget = QLineEdit()
                widget.setPlaceholderText("Optional")
                widget.textEdited.connect(self._edited)
            self.fields[key] = widget
            self.form.addRow(label, widget)
        self.more = QPushButton("Advanced parameters")
        self.more.setCheckable(True)
        self.more.setVisible(bool(advanced))
        self.more.toggled.connect(self._show_fields)
        self.form.addRow(self.more)
        self._load(self.original)
        self.preset.activated.connect(self._choose)

    def _add_presets(self):
        for name, data in BUILTINS.get(self.kind, {}).items():
            self.preset.addItem(name, {"optics": data})
        for name, data in sorted(self.user.items()):
            if isinstance(data, dict) and isinstance(data.get("optics"), dict):
                self.preset.addItem(f"My presets · {name}", data)

    def _show_fields(self):
        mode = self.fields["mode"].currentData() if self.kind == "filter" else ""
        for key, w in self.fields.items():
            visible = key not in self.advanced or self.more.isChecked()
            if self.kind == "filter":
                visible &= not (key == "low_nm" and mode == "shortpass" or key == "high_nm" and mode == "longpass")
            w.setVisible(visible)
            self.form.labelForField(w).setVisible(visible)

    def _load(self, values):
        for key, widget in self.fields.items():
            value = values.get(key)
            if isinstance(widget, QComboBox):
                widget.setCurrentIndex(max(0, widget.findData(value)))
            else:
                widget.setText("" if value is None else str(value))
        self.more.setChecked(any(k in values for k in self.advanced))
        self._show_fields()

    def _edited(self):
        self.preset.setCurrentIndex(0)
        self._show_fields()

    def _choose(self):
        data = self.preset.currentData()
        if data is None:
            self._load(self.original)
            return
        self._load(data["optics"])
        index = self.part.findData(data.get("part"))
        if index >= 0:
            self.part.setCurrentIndex(index)
            if "part_number" in data:
                self.part_number.setText(data["part_number"])

    def values(self):
        values = {k: v for k, v in self.original.items() if k not in self.fields}
        for key, widget in self.fields.items():
            if widget.isHidden() and key not in self.advanced:
                continue
            if isinstance(widget, QComboBox):
                if widget.currentData():
                    values[key] = widget.currentData()
                continue
            raw = widget.text().strip()
            if not raw:
                continue
            try:
                n = float(raw)
            except ValueError:
                n = math.nan
            signed = key in SIGNED or (key == "focal_length_mm" and self.kind == "lens")
            if (not math.isfinite(n) or (not signed and n < 0) or (key.endswith("_nm") and n == 0)
                    or (key == "focal_length_mm" and n == 0)
                    or (key.endswith("_pct") and n > 100) or (key in INTEGERS and not n.is_integer())
                    or (key in {"pixels_x", "pixels_y", "lines_per_mm", "step_mm", "na", "immersion_n"} and n <= 0)):
                raise ValueError(f"Invalid value for {self.form.labelForField(widget).text()}.")
            values[key] = int(n) if key in INTEGERS else n
        for low, high in (("low_nm", "high_nm"), ("wavelength_min_nm", "wavelength_max_nm")):
            if low in values and high in values and values[low] >= values[high]:
                raise ValueError("The upper wavelength must exceed the lower wavelength.")
        mode = values.get("mode")
        required = {"longpass": ("low_nm",), "shortpass": ("high_nm",),
                    "bandpass": ("low_nm", "high_nm"), "notch": ("low_nm", "high_nm")}.get(mode, ())
        if any(key not in values for key in required):
            raise ValueError("Enter the wavelength limits for this filter type.")
        if self.kind in ("translation_stage", "delay_line"):
            from .assembly import STAGES
            travel = STAGES[self.part.currentData()]["travel"]
            if any(abs(values.get(key, 0)) > travel / 2 for key in ("position_mm", "reference_mm")):
                raise ValueError(f"Stage position and reference must be within ±{travel / 2:g} mm.")
            if "step_mm" in values and not 0.0001 <= values["step_mm"] <= 25.4:
                raise ValueError("Step size must be between 0.0001 and 25.4 mm.")
        return values

    def offer_save(self, values):
        specs = {key: values[key] for key in self.fields if key in values}
        original = {key: self.original[key] for key in self.fields if key in self.original}
        if not specs or specs == original or self.preset.currentData() is not None:
            return
        dlg = QDialog(self)
        dlg.setWindowTitle("Save custom specification?")
        form = QFormLayout(dlg)
        name = QLineEdit()
        form.addRow("Preset name", name)
        include = QCheckBox("Include selected size / mount and part number")
        form.addRow(include)
        buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        buttons.button(QDialogButtonBox.Cancel).setText("Use once")
        buttons.button(QDialogButtonBox.Save).setEnabled(False)
        name.textChanged.connect(lambda value: buttons.button(QDialogButtonBox.Save).setEnabled(bool(value.strip())))
        buttons.accepted.connect(dlg.accept)
        buttons.rejected.connect(dlg.reject)
        form.addRow(buttons)
        if dlg.exec() != QDialog.Accepted:
            return
        label = name.text().strip()
        existing = next((key for key in self.user if key.casefold() == label.casefold()), None)
        if existing is not None:
            if QMessageBox.question(self, "Replace preset?", f"Replace your preset ‘{existing}’?") != QMessageBox.Yes:
                return
            del self.user[existing]
        data = {"optics": specs}
        if include.isChecked():
            data.update(part=self.part.currentData(), part_number=self.part_number.text().strip())
        self.user[label] = data
        self.settings.setValue(self.key, json.dumps(self.user, ensure_ascii=False))
        self.settings.sync()
        if self.settings.status() != QSettings.NoError:
            QMessageBox.warning(self, "Preset", "The personal preset could not be saved.")
