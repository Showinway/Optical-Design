"""Input-based expectations only; these functions do not acquire hardware data."""

from __future__ import annotations

import math
from types import SimpleNamespace


CHANNELS = ("CH1", "CH2", "CH3", "CH4")
DETECTOR_FIELDS = ("input_power_pw", "wavelength_nm", "efficiency_pct", "dark_cps", "integration_s")
MANUAL_SOURCES = {
    "spdm25b": "SPDM25B user manual, section 2.1.1, p.4",
    "lbspcm4": "LBSPCM series user manual, performance specifications, pp.41–42",
}
DEVICE_SPECS = {
    "spdm25b": "Si-APD, free-space; 400–1100 nm; 50±3% at 850 nm, 2% at 1064 nm; "
                "dark count <25 cps (upper bound, not a reading); dead time ~50 ns; "
                "maximum count rate >15 MHz (not an exact ceiling); jitter <800 ps; LVTTL output.",
    "lbspcm4": "4 electronic LVTTL input channels, rising-edge trigger; TCSPC, no optical input. "
               "TDC dead time <10 ns; instantaneous saturation rate 100 Mcps; maximum transfer "
               "40 M events/s; TTTR T2/T3 resolution 16 ps. Histogram settings start at 64 ps "
               "in the manual table (the same table also cites a 16 ps range example). "
               "No timing histogram is inferred from average power.",
}


def device_type(component) -> str:
    typ = getattr(component, "type", "") or getattr(component, "part", "")
    if typ in DEVICE_SPECS:
        return typ
    return {"single_photon": "spdm25b", "photon_counter": "lbspcm4"}.get(getattr(component, "kind", ""), typ)


def device_optics(component, layout=None) -> dict:
    """Schematic settings are authoritative when a placed part is linked."""
    if getattr(component, "_optics_override", False):
        return component.optics  # unsaved dialog preview
    eid = getattr(component, "sch_id", "")
    if layout is not None and eid in layout.schematic.elements:
        return layout.schematic.elements[eid].optics
    return component.optics


def _incoming_wavelength(component, layout):
    """Use one declared incoming wavelength; never infer a broadband spectrum."""
    if layout is None:
        return None, [], []
    eid = getattr(component, "sch_id", "") or getattr(component, "id", "")
    if eid in layout.schematic.elements:
        links, nodes = list(layout.schematic.links.values()), layout.schematic.elements
    else:
        eid = getattr(component, "id", "")
        links, nodes = list(layout.beams.values()), layout.components
    incoming = [link for link in links if link.target == eid]
    if not incoming:
        return None, [], []
    upstream, seen, broadband = [link.source for link in incoming], set(), False
    while upstream:
        source = upstream.pop()
        if source in seen:
            continue
        seen.add(source)
        node = nodes.get(source)
        if getattr(node, "kind", "") == "sample_holder" or getattr(node, "type", "") in ("sample_cmh1", "sample_cmh1_fiber"):
            continue
        if node is not None and (getattr(node, "kind", "") == "white_light" or getattr(node, "type", "") == "white_light"):
            broadband = True
        upstream.extend(link.source for link in links if link.target == source)
    known = []
    for link in incoming:
        try:
            wl = _number(link.wavelength_nm, "Incoming wavelength", positive=True)
        except ValueError:
            wl = None
        if wl is not None:
            known.append(wl)
    if broadband:
        return None, known, ["Broadband source upstream: no monochromatic wavelength is inferred, including through filters. Enter an explicit effective wavelength and efficiency only if justified by your spectrum."]
    if len(incoming) != 1:
        return None, known, ["Multiple incoming beams: enter an explicit effective wavelength and efficiency; no spectrum or per-beam power is inferred."]
    if not known:
        return None, [], ["Incoming wavelength is unspecified or invalid; enter an explicit wavelength."]
    return known[0], known, []


def _number(value, key, *, positive=False, maximum=None):
    if value is None or value == "":
        return None
    try:
        if isinstance(value, bool):
            raise ValueError()
        n = float(value)
    except (TypeError, ValueError, OverflowError):
        raise ValueError(f"{key}: enter a finite number.") from None
    if not math.isfinite(n) or n < 0 or (positive and n == 0):
        raise ValueError(f"{key}: enter a finite {'positive' if positive else 'non-negative'} number.")
    if maximum is not None and n > maximum:
        raise ValueError(f"{key}: must not exceed {maximum:g}.")
    return n


