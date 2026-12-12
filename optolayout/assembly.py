"""Stage-mounted optics: local poses, travel and relative delay (millimetres)."""

from __future__ import annotations

import math

STAGES = {
    "stage_em_lss90": dict(name="EM-LSS90-300C1", travel=300.0, deck=45.0, width=90.0, length=524.0,
                           xmin=-210.0, xmax=314.0, top=90.0, top_width=90.0),
    "delay_odl600": dict(name="ODL600/M", travel=600.0, deck=50.0, width=130.0, length=806.4,
                         xmin=-406.4, xmax=439.112, top=120.0, top_width=120.0),
}
DEVICES = {"spdm25b", "lbspcm4"}
NON_OPTICAL = {"stage_em_lss90", "lbspcm4"}
TERMINALS = {"spdm25b", "ccd_hsc410"}
C_MM_PER_PS = 0.299792458


ODL_SCALE = 0.25
ODL_LANE = 24.0  # illustrative half separation in the unscaled body frame


def odl_mirror_faces(position):
    """Two perpendicular face segments through the ray hits."""
    half = 14
    return [((position - half, y - slope * half), (position + half, y + slope * half))
            for y, slope in ((-ODL_LANE, 1), (ODL_LANE, -1))]


def odl_path(c):
    """Illustrative folded path, in layout coordinates, from input to return."""
    tip = STAGES[c.type]["xmin"]
    mirror = float(c.optics.get("position_mm", 0))
    scale = ODL_SCALE * c.display_scale
    return [stage_xy(c, x * scale, y * scale)
            for x, y in ((tip, -ODL_LANE), (mirror, -ODL_LANE),
                         (mirror, ODL_LANE), (tip, ODL_LANE))]


def _cube_face(c):
    from .orient import BACKSLASH_CUBES
    x, y = stage_xy(c, 1, 1 if c.type in BACKSLASH_CUBES else -1)
    return (x - c.x) / math.sqrt(2), (y - c.y) / math.sqrt(2)


def _cube_hit(c, x, y, dx, dy):
    fx, fy = _cube_face(c)
    cross = dx * fy - dy * fx
    if abs(cross) > 1e-9:
        t = ((c.x - x) * fy - (c.y - y) * fx) / cross
        return x + t * dx, y + t * dy
    return x, y


def odl_link_aligned(layout, beam, beam_height=50.8):
    """Check each ODL link against the guide axis and optical height."""
    a, b = layout.components.get(beam.source), layout.components.get(beam.target)
    if a is None or b is None or (a.type != "delay_odl600" and b.type != "delay_odl600"):
        return None
    from .raytrace import trace

    result = trace(layout, beam, beam_height)
    return result is not None and result[2]


def odl_entry_error(layout, beam, beam_height=50.8):
    """World XY and height errors at the ODL entrance plane."""
    a, b = layout.components.get(beam.source), layout.components.get(beam.target)
    if a is None or b is None or b.type != "delay_odl600":
        return None
    start, end = beam_spots(layout, beam, beam_height)
    _, port = _layout_spots(layout, beam)
    angle = math.radians(b.angle)
    ux, uy = math.cos(angle), -math.sin(angle)
    dx, dy = end[0] - start[0], end[1] - start[1]
    along = dx * ux + dy * uy
    if along <= 1e-9:
        return None
    t = ((port[0] - start[0]) * ux + (port[1] - start[1]) * uy) / along
    if t < 0:
        return None
    za = mounting_height(layout, a, layout.table.style, beam_height) + start[2]
    zb = mounting_height(layout, b, layout.table.style, beam_height)
    return (start[0] + t * dx - port[0], start[1] + t * dy - port[1],
            za + t * (zb + end[2] - za) - (zb + port[2]))


