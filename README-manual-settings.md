# OrcaBricks manual settings

Use this guide to run OrcaBricks as a standalone post-processing script. You’ll need Python 3.12 or newer, [OrcaBricks_any.py](OrcaBricks_any.py), and the [settings template](OrcaBricks-settings.json). Save the script and JSON file in a folder you can write to.

## Set up in Bambu Studio

1. Click **Prepare**, turn on **Advanced**, and select the **Others** tab in the left settings sidebar. Scroll to **Post-processing scripts**.
2. Paste the command below as a single line. Replace the paths with the full paths on your computer and keep the quotes.
3. Save the Process preset. For the first test, slice a small multicolour model with **Prime tower** enabled.

```text
"C:\Program Files\Python312\python.exe" "C:\OrcaBricks\OrcaBricks_any.py" --config "C:\OrcaBricks\OrcaBricks-settings.json" --preview "C:\OrcaBricks\OrcaBricks-preview.html"
```

To find your Python path, run `py -3 -c "import sys; print(sys.executable)"` on Windows or `python3 -c "import sys; print(sys.executable)"` on macOS or Linux. Use an existing, writable folder for the preview.

Bambu Studio supplies the working G-code path automatically. OrcaBricks updates that file in place when conversion succeeds. With `--preview`, each attempt writes HTML to the specified path. Open it in your browser to see piece totals, tower levels, and the filament difference on success, or the reason the conversion was skipped or failed.

Look for `; BRICKTOWER` in the current export to confirm it contains a brick tower. A skipped or failed conversion keeps the original G-code. The report replaces the previous HTML file at the same path.

## Other slicers and manual runs

For a slicer that supplies a plain G-code path to a post-processing command, use the same command structure. OrcaBricks needs layer and tower markers it recognizes. Verify a test export for each slicer and printer profile you plan to use.

For a manual run, export a plain `.gcode` file. Give its path to the script and use `-o` to write the result to a separate file. This example runs in Windows PowerShell.

```powershell
& "C:\Program Files\Python312\python.exe" "C:\OrcaBricks\OrcaBricks_any.py" "C:\OrcaBricks\test.gcode" -o "C:\OrcaBricks\test-bricks.gcode" --config "C:\OrcaBricks\OrcaBricks-settings.json" --preview "C:\OrcaBricks\OrcaBricks-preview.html"
```

## Change settings

Edit [OrcaBricks-settings.json](OrcaBricks-settings.json) with a text editor and slice again. Use `true` and `false` for switches, numbers without units for measurements, and a quoted string for the comma-separated brick sizes. You can keep just the settings you want to change. OrcaBricks uses its built-in defaults for omitted settings.

This example turns off plates and rotation and sets the breakaway gap to 0.30 mm.

```json
{
  "allow_plates": false,
  "alternate_levels": false,
  "breakaway_gap": 0.30
}
```

For a quick override, add `--set key=value` to the end of the post-processing command. Repeat `--set` for each setting. These values override the JSON file, and the last value wins when a setting is repeated.

```text
--set allow_plates=false --set alternate_levels=false --set breakaway_gap=0.30
```

To limit the tower to specific footprints, use a comma-separated list such as `--set brick_sizes=2x4,2x3,1x1`.

Use `--set extra_filament_percent=10` to allow up to 10% more filament than the stock prime tower. A 20 g stock tower then allows 22 g for the whole brick tower, including scaffold and the top piece. Use `--set extra_filament_percent=auto` or `null` in JSON for Auto. If the planner cannot find a layout within the limit, it keeps the stock tower.

## Settings reference

### Pieces and tower layout

| Setting | Default | What it controls |
|---|---:|---|
| `enabled` | `true` | Run the OrcaBricks conversion |
| `allow_mixed_materials` | `false` | Allow different material types in the same tower |
| `brick_sizes` | `2x4,2x3,2x2,1x4,1x3,1x2,1x1` | Allowed footprints in studs |
| `prefer_smaller_bricks` | `false` | Favour more smaller pieces when layouts cover the same space. Try smaller sizes first when replacing scaffold |
| `allow_medium_bricks` | `true` | Allow 6.4 mm medium bricks |
| `allow_plates` | `true` | Allow plates. Tiles also depend on this setting |
| `allow_tiles` | `true` | Allow smooth tiles on the top level |
| `allow_slopes` | `true` | Allow 45° slopes on the top level |
| `allow_round` | `true` | Allow round pieces on eligible upper levels |
| `alternate_levels` | `true` | Rotate alternate levels by 90° where they fit. Requires a solid spacer cap |
| `finish_top_block` | `true` | Allow extra filament and tower visits to finish the top level |
| `extra_filament_percent` | `null` (Auto) | Maximum whole-tower increase over stock. Set a whole number from `0` to `100`, or leave it on Auto for default planning |

### Breakaway spacers

| Setting | Default | What it controls |
|---|---:|---|
| `solid_spacer_cap` | `true` | Add a solid cap to the breakaway spacer |
| `breakaway_gap` | `0.25` mm | Gap between piece levels |
| `capped_stud_lift` | `0.05` mm | Extra gap below a capped spacer |
| `spacer_stud_relief` | `0.15` mm | Extra clearance around the studs for easier spacer removal |
| `spacer_clearance` | `0.6` mm | Base spacer clearance |
| `spacer_density` | `0.25` | Spacer fill density. `0.25` means 25% |
| `spacer_interface_density` | `0.5` | Density of the first and last spacer layers |

### Studs and sockets

| Setting | Default | What it controls |
|---|---:|---|
| `stud_diameter` | `4.8` mm | Stud diameter |
| `stud_height` | `1.7` mm | Stud height |
| `stud_tip_radius` | `0.2` mm | Rounding at the stud tip |
| `stud_clearance` | `0.09` mm | Fit clearance between studs and sockets |
| `socket_depth` | `2.3` mm | Socket depth |
| `socket_entry_layers` | `2` | Dedicated socket entrance layers on stacked pieces. `0` turns them off |
| `socket_mouth_relief` | `0` mm | Extra clearance at the bottom of the socket |
| `deck_thickness` | `1.0` mm | Thickness of the deck above the socket |

### Fill, speeds, and travel

| Setting | Default | What it controls |
|---|---:|---|
| `scaffold_density` | `0.15` | Fill density in the scaffold around pieces |
| `scaffold_side_clearance` | `0.25` mm | Extra horizontal gap from 0 to 1 mm. Narrow supports may use less to keep a printable strip |
| `scaffold_brick_extra_g` | `0.75` g | Extra filament allowance to replace scaffold with pieces in Auto mode. `0` uses the existing budget |
| `max_hidden_flow` | `1.5` | Flow limit on hidden lines. `1.5` means 150% |
| `line_width` | `0.45` mm | Extrusion line width for the pieces |
| `brick_speed` | `40` mm/s | Normal piece printing speed |
| `first_layer_speed` | `20` mm/s | First-layer printing speed |
| `bridge_speed` | `0` mm/s | Speed cap for bridges, spacer caps, and socket entrances. `0` uses first-layer speed |
| `max_purge_speed` | `150` mm/s | Maximum tower purge speed |
| `travel_speed` | `150` mm/s | Fallback when the sliced file gives no travel speed |
| `z_lift` | `0.6` mm | Nozzle lift above printed pieces |
| `brick_gap` | `1.0` mm | Gap between pieces on the same level |
| `brim_loops` | `3` | Minimum brick brim loops. `0` turns the brick brim off |
| `footprint_grow` | `0` mm | Extra room added to each side of the tower footprint |
