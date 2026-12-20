# OrcaBricks piece reference

Download [STLs for printing](OrcaBricks-reference-pieces.zip) or [STEP solids for CAD](OrcaBricks-reference-step.zip). Both sets contain 43 pieces and nine capped spacers. Each model uses millimetres, is centred in XY, and starts at Z = 0.

The [2×4 STL](bricks/2x4-brick.stl) and [2×4 STEP](step/bricks/2x4-brick.step) use the fit tested on printed sample F, without the lettering.

## STL folders

| Folder | Pieces | Body height |
| --- | --- | --- |
| [Bricks](bricks/) | 7 standard sizes | 9.6 mm |
| [Medium bricks](medium-bricks/) | 7 standard sizes | 6.4 mm |
| [Plates](plates/) | 7 standard sizes plus the square 4×4 | 3.2 mm |
| [Tiles](tiles/) | 7 standard sizes with smooth tops | 3.2 mm |
| [Slopes](slopes/) | 45° slopes in 1×2, 2×2, 2×3, and 2×4, plus a 2×2 corner slope | 9.6 mm at the raised studs |
| [Round](round/) | 1×1 and 2×2 bricks, medium bricks, plates, and tiles, plus the round 4×4 plate | 3.2, 6.4, or 9.6 mm |
| [Capped spacers](spacers/) | 7 standard sizes plus 1×1 and 2×2 rounds | 1.90 mm total |

The seven standard sizes are 1×1, 1×2, 1×3, 1×4, 2×2, 2×3, and 2×4. Studs add 1.7 mm to the listed body heights. The square 4×4 has 16 studs and the round 4×4 has 12.

The models use **4.98 mm studs** and **5.10 mm sockets** with 8 mm spacing and 2.3 mm socket depth. The 2×2 round sockets open into the rim. Pieces made from a prime tower can vary with layer height, filament, and purge needs.

The plugin uses the same dimensions by default. If you have older saved settings, check **Stud diameter** (4.98 mm) and **Stud fit clearance** (0.06 mm per side) under **Fit & support**.

## Arrange a tower

Choose a spacer that matches the **lower** piece. Align their XY centres and turn the spacer with the lower piece. The spacer's openings face down around the studs, and its solid cap faces the next piece.

These placement offsets use the default **0.25 mm breakaway gap** at a reference **0.20 mm layer height**. The spacer starts **0.292 mm above the lower piece's deck**. Its 1.70 mm grid and 0.20 mm cap leave a 0.25 mm gap above the cap.

| Lower piece | Spacer base Z | Next piece base Z |
| --- | --- | --- |
| Brick | 9.892 mm | 12.042 mm |
| Medium brick | 6.692 mm | 8.842 mm |
| Plate | 3.492 mm | 5.642 mm |

The table assumes the lower piece starts at Z = 0. For each additional level, add the offsets to that level's base Z. Tiles, slopes, and 4×4 plates go at the top.

The spacer models use a simplified grid and continuous cap. Use the assembly to plan a tower. OrcaBricks generates its own purge paths and places the joints on the available print layers. To print a spacer on its own, put its flat cap on the bed.

## Rebuild the reference files

Run [build_step.py](build_step.py) with FreeCAD’s bundled Python from the repository root. The script uses the plugin defaults, reopens each STEP solid to create its STL, checks both formats and rebuilds both ZIPs. FreeCAD is only needed to rebuild the library.

```powershell
& "C:\Program Files\FreeCAD 1.1\bin\python.exe" reference-pieces/build_step.py
```
