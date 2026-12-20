# OrcaBricks STEP models

Start with the [2×4 brick](bricks/2x4-brick.step) if you want to check the fit. Each file contains one solid in millimetres, centred on X and Y with the base at Z = 0. The circular faces and rounded stud tips can be selected directly in CAD. STEP does not include a feature history.

## Fit

The 2×4 test print labelled F held both above and below a genuine brick and fitted another printed piece. These models use those dimensions without the test lettering. The other sizes and actual purge tower prints still need physical testing.

| Feature | Dimension |
| --- | ---: |
| Stud spacing | 8.00 mm |
| Stud diameter | 4.98 mm |
| Stud height | 1.70 mm |
| Stud tip radius | 0.20 mm |
| Socket diameter | 5.10 mm |
| Socket depth | 2.30 mm |
| Clearance per side | 0.06 mm |

The STL library and the plugin use the same dimensions. If you have older saved settings, check **Stud diameter** (4.98 mm) and **Stud fit clearance** (0.06 mm per side) under **Fit & support**.

## Library

| Folder | Models | Body height |
| --- | ---: | --- |
| [Bricks](bricks/) | 7 | 9.6 mm |
| [Medium bricks](medium-bricks/) | 7 | 6.4 mm |
| [Plates](plates/) | 8 | 3.2 mm |
| [Tiles](tiles/) | 7 | 3.2 mm |
| [Slopes](slopes/) | 5 | 9.6 mm at the raised studs |
| [Round pieces](round/) | 9 | 3.2, 6.4 or 9.6 mm |
| [Capped spacers](spacers/) | 9 | 1.9 mm including the cap |

The 2×2 round sockets open through the rim. The round 4×4 plate has 12 studs. Slopes rise along Y and have studs only on the raised row. The corner slope has one stud, diagonally across from its low corner.

For a tower mock-up, match the spacer to the lower brick and point its openings down. With a 0.20 mm layer height and a 0.25 mm breakaway gap, place its base 0.292 mm above the flat deck around the studs. Leave 0.25 mm between its cap and the next piece. Actual spacer toolpaths vary with the print.
