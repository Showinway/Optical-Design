# Objective, CCD camera and laser head CAD import

All inputs are read-only vendor files under
`H:\All for PHD science\Optical-Layout-Designer-main\component_library\incoming`.
Generated files are written under the project containing the converter. The converter does not import
or modify `optolayout`. Lengths are millimetres. Every pose is a right-handed
rigid source transform with scale 1; no overall rescaling or dimension fitting
is applied. Mesh simplification cleanup is documented separately below.

## Reproduce

```powershell
& 'H:\All for PHD science\PythonEnvironment\Scripts\python.exe' 'H:\All for PHD science\Optical-Layout-Designer-main\tools\convert_objective_camera_laser.py'
```

The optional `--inspect --pdf` flags regenerate per-face analytic inventories,
raw previews, PDF text extractions and rendered drawings. Individual folder names
can be appended. PDF drawings render to `source-notes/<folder>.png` and text goes
to `source-notes/<folder>.txt`. `source-notes/previews/*-canonical.png` show the
final mesh pose. Existing meshes/metadata from other imports are untouched.

The OpenCascade STEP reader preserves declared physical units and normalizes to
millimetres. Face-aware triangulation uses deflection 0.12 mm and angular
deflection 0.25 radians. Reversed face winding is honored. Cleaned degenerate
lines are excluded before PyVista quadric decimation with volume preservation.
Normals use 35-degree feature splitting. Each PLY is reloaded and checked for
finite points, triangular faces and fewer than 20,000 triangles. Input SHA256
values and drawing hashes are in
`component_library/mesh/objective_camera_laser_metadata.json`.

## Coordinate contract

All three origins lie on the optical axis. Local +z is up. Local +x is directed
out of the front: toward the specimen for the objective, toward the incoming
source for the camera, along the emitted beam for the laser. Their bodies lie
behind the optical origin, except for the camera's recessed front glass and the
laser adapter's forward projection, documented below.

For a vendor point `v`, canonical position is `R @ (v - origin)` where the rows
of `R` are local x, local y = z cross x, and local z, in vendor coordinates.

| Output | Vendor origin | Local +x | Local +z |
|---|---|---|---|
| Objective-HP50.ply | (-1.8, 0, 0) | vendor -x | vendor +z |
| CCD-HSC410.ply | (-26.00016886615, 12.52027596167, 170.28045883064) | vendor +z | vendor -x |
| Laser-LBL.ply | (-92.0809526351018, 9.46911216487568, -2.4) | vendor -x | vendor -z |

Canonical analytic CAD bounds, independent of simplification:

| Output | x range | y range | z range | Size x/y/z |
|---|---|---|---|---|
| Objective | [-96, 0] | [-20.149132, 20.149132] | [-20.120449, 20.150000] | 96 / 40.298263 / 40.270449 |
| CCD | [-305.280459, 16.219349] | [-92.020276, 66.979724] | [-99.500169, 51.499831] | 321.499808 / 159 / 151 |
| Laser head + adapter | [-177.5, 32.5] | [-28, 42] | [-35.4, 22.6] | 210 / 70 / 58 |

Use each x/y range as its physical top-view footprint. They are asymmetric
relative to the optical axis; do not recenter the mesh or use half the size as
the optical-origin offset. Metadata records both analytic CAD bounds and final
PLY bounds. Decimation slightly changes the latter: maximum bound differences
from the original tessellation are about 0.00941 mm (objective), 0.05890 mm
(camera), and 0.0000042 mm (laser). Camera quadric decimation initially extended
some foot vertices below the exact planar bottom. As decimation cleanup, only
vertices below local z=-99.50016896615 are restored to that verified foot-bottom
plane. Their x/y coordinates, the optical origin, the complete body pose and
scale remain unchanged. Metadata records the vertex count and maximum correction.
This avoids a false board intersection without translating the camera or changing
the source CAD. All three final mesh seating errors and maximum CAD-bound errors
must remain below 0.1 mm; every dimension must stay positive. Use analytic CAD
dimensions for specifications.

## Objective reference

