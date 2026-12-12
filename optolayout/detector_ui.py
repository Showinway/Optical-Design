"""Default-style device settings dialogs; schematic settings own every edit."""

from __future__ import annotations

from types import SimpleNamespace

from PySide6.QtWidgets import (QComboBox, QDialog, QDialogButtonBox, QFormLayout,
                               QLabel, QLineEdit, QMessageBox)

from .detectors import (CHANNELS, DETECTOR_FIELDS, DEVICE_SPECS, MANUAL_SOURCES,
                        counter_response, detector_response, device_optics,
                        device_summary, device_type, normalize_device_optics,
                        response_summary)


class DeviceDialog(QDialog):
    def __init__(self, component, layout, parent=None):
        super().__init__(parent)
        self.component, self.layout_model = component, layout
        self.typ = device_type(component)
        self.original = dict(device_optics(component, layout))
        self.values = None
        self.fields, self.channels = {}, {}
        self.setWindowTitle(("SPDM25B" if self.typ == "spdm25b" else "LBSPCM-4") + " — settings and estimate")
        self.resize(620, 480)
        form = QFormLayout(self)
        info = QLabel(DEVICE_SPECS[self.typ] + "\nSource: " + MANUAL_SOURCES[self.typ])
        info.setWordWrap(True)
        form.addRow(info)
        note = QLabel("Input-based ideal estimates; this dialog does not communicate with hardware. "
                      "Blank values remain unknown. Power is incident on the active detector area.")
        note.setWordWrap(True)
        form.addRow(note)
        if self.typ == "spdm25b":
            labels = ("Incident power (pW)", "Wavelength (nm)", "Efficiency (%)",
                      "Measured dark rate (cps)", "Acquisition time (s)")
            for key, label in zip(DETECTOR_FIELDS, labels):
                self._field(form, key, label)
            self.fields["efficiency_pct"].setPlaceholderText("Blank: manual nominal at exactly 850 or 1064 nm only")
            self.fields["dark_cps"].setPlaceholderText("Unknown; manual <25 cps is an upper bound")
        else:
            self._field(form, "gate_s", "Counting window (s)")
            links = self.original.get("channels", {})
            links = links if isinstance(links, dict) else {}
            for channel in CHANNELS:
                combo = QComboBox()
                combo.setObjectName(channel)
                combo.addItem("Unlinked", "")
                for el in layout.schematic.elements.values():
                    if device_type(el) == "spdm25b":
                        combo.addItem(f"{el.label or 'SPDM25B'} · {el.id}", el.id)
                eid = links.get(channel, "")
                index = combo.findData(eid)
                if eid and index < 0:
                    combo.addItem(f"Missing / invalid detector · {eid}", eid)
                    index = combo.count() - 1
                combo.setCurrentIndex(max(index, 0))
                self.channels[channel] = combo
                form.addRow(channel + " detector", combo)
                combo.currentIndexChanged.connect(self._preview)
        self.result = QLabel()
        self.result.setObjectName("device_estimate")
        self.result.setWordWrap(True)
        form.addRow("Estimate", self.result)
        self.buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)
        form.addRow(self.buttons)
        for field in self.fields.values():
            field.textChanged.connect(self._preview)
        self._preview()

    def _field(self, form, key, label):
        edit = QLineEdit()
        edit.setObjectName(key)
        value = self.original.get(key)
        edit.setText("" if value is None else str(value))
        edit.setPlaceholderText("Not supplied")
        self.fields[key] = edit
        form.addRow(label, edit)

    def _settings(self):
        values = {key: edit.text().strip() for key, edit in self.fields.items()}
        if self.channels:
            values["channels"] = {ch: combo.currentData() for ch, combo in self.channels.items()}
        return normalize_device_optics(self.typ, values, self.original)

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
        if self.typ == "spdm25b":
            response = detector_response(candidate, self.layout_model)
            text = response_summary(response)
            if response["wavelength_source"]:
                text += f"\nWavelength: {response['wavelength_nm']:g} nm — {response['wavelength_source']}"
            if response["efficiency_source"]:
                text += "\nEfficiency: " + response["efficiency_source"]
            text += "\n" + "\n".join(response["warnings"])
        else:
            response = counter_response(candidate, self.layout_model)
            lines = list(response["errors"])
            for ch, row in response["channels"].items():
                text = f"{ch}: {row['status']}"
                if row["signal_cps"] is not None:
                    text += f"; signal {row['signal_cps']:.6g} cps"
                if row["expected_cps"] is not None:
                    text += f"; total {row['expected_cps']:.6g} cps"
                if row["expected_counts"] is not None:
                    text += f"; {row['expected_counts']:.6g} expected counts"
                elif row["signal_counts"] is not None:
                    text += f"; {row['signal_counts']:.6g} signal counts"
                lines.append(text)
            warnings = dict.fromkeys(w for row in response["channels"].values() for w in row["warnings"])
            text = "\n".join(lines + list(warnings))
        self.result.setText(text.strip())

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
    widget = parent
    while widget is not None:
        found = getattr(widget, "sch_scene", None)
        if found is not None:
            return found
        widget = widget.parentWidget()
    return None


def open_device_dialog(layout_scene, component_id, parent=None) -> bool:
    """Edit a placed component or a schematic element (by its stable ID).

    layout_scene can also be SchematicScene. A LayoutScene needs its sch_scene
    reference or a parent widget with sch_scene, as in the main window.
    Returns True only when an undoable schematic edit was applied.
    """
    lay = layout_scene.layout
    component = lay.components.get(component_id) or lay.schematic.elements.get(component_id)
    if component is None or device_type(component) not in DEVICE_SPECS:
        return False
    sch = _schematic_scene(layout_scene, parent)
    eid = getattr(component, "sch_id", "") or (component.id if component.id in lay.schematic.elements else "")
    if sch is None or eid not in sch.sch.elements:
        QMessageBox.information(parent, "Device settings", "Link this device to a schematic element before editing its functional settings.")
        return False
    dialog = DeviceDialog(component, lay, parent)
    if dialog.exec() != QDialog.Accepted:
        return False
    previous = dict(sch.sch.elements[eid].optics)
    if dialog.values == previous:
        return False
    from .schematic import SchSetFieldsCmd
    sch.undo.push(SchSetFieldsCmd(sch, {eid: ({"optics": previous}, {"optics": dialog.values})}, "Device settings"))
    return True
