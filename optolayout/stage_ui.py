"""Stage travel and mounting dialogs, using the editor's shared undo history."""

from copy import deepcopy

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QComboBox, QDialog, QDialogButtonBox, QDoubleSpinBox,
                               QFormLayout, QLabel, QMessageBox, QPushButton, QSlider)

from .assembly import STAGES, local_pose, stage_for, stage_settings, stage_step, stage_summary


def spin(lo, hi, value, suffix=" mm", decimals=4):
    w = QDoubleSpinBox()
    w.setRange(lo, hi)
    w.setDecimals(decimals)
    w.setSuffix(suffix)
    w.setValue(value)
    w.setKeyboardTracking(False)
    return w


class StageDialog(QDialog):
    def __init__(self, scene, c, parent=None):
        super().__init__(parent)
        self.scene, self.comp = scene, c
        self.setWindowTitle(f"Stage settings — {c.label or STAGES[c.type]['name']}")
        form = QFormLayout(self)
        spec = STAGES[c.type]
        pos, ref, deck = stage_settings(c)
        self.position = spin(-spec["travel"] / 2, spec["travel"] / 2, pos)
        self.step = spin(0.0001, 25.4, stage_step(c))
        self.position.setSingleStep(self.step.value())
        self.step.valueChanged.connect(self.position.setSingleStep)
        self.slider = QSlider(Qt.Horizontal)
        self.slider.setRange(round(-spec["travel"] * 500), round(spec["travel"] * 500))
        self.slider.setValue(round(pos * 1000))
        self.slider.valueChanged.connect(lambda value: self.position.setValue(value / 1000))
        self.position.valueChanged.connect(self._slider_position)
        self.reference = spin(-spec["travel"] / 2, spec["travel"] / 2, ref)
        self.deck = spin(0, 500, deck)
        self.deck.setEnabled(False)  # CAD deck plane is fixed; optic height is set when mounting
        label = QLabel(f"{spec['name']} · travel {spec['travel']:g} mm\n"
                       "Coordinates are centred on the CAD carriage reference.\n"
                       "Position changes the slide; Layout X/Y/Angle move the whole base.")
        label.setWordWrap(True)
        form.addRow(label)
        form.addRow("Step size", self.step)
        form.addRow("Position", self.position)
        form.addRow("Move slide", self.slider)
        form.addRow("Reference", self.reference)
        zero = QPushButton("Use current position as reference")
        zero.clicked.connect(lambda: self.reference.setValue(self.position.value()))
        form.addRow(zero)
        form.addRow("Mounting deck height", self.deck)
        self.preview = QLabel()
        self.preview.setWordWrap(True)
        form.addRow(self.preview)
        for w in (self.position, self.reference, self.deck):
            w.valueChanged.connect(self.refresh)
        self.refresh()
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        form.addRow(buttons)

    def _slider_position(self, value):
        self.slider.blockSignals(True)
        self.slider.setValue(round(value * 1000))
        self.slider.blockSignals(False)

    def values(self):
        return {**self.comp.optics, "position_mm": self.position.value(),
                "reference_mm": self.reference.value(), "deck_height_mm": self.deck.value(),
                "step_mm": self.step.value()}

    def refresh(self):
        c = deepcopy(self.comp)
        c.optics = self.values()
        lay = deepcopy(self.scene.layout)
        lay.components[c.id] = c
        from .assembly import update_mounts
        update_mounts(lay)
        self.preview.setText(stage_summary(c, lay))


def open_stage_dialog(scene, cid, parent=None):
    from .scene import SetFieldsCmd
    from .schematic import SchSetFieldsCmd
    c = scene.layout.components[cid]
    dlg = StageDialog(scene, c, parent)
    if dlg.exec() != QDialog.Accepted or dlg.values() == c.optics:
        return False
    el = scene.layout.schematic.elements.get(c.sch_id)
    if el is None:
        scene.undo.push(SetFieldsCmd(scene, {cid: (
            {"optics": deepcopy(c.optics)}, {"optics": dlg.values()})}, "Stage settings"))
        return True
    scene.undo.beginMacro("Set stage position")
    scene.undo.push(SetFieldsCmd(scene, {c.id: ({"pinned": c.pinned}, {"pinned": True})}, "Keep stage placement"))
    scene.undo.push(SchSetFieldsCmd(scene.sch_scene, {el.id: ({"optics": deepcopy(el.optics)},
                                                            {"optics": dlg.values()})}, "Stage settings"))
    scene.undo.endMacro()
    return True