The eight-solid CAD contains a central radius 9 mm disk (solid 5), spanning
vendor x=-1.8 to -0.2. Face 924 is its front planar surface at x=-1.8, coincident
with the front mechanical plane. This is the chosen external front reference;
it is not a claim about an internal principal plane. The rear mounting end is
at vendor x=94.2. The PDF's 91 mm barrel plus 5 mm threaded extension agrees with
the CAD's 96 mm overall length. The drawing specifies 4 mm working distance and
95 mm parfocal distance; these are separate references and must not be replaced
with the total CAD length. The drawing engraving reads 50X/0.75, infinity/f=200.
The drawn maximum diameter is 40.35 mm; the supplied grooved CAD has an
axis-aligned width of 40.298263 by 40.270449 mm (groove phase matters).

This horizontal body has no stand. Its lowest CAD point is 20.120449 mm below
the optical axis; that is a body-envelope radius in this groove orientation,
not a mounting height. Add the requested stand separately. It must not change
the optical origin or scale this body.

## CCD reference and limits

Only the HSC-410 exterior geometry is reused for a generic CCD function. The
source drawing's product title does not imply pushbroom, spectral or acquisition
capabilities in the application.

Coaxial front cylinders give the optical axis at vendor
x=-26.00016886615, y=12.52027596167. The front optical glass consists of spherical
faces 12036/12037: radius 17.799 mm, sphere center at vendor
(-26.00016886615, 12.52027596167, 152.48145883064). Its front on-axis vertex is
vendor z=170.28045883064, the chosen external input reference. The mechanical
front rim is at vendor z=186.49980754975, so it projects 16.219349 mm ahead of
the reference. The camera window/lens is recessed; positive x geometry is
expected. The sensor plane is undocumented and explicitly `null` in metadata.
Do not treat this external reference as a sensor or effective focal plane.

The external feet are at local z=-99.500169, so exact base-to-axis height is
99.500169 mm. The PDF's 94.50 mm dimension is measured from the enclosure bottom,
which sits 5 mm above the feet. Thus enclosure-to-axis is 94.500169 mm. The
drawing's 321.50 x 159 x 151 overall dimensions agree with the supplied CAD.
The enclosure's main depth is 270 mm; the full footprint includes the lens.

## Laser head/controller separation

The combined STEP contains 73 solids in `TopExp_Explorer(TopAbs_SOLID)` order.
Solids 0-6 are the laser head, aperture hardware and adapter. Solids 7-72 are
the spatially separate controller and are excluded from `Laser-LBL.ply`.
The controller bounds remain recorded in vendor coordinates in metadata.
No placeholder controller body is merged into the ray-emitting component.

The front plate is vendor x=-92.0809526351018. Its radius 1.75 mm output bore
(face 123) has axis vendor y=9.46911216487568, z=-2.4. The front plane on this
axis is the output reference. Local +x is vendor -x. The adapter lies at vendor
z=25..33 and is rotated beneath the head with local +z=vendor -z. Its outer
underside is local z=-35.4, giving the PDF's 35.4 mm base-to-beam height.
The PDF's other 28 mm aperture offset is across the 70 mm adapter width;
canonical lateral limits are y=-28..42, so it is not a centered aperture.

The 210 x 70 x 8 mm adapter projects 32.5 mm in front of the aperture below
the beam. The complete head+adapter is 210 x 70 x 58 mm. The PDF's 142.5 mm
head depth excludes the full 210 mm adapter. Preserve that forward footprint
for placement/clearance. The fixed 473/100mW model designation is an asset
identity only. The application uses a user-set wavelength and does not inherit power; this
geometry import imposes no spectral or output-power assumptions.

## Verification artifacts

The converter writes its reload/hash checks to
`source-notes/objective-camera-laser-validation.json`. Final triangle counts
are 12,000 objective, 18,000 CCD and 12,000 laser head. Raw and canonical previews
were visually checked against all three rendered source drawings. The camera
is upright and horizontal; its front glass lies inside the projecting rim.
The laser preview contains the head and flat adapter only, with no controller.

No physical rescaling is applied. A future optional display scale must remain
separate from physical coordinates and mechanical/optical metadata.