def normalize_device_optics(typ: str, values: dict, previous: dict | None = None) -> dict:
    """Validate editable settings while preserving unrelated optics keys."""
    out = dict(previous or {})
    if typ not in DEVICE_SPECS:
        raise ValueError("Unsupported detector/counter type.")
    fields = DETECTOR_FIELDS if typ == "spdm25b" else ("gate_s",)
    for key in fields:
        if key not in values:
            continue
        n = _number(values[key], key, positive=key in ("wavelength_nm", "integration_s", "gate_s"),
                    maximum=100 if key == "efficiency_pct" else None)
        if n is None:
            out.pop(key, None)
        else:
            out[key] = n
    if typ == "lbspcm4" and "channels" in values:
        links = values["channels"]
        if not isinstance(links, dict) or any(k not in CHANNELS or not isinstance(v, str) for k, v in links.items()):
            raise ValueError("channels: use CH1–CH4 with schematic detector IDs.")
        out["channels"] = {k: v for k, v in links.items() if v}
    return out


def detector_response(component, layout=None) -> dict:
    """P/(hc/λ) × efficiency, with optional measured dark rate and explicit time.

    Unknown dark rate leaves total expected_cps/counts unknown; signal-only
    expectations remain available. No dead-time correction or noise is invented.
    """
    r = dict(signal_cps=None, signal_counts=None, expected_cps=None, expected_counts=None,
             efficiency_pct=None, efficiency_source="", dark_cps=None, integration_s=None,
             wavelength_nm=None, wavelength_source="", errors=[], missing=[], warnings=[])
    if device_type(component) != "spdm25b":
        r["errors"].append("This device is not an SPDM25B optical detector.")
        return r
    try:
        p = normalize_device_optics("spdm25b", device_optics(component, layout))
    except ValueError as exc:
        r["errors"].append(str(exc))
        return r
    power, wl, eff = (p.get(k) for k in ("input_power_pw", "wavelength_nm", "efficiency_pct"))
    inferred, incoming, warnings = _incoming_wavelength(component, layout)
    r["warnings"].extend(warnings)
    if wl is None and inferred is not None:
        wl = inferred
        r["wavelength_source"] = "Single incoming connection's declared wavelength"
    elif wl is not None:
        r["wavelength_source"] = "User-provided effective wavelength"
        if any(not math.isclose(wl, value, rel_tol=0, abs_tol=1e-9) for value in incoming):
            r["warnings"].append(f"Wavelength mismatch: explicit {wl:g} nm differs from incoming beam wavelength(s) "
                                 + ", ".join(f"{v:g} nm" for v in sorted(set(incoming))) + ". Verify the effective-wavelength assumption.")
    r["wavelength_nm"] = wl
    r["dark_cps"], r["integration_s"] = p.get("dark_cps"), p.get("integration_s")
    if wl is not None and not 400 <= wl <= 1100:
        r["errors"].append("Wavelength is outside the documented 400–1100 nm response range.")
        return r
    if eff is None and wl in (850, 1064):
        eff = 50.0 if wl == 850 else 2.0
        r["efficiency_source"] = f"{MANUAL_SOURCES['spdm25b']}: " + ("50±3% at 850 nm (nominal 50%)" if wl == 850 else "2% at 1064 nm")
    elif eff is not None:
        r["efficiency_source"] = "User-provided efficiency"
    r["efficiency_pct"] = eff
    r["missing"] = [name for name, value in (("input power (pW)", power), ("wavelength (nm)", wl),
                                             ("efficiency (%) at this wavelength", eff)) if value is None]
    if r["missing"]:
        return r
    signal = power * 1e-12 * (wl * 1e-9) / (6.62607015e-34 * 299792458.0) * (eff / 100)
    total = signal + r["dark_cps"] if r["dark_cps"] is not None else None
    time = r["integration_s"]
    signal_counts = signal * time if time is not None else None
    counts = total * time if total is not None and time is not None else None
    if any(v is not None and not math.isfinite(v) for v in (signal, total, signal_counts, counts)):
        r["errors"].append("Inputs exceed the finite calculation range; reduce power or time.")
        return r
    r.update(signal_cps=signal, signal_counts=signal_counts, expected_cps=total, expected_counts=counts)
    r["warnings"].append("Ideal linear expectation; dead time (~50 ns), afterpulses and timing statistics are not modeled.")
    if (total if total is not None else signal) >= 1e6:
        r["warnings"].append("High ideal rate: dead-time losses may be material. >15 MHz is a documented lower bound on maximum rate, not a clipping threshold.")
    return r


