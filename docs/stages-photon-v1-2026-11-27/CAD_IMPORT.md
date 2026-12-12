# Four-component CAD import (2026-11-27)

All outputs are confined to this staging project. The vendor STEP/PDF files in
`H:\All for PHD science\Optical-Layout-Designer-main\component_library\incoming`
are read-only inputs. No app module or existing mesh is changed by the converter.

## Reproduce

Run from any working directory in PowerShell:

```powershell
& 'H:\All for PHD science\PythonEnvironment\Scripts\python.exe' 'D:\HuaweiMoveData\Users\Xiao YunWei\Documents\ChatGPT\软件设计\new-components-2026-11-27\tools\convert_new_cad.py'
```

Optional final arguments select individual model folders. `--inspect` instead writes
unposed raw previews and a per-solid/per-shell bounds inventory in `source-notes`.
`tools/inspect_new_cad.py` additionally records analytic cylinders/planes. No package
installation is required. The converter is independent of `optolayout` imports.

The face triangulation algorithm follows the original `optolayout/cad3d.py` and
`tools/simplify_cad.py`: OpenCascade mesh deflection 0.12 mm, angle 0.25 rad,
face orientations honored, then PyVista quadric decimation with volume preservation.
It applies only a rigid axis permutation/translation; there is no scale factor,
anisotropic stretch, or dimension-fitting step. OpenCascade honors STEP units
(including ODL's metre declaration) and returns millimetres. Mesh targets are
10,000 base + 8,500 carriage triangles per stage, 12,000 SPDM, 8,000 counter.
The generated `component_library/mesh/new_components_metadata.json` records each
source hash, pose, actual final bounds, original tessellated bounds, triangle
count, file size, dimensions, and maximum decimation-related bounds change.

## Coordinate contract

Right-handed local coordinates, millimetres, +z up. Each stage has its origin on
the breadboard directly under the centered carriage. Both base and carriage
meshes share that origin. Render the base unchanged and translate the carriage
alone by `(position_mm, 0, 0)`. The centered pose is application zero, not an
assertion about a hardware controller's home/encoder coordinate.

| Model | Source origin in vendor coordinates | Local +x | Local +z | Reference |
|---|---|---|---|---|
| EM-LSS90-300C1 | (258.041407, 320.755412, 358.304424) | vendor -z | vendor +y | CAD carriage is already centered |
| ODL600_M-Step | (-40.960322731, -57.608708507, 16.785289531) | vendor +x | vendor +y | moving assembly shifted +63.071631304 vendor x before posing |
| SPDM25B | (-11.075956966, -10.101797887, 61.861810259) | vendor +z | vendor +y | front clear optical aperture plane/axis |
| LBSPCM-4 | (134.367542282, 115.963693895, 257.735325214) | vendor +z | vendor +y | footprint center at foot-bottom plane |

For SPDM, +x points toward the incoming source and the body lies mainly at
negative x. Its input axis is at local (0,0,0), identified from the coaxial
6.0/6.73/6.98/7.62 mm radii at vendor x=-11.075956966,
y=-10.101797887; the front window plane is vendor z=61.861810259.
Place the detector origin 18.000003 mm above a board to seat its base directly
on it. A post raises that origin further in the ordinary way.

LBSPCM-4 is an electrical time-correlated single-photon **counter**, not an
optical detector. Its front panel has SYNC, marker, counter, reference-clock,
and data interfaces. It has no optical input and no optical-axis/base-height
offset; it is placed with its feet at z=0. +x points toward its front handles.

## Stage partition and dimensions

### EM-LSS90-300C1

Outputs: `EM-LSS90-300C1_base.ply`, `EM-LSS90-300C1_carriage.ply`.
The STEP contains 34 solids. Moving solid indices (zero-based in
`TopExp_Explorer(..., TopAbs_SOLID)` traversal) are
`0,3,6,8,9,11,13,14,16,17,19,20,25,26,27,29`; all other solids are fixed.
The moving group includes the perforated main deck, end guards, fasteners,
bearing/nut components. The long screw and motor remain fixed.

The deck top is exactly z=45 mm and the nominal mounting platform is 90 x 90 mm.
The supplied PDF drawing identifies 300 mm travel; use position -150 to +150 mm.
The complete CAD footprint, including motor/knob and side nameplate, is about
x=[-210,314], y=[-45.2,45] mm, 524 x 90.2 mm. The moving guards/bolts extend
about x=+-57.723 mm beyond the centered platform. At either extreme the carriage
still lies inside the longitudinal rail envelope by approximately 2.28 mm.
The documented PDF mounting hole layout is eight M6-compatible mounting holes,
25 M6 tapped deck holes and 5 mm locating holes; the drawn 430 mm body dimension
does not include the whole 524 mm motor/knob envelope.

### ODL600/M

Outputs: `ODL600_M-Step_base.ply`, `ODL600_M-Step_carriage.ply`.
The STEP contains no solids, but 339 separate shells. These are sufficient for
a geometric partition without approximating the carriage with a box.
The exact moving shell selection is in `ODL_MOVING` in the converter and the
metadata JSON: shells 1-31, 88, 90-92, 95-98, 100, 186-208, 211, 214-219,
256-338. This includes the bearing/nut assembly, 120 x 120 mm moving deck,
adapter, the two mirror mounts, optics and fasteners. The fixed knife-edge
mirror/prism hardware at the vendor x-negative end remains with the base.

The main carriage deck (shell 96) is z=50.000000 mm. The documented optical beam
height is 87.7 mm and complete hardware height is approximately 104.0252 mm.
The 120 x 120 mm platform is the general mounting deck; the included optics
occupy part of it. The optical adapter sits on the platform, so z=50 is not a
free optical beam height.

The 800 x 130 mm main base is centered under the rail. The original CAD carriage
was 63.071631304 mm left of the rail center. Only the moving group is shifted to
the center before export. Use -300 to +300 mm from the new application zero,
corresponding to the manufacturer's documented 600 mm stage travel. The centered
120 mm deck leaves 15 mm inside each end of the 750 mm guide rails at these
extremes. This is a mechanically centered visualization coordinate, not a measured
mapping to controller endstop activation. The full CAD includes an additional
6.4 mm at the fixed-optic end and about 39.112 mm of two short cable leads at the
other end, making its complete occupancy about 845.512 x 130 mm. The PDF's
806.4 mm body/optics length excludes those leads. Preserve both in clearance work.

One isolated shell (index 255) is a tiny floating annotation at vendor
z=229.77 to 230.35 mm, far outside the physical 130 mm-wide assembly. Only this
annotation shell is omitted. The cable chain underneath is retained with the
base in its vendor pose: its links are not articulated as the carriage moves.
This limitation affects appearance, not platform/optic movement.

## Detector and counter dimensions

Outputs: `SPDM25B.ply`, `LBSPCM-4.ply`.

SPDM's exact CAD occupancy is 117.200178 x 77.000000 x 34.002710 mm including
connectors/fasteners. Its main body length is 111 mm. Canonical exact occupancy
is approximately x=[-115.150178,2.05], y=[-38.5,38.5],
z=[-18.000003,16.002707] mm. The free-space input is the single central circular
front optical window, not the rear electrical connectors. **The PDF/manual
states 111 x 77 x 31.09/31.1 mm, whereas this supplied STEP is 34.002710 mm tall.**
The file is retained at its true supplied size and its measured optical-axis
height is 18.000003 mm. Treat the STEP/PDF revision discrepancy explicitly; do
not force-fit the CAD to the drawing by rescaling.

LBSPCM exact CAD occupancy is 300 x 235 x 115 mm: canonical
x=[-150,150], y=[-117.5,117.5], z=[0,115] mm. Its enclosure panel height is
100 mm and feet add 15 mm. The drawing's overall depth is 299.30 mm, a 0.70 mm
difference from the supplied STEP, which remains unscaled. Front handles and
feet are included in the CAD footprint.

## Evidence and verification

Local source drawings: `EM-LSS90-300C1/PDF图纸-EM-LSS90-300C1.pdf`,
`ODL600_M-Step/ttn126375-e0w.pdf`, `SPDM25B/PDF图纸-SPDM25B.pdf`,
`LBSPCM-4/PDF图纸-LBSPCM-4.pdf`. The SPDM and LBSPCM manuals provide device
identity and interface descriptions. Text extractions are in `source-notes`.
Rendered source drawings and final canonical previews are in
`source-notes/previews`; stages show stationary parts gray and moving parts blue.

Final verification reloads the six emitted PLY files and checks finite vertices,
triangular faces, the under-20,000 triangle budget, positive dimensions, stage
base z=0, deck levels 45/50 mm, and detector base offset. The metadata preserves
pre/post simplification bounds so the small decimation changes are reviewable.
The converter itself does not model optical signal processing, cable routing
deformation, mechanical thread motion or controller state.

Validation completed successfully; the recorded result is
`source-notes/cad-validation.json`. Final triangle counts are EM 9,999 + 8,500,
ODL 10,000 + 8,499, SPDM 11,999, counter 8,000. The largest observed change to
any axis-aligned bound after simplification was 0.089374 mm (ODL carriage top);
deck reference planes remain at 45 and 50 mm. Source SHA256 values match after
conversion. Final canonical previews were visually checked against the rendered
drawings. Large temporary raw PLYs have been removed; `--inspect` regenerates them.
