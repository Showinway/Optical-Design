"""User-configured optics and ideal geometric estimates; no hardware acquisition."""

from __future__ import annotations

import math


OBJECTIVE_DEFAULTS = {"na": .75, "magnification": 50.0, "working_distance_mm": 4.0,
                      "tube_focal_length_mm": 200.0, "focal_length_mm": 4.0}
IMAGING_SPECS = {
    "objective_hp50": "Bidirectional objective: focusing and collection. HP-PLNAPO50XNIR-HR "
                        "drawing engraving specifies 50X/0.75, infinity/f=200 and WD=4 mm. "
                        "The nominal focal length 4 mm is derived as 200/50 for a compatible "
                        "200 mm tube lens. Immersion medium, transmission and spectral band "
                        "are unspecified; editable values override these documented defaults.",
    "ccd_hsc410": "HSC-410 drawing supplies outer geometry only. Functional behavior is a generic CCD "
                   "optical terminal; sensor parameters are unspecified. The front window is a "
                   "mechanical reference, not a verified sensor plane. No images are synthesized.",
    "laser_lbl_model": "LBL drawing supplies outer geometry only. This is a software-configurable "
                       "variable-wavelength source; the drawing's model name does not set wavelength or power.",
}
IMAGING_TYPES = frozenset(IMAGING_SPECS)
IMAGING_FIELDS = {
    "objective_hp50": ("na", "immersion_n", "magnification", "focal_length_mm", "tube_focal_length_mm",
                        "working_distance_mm", "transmission_pct", "wavelength_nm", "wavelength_min_nm", "wavelength_max_nm"),
    "ccd_hsc410": ("pixels_x", "pixels_y", "pixel_size_um", "exposure_ms", "quantum_efficiency_pct",
                    "full_well_e", "read_noise_e", "sensor_depth_mm"),
    "laser_lbl_model": ("wavelength_nm",),
}


def imaging_type(component) -> str:
    typ = getattr(component, "type", "") or getattr(component, "part", "")
    if typ in IMAGING_SPECS:
        return typ
    return {"objective": "objective_hp50", "ccd": "ccd_hsc410", "variable_laser": "laser_lbl_model"}.get(
        getattr(component, "kind", ""), typ)


def imaging_optics(component, layout=None) -> dict:
    """Effective defaults plus authoritative schematic settings, including explicit unknowns."""
    stored = getattr(component, "optics", {})
    eid = getattr(component, "sch_id", "")
    if not getattr(component, "_optics_override", False) and layout is not None and eid in layout.schematic.elements:
        stored = layout.schematic.elements[eid].optics
    out = dict(OBJECTIVE_DEFAULTS) if imaging_type(component) == "objective_hp50" else {}
    out.update(stored)
    return out


def _number(value, key, *, zero=False, percent=False, integer=False):
    if value is None or value == "":
        return None
    try:
        if isinstance(value, bool):
            raise ValueError()
        number = float(value)
    except (TypeError, ValueError, OverflowError):
        raise ValueError(f"{key}: enter a finite number.") from None
    if not math.isfinite(number) or number < 0 or (number == 0 and not zero):
        raise ValueError(f"{key}: enter a finite {'non-negative' if zero else 'positive'} number.")
    if percent and number > 100:
        raise ValueError(f"{key}: must be between 0 and 100.")
    if integer and not number.is_integer():
        raise ValueError(f"{key}: enter a positive integer.")
    return int(number) if integer else number


def normalize_imaging_optics(typ: str, values: dict, previous: dict | None = None) -> dict:
    """Validate known fields, preserve unrelated keys, and leave blanks unspecified.

    A cleared documented objective default is stored as None so it stays unknown
    after saving/loading instead of silently restoring the default.
    """
    if typ not in IMAGING_SPECS:
        raise ValueError("Unsupported imaging device type.")
    out = dict(previous or {})
    for key in IMAGING_FIELDS[typ]:
        if key not in values and key not in out:
            continue
        value = values[key] if key in values else out[key]
        percent = key in ("transmission_pct", "quantum_efficiency_pct")
        number = _number(value, key, zero=percent or key in ("read_noise_e", "sensor_depth_mm"),
                         percent=percent, integer=key in ("pixels_x", "pixels_y"))
        if number is None and not (typ == "objective_hp50" and key in OBJECTIVE_DEFAULTS):
            out.pop(key, None)
        else:
            out[key] = number
    effective = dict(OBJECTIVE_DEFAULTS) if typ == "objective_hp50" else {}
    effective.update(out)
    na, n = effective.get("na"), effective.get("immersion_n")
    if na is not None and n is not None and na > n:
        raise ValueError("na: must not exceed immersion_n.")
    low, high = effective.get("wavelength_min_nm"), effective.get("wavelength_max_nm")
    if (low is None) != (high is None):
        raise ValueError("Spectral band: supply both minimum and maximum wavelength, or leave both blank.")
    if low is not None and low >= high:
        raise ValueError("Spectral band: minimum must be smaller than maximum.")
    return out