def counter_response(component, layout) -> dict:
    """Per-channel expectations from stable schematic detector IDs and gate_s."""
    r = {"gate_s": None, "channels": {}, "errors": []}
    if device_type(component) != "lbspcm4":
        r["errors"].append("This device is not an LBSPCM-4 counter.")
        return r
    try:
        p = normalize_device_optics("lbspcm4", device_optics(component, layout))
    except ValueError as exc:
        r["errors"].append(str(exc))
        return r
    gate = r["gate_s"] = p.get("gate_s")
    for channel in CHANNELS:
        eid = p.get("channels", {}).get(channel, "")
        row = dict(detector_id=eid, status="Unlinked", signal_cps=None, signal_counts=None,
                   expected_cps=None, expected_counts=None, warnings=[])
        el = layout.schematic.elements.get(eid) if eid else None
        if eid and el is None:
            row["status"] = "Detector missing"
        elif el is not None:
            if device_type(el) != "spdm25b":
                row["status"] = "Linked element is not an SPDM25B detector"
            else:
                settings = dict(el.optics)
                settings.pop("integration_s", None)  # counter gate owns its counting window
                response = detector_response(SimpleNamespace(type="spdm25b", id=el.id, optics=settings,
                                                             _optics_override=True), layout)
                row.update(signal_cps=response["signal_cps"], expected_cps=response["expected_cps"], warnings=response["warnings"])
                row["status"] = "; ".join(response["errors"]) or ("Missing " + ", ".join(response["missing"]) if response["missing"] else "Ideal estimate")
                if row["signal_cps"] is not None and row["expected_cps"] is None:
                    row["status"] += "; dark rate unknown"
                if gate is not None:
                    for rate, counts in (("signal_cps", "signal_counts"), ("expected_cps", "expected_counts")):
                        if row[rate] is not None:
                            value = row[rate] * gate
                            if math.isfinite(value):
                                row[counts] = value
                            else:
                                row["status"] = "Gate exceeds the finite calculation range"
                else:
                    row["status"] += "; gate time missing"
        r["channels"][channel] = row
    return r


def response_summary(response: dict) -> str:
    if response["errors"]:
        return "; ".join(response["errors"])
    if response["missing"]:
        return "Unavailable: enter " + ", ".join(response["missing"]) + "."
    text = f"Ideal signal {response['signal_cps']:.6g} cps"
    if response["expected_cps"] is None:
        text += "; dark rate unknown, total unavailable"
    else:
        text += f"; total {response['expected_cps']:.6g} cps"
    if response["expected_counts"] is not None:
        text += f"; {response['expected_counts']:.6g} expected counts / {response['integration_s']:g} s"
    elif response["signal_counts"] is not None:
        text += f"; {response['signal_counts']:.6g} signal counts / {response['integration_s']:g} s"
    else:
        text += "; acquisition time not supplied"
    text += ". Estimate, not a hardware measurement."
    for warning in response["warnings"]:
        if warning.startswith("Wavelength mismatch"):
            text += " " + warning
    return text


def device_summary(component, layout=None) -> str:
    typ = device_type(component)
    if typ == "spdm25b":
        return response_summary(detector_response(component, layout))
    if typ == "lbspcm4" and layout is not None:
        r = counter_response(component, layout)
        if r["errors"]:
            return "; ".join(r["errors"])
        linked = sum(bool(row["detector_id"]) for row in r["channels"].values())
        gate = f"{r['gate_s']:g} s" if r["gate_s"] is not None else "not set"
        return f"4-channel electronic counter; {linked}/4 linked; gate {gate}. Input-based estimates only."
    return ""