def deck_at_optic(layout, c):
    """Return one unambiguous moving deck under the optic's anchor."""
    matches = []
    for stage in layout.components.values():
        if stage.type not in STAGES or stage.id == c.id:
            continue
        pose = local_pose(stage, c)
        spec = STAGES[stage.type]
        if abs(pose["x_mm"]) <= spec["top"] / 2 and abs(pose["y_mm"]) <= spec["top_width"] / 2:
            matches.append((stage, pose))
    return matches[0] if len(matches) == 1 else (None, None)


def default_mount_height(c):
    from .mounts3d import MODELS
    model = MODELS.get(c.type)
    return model.base_height if model is not None and not model.post else max(50.8, model.base_height if model else 0)


class MountDialog(QDialog):
    def __init__(self, scene, c, parent=None):
        super().__init__(parent)
        self.scene, self.comp = scene, c
        self.setWindowTitle(f"Mount on stage — {c.label or c.type}")
        form = QFormLayout(self)
        self.stage = QComboBox()
        self.stage.addItem("On the optical table (unmounted)", "")
        for s in scene.layout.components.values():
            if s.type in STAGES:
                self.stage.addItem(f"{s.label} · {STAGES[s.type]['name']}", s.id)
        self.x = spin(-1000, 1000, 0)
        self.y = spin(-1000, 1000, 0)
        self.angle = spin(-720, 720, 0, " °")
        self.height = spin(0, 500, c.mount.get("height_mm", default_mount_height(c)))
        form.addRow("Mounting stage", self.stage)
        info = QLabel("Offsets are relative to the moving deck. Choosing a stage first preserves the current XY;\n"
                      "use Centre on deck to put the optic on the slide. Height is optic centre above the deck.")
        info.setWordWrap(True)
        form.addRow(info)
        form.addRow("Local X", self.x)
        form.addRow("Local Y", self.y)
        form.addRow("Local angle", self.angle)
        form.addRow("Optical height", self.height)
        centre = QPushButton("Centre on moving deck")
        centre.clicked.connect(lambda: (self.x.setValue(0), self.y.setValue(0)))
        form.addRow(centre)
        s = stage_for(scene.layout, c) or deck_at_optic(scene.layout, c)[0]
        self.stage.setCurrentIndex(max(0, self.stage.findData(s.id if s else "")))
        self.stage.currentIndexChanged.connect(self.select_stage)
        self.select_stage()
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        form.addRow(buttons)

    def select_stage(self):
        s = self.scene.layout.components.get(self.stage.currentData())
        for w in (self.x, self.y, self.angle, self.height):
            w.setEnabled(s is not None)
        if s is None:
            return
        self.x.setSingleStep(stage_step(s))
        self.y.setSingleStep(stage_step(s))
        pose = self.comp.mount if stage_for(self.scene.layout, self.comp) is s else local_pose(s, self.comp)
        self.x.setValue(pose.get("x_mm", 0))
        self.y.setValue(pose.get("y_mm", 0))
        self.angle.setValue(pose.get("angle_deg", 0))

    def accept(self):
        s = self.scene.layout.components.get(self.stage.currentData())
        if s is not None:
            if abs(self.x.value()) > STAGES[s.type]["top"] / 2 or abs(self.y.value()) > STAGES[s.type]["top_width"] / 2:
                QMessageBox.warning(self, "Outside the slide", "Place the optic centre within the moving deck.")
                return
            from .mounts3d import MODELS
            model = MODELS.get(self.comp.type)
            if model is not None and self.height.value() < model.base_height:
                QMessageBox.warning(self, "Mounting height", f"This part needs at least {model.base_height:g} mm above the deck.")
                return
            if model is not None and not model.post and abs(self.height.value() - model.base_height) > 0.001:
                QMessageBox.warning(self, "Mounting height", f"This table-top case sits directly on the deck: use {model.base_height:g} mm.")
                return
        super().accept()

    def values(self):
        s = self.scene.layout.components.get(self.stage.currentData())
        if s is None:
            return {}
        return dict(stage_id=s.sch_id or s.id, x_mm=self.x.value(), y_mm=self.y.value(),
                    angle_deg=self.angle.value(), height_mm=self.height.value())


def open_mount_dialog(scene, cid, parent=None):
    from .scene import SetFieldsCmd
    c = scene.layout.components[cid]
    dlg = MountDialog(scene, c, parent)
    if dlg.exec() != QDialog.Accepted or dlg.values() == c.mount:
        return False
    old = dict(mount=deepcopy(c.mount), x=c.x, y=c.y, angle=c.angle, pinned=c.pinned, auto_angle=c.auto_angle)
    new = dict(mount=dlg.values(), x=c.x, y=c.y, angle=c.angle, pinned=True, auto_angle=False)
    scene.undo.push(SetFieldsCmd(scene, {cid: (old, new)}, "Mount / unmount optic"))
    return True