def objective_response(component, layout=None) -> dict:
    r = dict(acceptance_half_angle_deg=None, airy_radius_um=None, missing=[], errors=[], warnings=[])
    if imaging_type(component) != "objective_hp50":
        r["errors"].append("This device is not an objective.")
        return r
    try:
        p = normalize_imaging_optics("objective_hp50", imaging_optics(component, layout))
    except ValueError as exc:
        r["errors"].append(str(exc))
        return r
    na, n, wl = (p.get(key) for key in ("na", "immersion_n", "wavelength_nm"))
    low, high = p.get("wavelength_min_nm"), p.get("wavelength_max_nm")
    checked = [wl] if wl is not None else []
    if layout is not None:
        from .detectors import _incoming_wavelength
        _, incoming, messages = _incoming_wavelength(component, layout)
        checked.extend(incoming)
        r["warnings"].extend(messages)
    if low is not None and any(not low <= value <= high for value in checked):
        r["warnings"].append("Wavelength outside the configured rated band; actual performance and transmission there are unverified. The band is not modeled as a perfect cutoff filter.")
    if na is not None and n is not None:
        r["acceptance_half_angle_deg"] = math.degrees(math.asin(na / n))
    else:
        r["missing"].append("NA and immersion index for ideal acceptance angle")
    if na is not None and wl is not None:
        radius = .61 * (wl / 1000) / na
        if math.isfinite(radius):
            r["airy_radius_um"] = radius
        else:
            r["errors"].append("Inputs exceed the finite Airy-radius calculation range.")
    else:
        r["missing"].append("NA and wavelength for nominal Airy radius")
    return r


def ccd_response(component, layout=None) -> dict:
    r = dict(sensor_width_mm=None, sensor_height_mm=None, missing=[], errors=[])
    if imaging_type(component) != "ccd_hsc410":
        r["errors"].append("This device is not a CCD.")
        return r
    try:
        p = normalize_imaging_optics("ccd_hsc410", imaging_optics(component, layout))
    except ValueError as exc:
        r["errors"].append(str(exc))
        return r
    pitch = p.get("pixel_size_um")
    for pixels, dimension in (("pixels_x", "sensor_width_mm"), ("pixels_y", "sensor_height_mm")):
        if pitch is None or p.get(pixels) is None:
            r["missing"].append(pixels + " and pixel pitch for " + dimension)
            continue
        value = p[pixels] * (pitch / 1000)
        if math.isfinite(value):
            r[dimension] = value
        else:
            r["errors"].append("Inputs exceed the finite sensor-dimension calculation range.")
    return r


def imaging_summary(component, layout=None) -> str:
    typ = imaging_type(component)
    if typ not in IMAGING_SPECS:
        return ""
    try:
        p = normalize_imaging_optics(typ, imaging_optics(component, layout))
    except ValueError as exc:
        return str(exc)
    if typ == "laser_lbl_model":
        wl = p.get("wavelength_nm")
        return "Variable wavelength: " + (f"{wl:g} nm." if wl is not None else "Unspecified.")
    if typ == "ccd_hsc410":
        r = ccd_response(component, layout)
        if r["errors"]:
            return "; ".join(r["errors"])
        width, height = r["sensor_width_mm"], r["sensor_height_mm"]
        text = "Optical terminal; generic CCD. Sensor width " + (f"{width:g} mm" if width is not None else "unknown")
        text += "; height " + (f"{height:g} mm" if height is not None else "unknown")
        return text + ". Geometry alone supplies no sensor parameters or image."
    r = objective_response(component, layout)
    if r["errors"]:
        return "; ".join(r["errors"])
    angle, radius = r["acceptance_half_angle_deg"], r["airy_radius_um"]
    text = "Bidirectional focusing / collection. Ideal acceptance half-angle "
    text += f"{angle:.6g} deg (asin(NA/n))" if angle is not None else "unknown (enter NA and immersion n)"
    text += "; nominal Airy radius "
    text += f"{radius:.6g} um (0.61 lambda/NA)" if radius is not None else "unknown (enter wavelength and NA)"
    text += ". Circular, diffraction-limited pupil assumption; no aberration, autofocus or full ray tracing."
    if r["warnings"]:
        text += "\n" + "\n".join(r["warnings"])
    return text