def odl_input_placement(layout, beam, beam_height=50.8):
    """Translate an ODL inlet onto an existing parallel ray without steering it."""
    c = layout.components.get(beam.target)
    if c is None or c.type != "delay_odl600" or stage_for(layout, c) is not None:
        return None
    if odl_link_aligned(layout, beam, beam_height):
        return dict(x=c.x, y=c.y, riser_mm=c.riser_mm, pinned=c.pinned, auto_angle=c.auto_angle)
    error = odl_entry_error(layout, beam, beam_height)
    if error is None:
        return None
    start, end = beam_spots(layout, beam, beam_height)
    angle = math.radians(c.angle)
    dx, dy = end[0] - start[0], end[1] - start[1]
    along = dx * math.cos(angle) - dy * math.sin(angle)
    across = dx * math.sin(angle) + dy * math.cos(angle)
    if along <= 0 or abs(across) > max(1e-7, along * 1e-5):
        return None
    x, y, lift = c.x + error[0], c.y + error[1], c.riser_mm + error[2]
    if not layout.table.on_board(x, y) or not -1e-7 <= lift <= 1000:
        return None
    return dict(x=x, y=y, riser_mm=max(0, lift), pinned=True, auto_angle=False)


def beam_spots(layout, beam, beam_height=50.8):
    from .raytrace import trace

    result = trace(layout, beam, beam_height)
    return result[:2] if result is not None else _layout_spots(layout, beam)


def ray_missed(layout, beam, beam_height=50.8):
    from .raytrace import trace

    result = trace(layout, beam, beam_height)
    return result is not None and not result[2]


def _layout_spots(layout, beam):
    """World XY and local height offset for both ends of a directed beam."""
    from .model import kind_of_type
    from .orient import CUBES

    def spot(segment, source, seen):
        c = layout.components[segment.source if source else segment.target]
        other = layout.components[segment.target if source else segment.source]
        manual = segment.source_spot if source else segment.target_spot
        if manual is not None:
            x, y = stage_xy(c, manual[0] * c.display_scale, manual[1] * c.display_scale)
            return x, y, manual[2] * c.display_scale
        if not source and other.type == "sample_cmh1_fiber":
            return c.x, c.y, 0.0
        if source and c.type == "sample_cmh1_fiber":
            return (*stage_xy(c, 0.0, 39.0 * c.display_scale), 0.0)  # distal end of SMA port
        if source and c.type == "sample_cmh1":
            incident = _incident_beam(layout, segment)
            if incident is not None and incident.id not in seen:
                return spot(incident, False, seen | {segment.id})
            return c.x, c.y, 0.0
        if c.type == "delay_odl600":
            return (*odl_path(c)[-1 if source else 0], 0.0)
        if other.type == "delay_odl600":
            # The two parallel lanes carry the same transverse displacement to the neighbour.
            lane = ODL_LANE * ODL_SCALE * other.display_scale * (-1 if source else 1)
            x, y = stage_xy(other, 0, lane)
            x, y = c.x + x - other.x, c.y + y - other.y
            if kind_of_type(c.type) in CUBES:
                dx, dy = stage_xy(other, 1, 0)
                x, y = _cube_hit(c, x, y, dx - other.x, dy - other.y)
            return x, y, 0.0
        if source:
            incoming = [b for b in layout.beams.values()
                        if b.target == c.id and b.id not in seen and b.source in layout.components]
            selected = next((b for b in incoming if b.id == segment.incident_beam_id), None)
            if selected is None and len(incoming) == 1:
                selected = incoming[0]
            if selected is None and incoming and kind_of_type(c.type) in CUBES:
                fx, fy = _cube_face(c)
                out_x, out_y = other.x - c.x, other.y - c.y
                out_len = math.hypot(out_x, out_y)
                scores = []
                for candidate in incoming:
                    if (segment.wavelength_nm is not None and candidate.wavelength_nm is not None
                            and segment.wavelength_nm != candidate.wavelength_nm):
                        continue
                    origin = layout.components[candidate.source]
                    dx, dy = c.x - origin.x, c.y - origin.y
                    length = math.hypot(dx, dy)
                    if not length or not out_len:
                        continue
                    dot = dx * fx + dy * fy
                    rx, ry = 2 * dot * fx - dx, 2 * dot * fy - dy
                    score = max(dx * out_x + dy * out_y, rx * out_x + ry * out_y) / (length * out_len)
                    scores.append((score, candidate))
                scores.sort(key=lambda pair: pair[0], reverse=True)
                if scores and scores[0][0] > 0.7 and (len(scores) == 1 or scores[0][0] - scores[1][0] > 0.05):
                    selected = scores[0][1]
            if selected is not None:
                return spot(selected, False, seen | {segment.id})
        if not source and segment.id not in seen:
            x, y, z = spot(segment, True, seen | {segment.id})
            dx, dy = c.x - other.x, c.y - other.y
            length = math.hypot(dx, dy)
            if length:
                nx, ny = -dy / length, dx / length
                offset = (x - other.x) * nx + (y - other.y) * ny
                x, y = c.x + offset * nx, c.y + offset * ny
                if kind_of_type(c.type) in CUBES:
                    x, y = _cube_hit(c, x, y, dx, dy)
                return x, y, z
        return c.x, c.y, 0.0

    return spot(beam, True, set()), spot(beam, False, set())


