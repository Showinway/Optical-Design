"""Default Qt settings dialogs; all accepted edits belong to the schematic."""

from __future__ import annotations

from types import SimpleNamespace

from PySide6.QtWidgets import (QCheckBox, QDialog, QDialogButtonBox, QFormLayout,
                               QLabel, QLineEdit, QMessageBox)

from .imaging import (IMAGING_FIELDS, IMAGING_SPECS, imaging_optics, imaging_summary,
                      imaging_type, normalize_imaging_optics)


FIELD_LABELS = {
    "na": "Numerical aperture (NA)", "immersion_n": "Immersion refractive index n",
    "magnification": "Magnification", "focal_length_mm": "Nominal focal length (mm)",
    "tube_focal_length_mm": "Design tube lens focal length (mm)",
    "working_distance_mm": "Working distance (mm)", "transmission_pct": "Transmission (%)",
    "wavelength_nm": "Wavelength (nm)", "wavelength_min_nm": "Rated band minimum (nm)",
    "wavelength_max_nm": "Rated band maximum (nm)", "pixels_x": "Horizontal pixels",
    "pixels_y": "Vertical pixels", "pixel_size_um": "Pixel pitch (um)",
    "exposure_ms": "Exposure time (ms)", "quantum_efficiency_pct": "Quantum efficiency (%)",
    "full_well_e": "Full well (electrons)", "read_noise_e": "Read noise (electrons)",
    "sensor_depth_mm": "Sensor depth (mm; metadata only)",
}


class ImagingDialog(QDialog):
    def __init__(self, component, layout, parent=None, *, can_apply_wavelength=False):
        super().__init__(parent)
        self.component, self.layout_model = component, layout
        self.typ = imaging_type(component)
        self.original = imaging_optics(component, layout)
        self.values = None
        self.fields = {}
        names = {"objective_hp50": "Objective HP-PLNAPO50XNIR-HR", "ccd_hsc410": "CCD HSC-410",
                 "laser_lbl_model": "Variable-wavelength laser"}
        self.setWindowTitle(names[self.typ] + " — settings")
        self.resize(660, 500)
        form = QFormLayout(self)
        info = QLabel(IMAGING_SPECS[self.typ])
        info.setWordWrap(True)
        form.addRow(info)
        note = QLabel("Blank values remain unspecified. These settings do not communicate with hardware; "
                      "derived values are ideal calculations, not measurements.")
        note.setWordWrap(True)
        form.addRow(note)
        for key in IMAGING_FIELDS[self.typ]:
            edit = QLineEdit()
            edit.setObjectName(key)
            value = self.original.get(key)
            edit.setText("" if value is None else str(value))
            edit.setPlaceholderText("Unspecified")
            self.fields[key] = edit
            label = "Calculation wavelength (nm)" if self.typ == "objective_hp50" and key == "wavelength_nm" else FIELD_LABELS[key]
            form.addRow(label, edit)
        self.apply_wavelength = QCheckBox("Apply wavelength to connected optical path")
        self.apply_wavelength.setObjectName("apply_source_wavelength")
        if self.typ == "laser_lbl_model":
            self.apply_wavelength.setEnabled(can_apply_wavelength)
            self.apply_wavelength.setToolTip("Explicitly updates connected path wavelengths in this undoable edit; "
                                            "a blank wavelength clears their specification.")
            form.addRow(self.apply_wavelength)
        self.result = QLabel()
        self.result.setObjectName("imaging_estimate")
        self.result.setWordWrap(True)
        form.addRow("Summary", self.result)
        self.buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)
        form.addRow(self.buttons)
        for edit in self.fields.values():
            edit.textChanged.connect(self._preview)
        self._preview()

    def _settings(self):
        return normalize_imaging_optics(self.typ, {key: field.text().strip() for key, field in self.fields.items()},
                                        self.original)

    def _preview(self, *_args):
        try:
            values = self._settings()
        except ValueError as exc:
            self.result.setText(str(exc))
            self.buttons.button(QDialogButtonBox.Ok).setEnabled(False)
            return
        self.buttons.button(QDialogButtonBox.Ok).setEnabled(True)
        candidate = SimpleNamespace(type=self.typ, optics=values, id=self.component.id,
                                    sch_id=getattr(self.component, "sch_id", ""), _optics_override=True)
        self.result.setText(imaging_summary(candidate, self.layout_model))

    def accept(self):
        try:
            self.values = self._settings()
        except ValueError as exc:
            self.result.setText(str(exc))
            return
        super().accept()


def _schematic_scene(scene, parent):
    if hasattr(scene, "sch"):
        return scene
    found = getattr(scene, "sch_scene", None)
    if found is not None:
        return found
    while parent is not None:
        found = getattr(parent, "sch_scene", None)
        if found is not None:
            return found
        parent = parent.parentWidget()
    return None


def open_imaging_dialog(layout_scene, component_id, parent=None) -> bool:
    """Edit a placed component or schematic ID; return whether an edit was applied.

    Optional scene.apply_source_wavelength(cid, wavelength_or_None) must push path
    commands to the same schematic undo stack. It runs only when explicitly checked.
    """
    lay = layout_scene.layout
    component = lay.components.get(component_id) or lay.schematic.elements.get(component_id)
    if component is None or imaging_type(component) not in IMAGING_SPECS:
        return False
    sch = _schematic_scene(layout_scene, parent)
    eid = getattr(component, "sch_id", "") or (component.id if component.id in lay.schematic.elements else "")
    if sch is None or eid not in sch.sch.elements:
        QMessageBox.information(parent, "Optical settings", "Link this device to a schematic element before editing its functional settings.")
        return False
    apply_path = getattr(layout_scene, "apply_source_wavelength", None)
    dialog = ImagingDialog(component, lay, parent, can_apply_wavelength=callable(apply_path))
    if dialog.exec() != QDialog.Accepted or dialog.values is None:
        return False
    previous = dict(sch.sch.elements[eid].optics)
    change = dialog.values != previous
    propagate = imaging_type(component) == "laser_lbl_model" and dialog.apply_wavelength.isChecked() and callable(apply_path)
    if not change and not propagate:
        return False
    from .schematic import SchSetFieldsCmd
    sch.undo.beginMacro("Optical device settings")
    try:
        if change:
            sch.undo.push(SchSetFieldsCmd(sch, {eid: ({"optics": previous}, {"optics": dialog.values})}, "Optical device settings"))
        if propagate:
            apply_path(component_id, dialog.values.get("wavelength_nm"))
    finally:
        sch.undo.endMacro()
    return True
