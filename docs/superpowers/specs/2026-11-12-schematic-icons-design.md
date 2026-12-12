# Four Optical Component Schematic Icons Design

## Intent

Replace the four text-box placeholders in the schematic palette with the user-approved compact symbols while preserving all component behavior, physical parameters, 2D layout drawings, and 3D models.

## Approved symbols

- Variable attenuator: square plate split into four horizontal bands from black to very light gray.
- Diffraction grating: stepped prism with a vertical right edge and horizontal base; purple light enters from the left and reflects toward the upper left.
- Spectrometer: rounded instrument box with a blue spectrum curve and a purple input line.
- Optical filter: slim light-blue plate with purple input on the left and green output on the right.

The reflective and transmissive grating types share one schematic symbol. All filter modes share one schematic symbol. Symbols are drawn with `QPainter` in the current schematic style rather than loaded from image files.

## Constraints

Only `optolayout/schematic.py` and a focused rendering test change. The existing data model, connections, device parameters, layout symbols, and CAD models remain unchanged.

## Approaches

The chosen approach is native `QPainter` line art, matching all existing schematic symbols and scaling cleanly in the palette. SVG assets were considered but would add a second rendering path and asset packaging for four small symbols. Raster images were rejected because they scale less cleanly.