def _incident_beam(layout, beam):
    incoming = [b for b in layout.beams.values()
                if b.target == beam.source and b.source in layout.components and b.id != beam.id]
    return next((b for b in incoming if b.id == beam.incident_beam_id),
                incoming[0] if len(incoming) == 1 else None)


def mirror_cube_input(layout, beam):
    from .model import kind_of_type
    from .orient import CUBES

    mirror, cube = layout.components.get(beam.source), layout.components.get(beam.target)
    if mirror is None or cube is None or kind_of_type(mirror.type) != "mirror" or kind_of_type(cube.type) not in CUBES:
        return None
    return _incident_beam(layout, beam)


def fixed_reflection_parts(layout):
    """Source and mirror pose are inputs to forward reflection."""
    fixed = set()
    for beam in layout.beams.values():
        incident = mirror_cube_input(layout, beam)
        if incident is not None:
            fixed.add(beam.source)
            if layout.components[incident.source].type in ("laser", "laser_lbl_model", "white_light", "beam_entry"):
                fixed.add(incident.source)
    return fixed


def reflected_ray(layout, beam, beam_height=50.8):
    """Expose the traced mirror ray to the receiver-placement command."""
    from .raytrace import trace

    if mirror_cube_input(layout, beam) is None:
        return None
    result = trace(layout, beam, beam_height)
    if result is None or not any(result[3]):
        return None
    mirror = layout.components[beam.source]
    x, y, z = result[0]
    return (x, y, z + mounting_height(layout, mirror, layout.table.style, beam_height)), result[3]


def stage_settings(c):
    spec = STAGES[c.type]
    position = float(c.optics.get("position_mm", 0.0))
    reference = float(c.optics.get("reference_mm", 0.0))
    return position, reference, float(c.optics.get("deck_height_mm", spec["deck"]))


def stage_for(layout, c):
    eid = c.mount.get("stage_id")
    return next((s for s in layout.components.values()
                 if (s.sch_id == eid or s.id == eid) and s.type in STAGES), None) if eid else None


def stage_xy(stage, x, y):
    a = math.radians(stage.angle)
    return stage.x + x * math.cos(a) + y * math.sin(a), stage.y - x * math.sin(a) + y * math.cos(a)


def local_pose(stage, c, xy=None):
    position, _, _ = stage_settings(stage)
    a = math.radians(stage.angle)
    x, y = (c.x, c.y) if xy is None else xy
    dx, dy = x - stage.x, y - stage.y
    scale = stage.display_scale * (ODL_SCALE if stage.type == "delay_odl600" else 1)
    return dict(stage_id=stage.sch_id or stage.id, x_mm=(dx * math.cos(a) - dy * math.sin(a)) / scale - position,
                y_mm=(dx * math.sin(a) + dy * math.cos(a)) / scale, angle_deg=c.angle - stage.angle)


def stage_step(stage):
    return max(0.0001, min(25.4, float(stage.optics.get("step_mm", 0.1))))


def limit_to_deck(stage, x, y):
    spec = STAGES[stage.type]
    half_x, half_y = spec["top"] / 2, spec["top_width"] / 2
    return max(-half_x, min(half_x, x)), max(-half_y, min(half_y, y))


