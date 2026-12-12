# Four Optical Component Schematic Icons Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Replace four schematic text placeholders with the approved optical symbols.

**Architecture:** Add four small `QPainter` draw functions beside the existing schematic symbols and register them in `SCH_SYMBOLS`. Verify the user-visible pixels by rendering the real symbol functions offscreen.

**Tech Stack:** Python, PySide6 `QPainter`, existing standalone test style.

**Spec:** `docs/superpowers/specs/2026-11-12-schematic-icons-design.md`

## Global Constraints

- Preserve the data model, physical settings, layout drawings, and 3D models.
- Reflective and transmissive gratings share one icon; all filter modes share one icon.

## Review Focus

- Missing purple-to-green transition on the filter.
- Grating accidentally rendered as transmissive or with a sloped right edge.
- Attenuator loses one of its four ordered gray bands.
- Spectrometer loses its spectrum curve.
- Existing schematic symbols stop rendering.

---

### Task 1: Render the approved symbols

**Files:**
- Modify: `optolayout/schematic.py`
- Create: `tests/test_new_schematic_icons.py`

**Interfaces:**
- Consumes: `SCH_SYMBOLS: dict[str, Callable[[QPainter], None]]`
- Produces: `_sym_attenuator`, `_sym_grating`, `_sym_spectrometer`, `_sym_filter`

- [ ] Write an offscreen rendering test that checks the four gray bands, reflected purple ray and vertical grating edge, blue spectrum curve, and purple/green filter rays.
- [ ] Run the test against the current text placeholders and confirm it fails because the required colored pixels are absent.
- [ ] Implement the four draw functions and register them in `SCH_SYMBOLS`.
- [ ] Run the focused test, existing smoke test, and an offscreen palette render.