def mounted_xy(stage, x, y):
    position, _, _ = stage_settings(stage)
    scale = stage.display_scale * (ODL_SCALE if stage.type == "delay_odl600" else 1)
    return stage_xy(stage, scale * (position + x), scale * y)


def update_mounts(layout):
    """Derive mounted world poses; retain an orphan's last pose for delete/undo."""
    changed = []
    for c in layout.components.values():
        stage = stage_for(layout, c)
        if stage is None:
            continue
        x, y = mounted_xy(stage, float(c.mount.get("x_mm", 0)), float(c.mount.get("y_mm", 0)))
        angle = stage.angle + float(c.mount.get("angle_deg", 0))
        if (c.x, c.y, c.angle) != (x, y, angle):
            c.x, c.y, c.angle = x, y, angle
            changed.append(c.id)
    return changed


def mounting_height(layout, c, board_style, beam_height=50.8):
    from .mounts3d import optic_height
    stage = stage_for(layout, c)
    if stage is not None:
        scale = stage.display_scale * (ODL_SCALE if stage.type == "delay_odl600" else 1)
        return stage.riser_mm + scale * stage_settings(stage)[2] + float(c.mount.get("height_mm", beam_height)) + c.riser_mm
    from .mounts3d import MODELS
    model = MODELS.get(c.type)
    z = optic_height(c.type, board_style, beam_height)
    return (z * c.display_scale if model is not None and not model.post else z) + c.riser_mm


def stage_summary(c, layout):
    pos, ref, deck = stage_settings(c)
    children = [p.label or p.type for p in layout.components.values() if stage_for(layout, p) is c]
    delta = pos - ref
    lines = [f"Position {pos:g} mm; reference {ref:g} mm; deck {deck:g} mm",
             "Mounted: " + (", ".join(children) or "none")]
    if c.type == "delay_odl600":
        lines.append(f"Built-in double pass: ΔL = {2 * delta:g} mm; Δt = {2 * delta / C_MM_PER_PS:g} ps")
        lines.append("Relative to reference; nominal 87.7 mm beam height. No hardware control.")
    else:
        # Count each actual segment once, including internal segments between mounted parts.
        mounted = {p.id for p in layout.components.values() if stage_for(layout, p) is c}
        actual, reference = 0.0, 0.0
        segments = 0
        for b in layout.beams.values():
            if not mounted.intersection((b.source, b.target)):
                continue
            a, z = layout.components.get(b.source), layout.components.get(b.target)
            if a is None or z is None:
                continue
            def xyz(p, at_reference):
                x, y = p.x, p.y
                if at_reference and p.id in mounted:
                    ang = math.radians(c.angle)
                    x, y = x - delta * math.cos(ang), y + delta * math.sin(ang)
                return x, y, mounting_height(layout, p, layout.table.style)
            actual += math.dist(xyz(a, False), xyz(z, False))
            reference += math.dist(xyz(a, True), xyz(z, True))
            segments += 1
        if segments:
            change = actual - reference
            lines.append(f"Connected geometry: ΔL = {change:.6g} mm; Δt = {change / C_MM_PER_PS:.6g} ps (vacuum)")
        else:
            lines.append("Mount and connect optics to calculate geometric path change.")
        lines.append("Ideal centre-to-centre segments; alignment/apertures are not ray-traced.")
    return "\n".join(lines)


def optical_link_error(source, target):
    if source.layout_type() in NON_OPTICAL or target.layout_type() in NON_OPTICAL:
        return "The stage is mechanical and the counter takes electrical pulses; use their settings, not an optical beam."
    if source.layout_type() in TERMINALS:
        if source.layout_type() == "ccd_hsc410":
            return "The CCD is an imaging terminal. Its output is image data, not a transmitted optical beam."
        return "The single-photon detector absorbs the light; its output is an electrical pulse. Associate it in the counter settings."
    if target.layout_type() == "laser_lbl_model":
        return "The variable-wavelength laser is a source; draw a beam out of its output port."
    return ""
