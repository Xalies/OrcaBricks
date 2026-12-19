# OrcaBricks

OrcaBricks turns the prime tower from a multicolour print into stackable bricks, plates, and tiles. It aims to stay close to the stock tower’s size and filament use. The printer’s purge comes first, so the piece mix and fit vary by print, and some cleanup may be needed.

<p align="center">
  <img src="images/dragon-brick-tower.jpg" width="480" alt="A printed dragon beside its brick prime tower, with loose printed bricks in front of them">
  <br>
  <em>A multicolour dragon and the brick tower that printed with it.</em>
</p>

## Install in OrcaSlicer

These steps use OrcaSlicer 2.5.2 with Python plugin support. Open **Plugins** from the menu beside **File** on Windows or Linux, or **File → Plugins** on macOS. Use the arrow beside the install button to switch between the two install options.

* **OrcaCloud.** Sign in to OrcaCloud, click **Install plugin**, and subscribe to **OrcaBricks Prime Tower** in Plugin Hub. Return to **Plugins** and click **Refresh** if needed.
* **Local file.** Save [OrcaBricks\_any.py](OrcaBricks_any.py) using **Download raw file**. Click **Install local plugin** and select the file.

Check **Activate** for **OrcaBricks Prime Tower** in the Plugins window.

## Use it

1. In **Prepare** switch to **Advanced** or **Expert**.
2. In **Others** scroll to **Slicing Pipeline Plugin** and click **Add plugin**. Choose **Brick Prime Tower — OrcaBricks Prime Tower** and click **OK**.
3. In **Multimaterial** enable **Prime tower**.
4. Slice a multicolour print, then **export G-code** or **send it to the printer**. Click **Show bricks** to preview the pieces or **Show details** to see why a conversion was skipped or failed.

**Last brick preview** in the plugin settings reopens the latest successful preview during the same OrcaSlicer session.

## Settings

* **This preset.** In **Others → Plugin Configuration**, click **Configure…** beside **Capabilities**. Click **Apply to preset**, then save the preset.
* **Defaults.** In **Plugins**, select **OrcaBricks Prime Tower**, open **Config → Brick Prime Tower**, and click **Save defaults** after editing.

To reset OrcaBricks, click **Restore defaults** in **Plugins → Config**. OrcaSlicer asks for confirmation, then saves the built-in values for all four tabs. To make one preset follow your global settings again, click **Use global defaults** in that preset’s plugin settings, confirm and save the preset.

Use **Extra tower filament** in **Tower** to cap how much extra filament the whole tower can use within its allowed footprint, or leave it on **Auto**. Turn on **Prefer smaller bricks** if you’d like more small pieces, in a mix of sizes. Hover over a setting or tab to its control for help.

## Manual setup for OrcaSlicer forks and other slicers

Use this setup in **Snapmaker Orca** and other OrcaSlicer forks, as well as **Bambu Studio**. It works with slicers that can pass G-code with a supported prime tower to a post-processing script.

1. Install [Python 3.12 or newer](https://www.python.org/downloads/). Save [OrcaBricks_any.py](https://raw.githubusercontent.com/Xalies/OrcaBricks/refs/heads/main/OrcaBricks_any.py) and the [default OrcaBricks-settings.json](https://raw.githubusercontent.com/Xalies/OrcaBricks/refs/heads/main/OrcaBricks-settings.json) in the same folder.
2. On Windows, save [OrcaBricks-Configuration.cmd](OrcaBricks-Configuration.cmd) in that folder and double-click it. It opens your browser with `OrcaBricks-settings.json` loaded. Click **Save changes** to update the file in place. On macOS or Linux, run `python3 OrcaBricks_any.py --edit-config` from the script folder.
3. In **Prepare**, turn on **Advanced**, open **Others**, and scroll down to **Post-processing scripts**. The field may be in a different place in other slicers.
4. Paste the Windows example below as one line, replacing the paths with your own and keeping the quotes. The slicer supplies the G-code path automatically.

   ~~~text
   "C:\Program Files\Python312\python.exe" "C:\OrcaBricks\OrcaBricks_any.py" --config "C:\OrcaBricks\OrcaBricks-settings.json" --preview "C:\OrcaBricks\OrcaBricks-preview.html"
   ~~~

5. Slice your multicolour plate, then print or export the G-code. Open `OrcaBricks-preview.html` to see the pieces or why conversion was skipped or failed. Some slicers keep showing the stock tower in their built-in preview.

Keep the launcher window open while editing. If you use a custom JSON path, launch the editor with `--edit-config --config "path/to/settings.json"`.

For direct browser editing, open [OrcaBricks-config.html](OrcaBricks-config.html) in Chrome or Edge and use **Open JSON** to select a settings file.

## Piece reference

The [reference library and tower assembly guide](reference-pieces/) cover 42 pieces and nine capped spacers. Download the [STLs for printing](reference-pieces/OrcaBricks-reference-pieces.zip) or [STEP models for CAD](reference-pieces/OrcaBricks-reference-step.zip). Both use the plugin defaults of 4.98 mm studs and 5.10 mm sockets.

OrcaBricks is a work in progress. Contributions are welcome.

---

## Detailed guide

### How OrcaBricks plans a tower

OrcaBricks uses the stock prime tower’s footprint and the amount of filament the printer needs to purge on each print layer. It looks for a stack of pieces that fits both. A brick level spans multiple print layers, so one layer with a large purge can affect which pieces fit that whole level.

OrcaBricks tries to get usable pieces out of the filament the stock tower already uses. The brick body is filled only as much as the purge needs, so it can have a lighter grid inside its solid walls and top. Layer heights inside a brick also change a little to make room for a large purge. Stud and socket sizes, spacing and the target brick heights stay the same. Extra filament lets more levels become bricks instead of scaffold.

After each colour change, OrcaBricks keeps the slicer’s nozzle wipe when there is one. It also moves the spot where the nozzle refills, so blobs are less likely to build up in one place.

If the bricks still don’t fit, OrcaBricks grows the tower just enough to make room, up to 1 mm on each side. It leaves at least 1 mm to the model and stays on the bed, and the summary says how much it grew. **Grow tower footprint** counts toward that 1 mm, so setting it to 1 or more turns automatic growth off.

Levels alternate direction so the gaps between pieces don’t line up through the tower. Scaffold follows the same pattern. If a piece can’t turn inside the tower, OrcaBricks picks other sizes that run across the gap.

The planner can use scaffold to support wider pieces above or try a taller stack when several thin plates would create more waste. The tower size, print layer height, and purge amounts affect the result. Pieces can have mixed colours and may need cleanup before they fit together.

### Setup and saved settings

Installing and activating the plugin makes **Brick Prime Tower** available to add to a Process preset. If you can’t see **Slicing Pipeline Plugin**, check that **Global** is selected and the mode switch is on **Advanced** or **Expert**. In **Others**, the section is just below **Post-processing Scripts**.

**Apply to preset** applies your changes to the current preset in OrcaSlicer. Save that preset with its disk icon to keep the changes after you close OrcaSlicer. To change the plugin’s global defaults, use **Config → Brick Prime Tower** in the **Plugins** window and click **Save defaults**.

### What the settings do

| Setting | JSON key | What it does |
| --- | --- | --- |
| **Extra tower filament** | `extra_filament_percent` | Caps the whole tower’s filament at 0–100% above stock. A **10%** limit allows up to 22 g for a 20 g stock tower. With **Finish the top block** on, filament after the final purge layer is counted separately. Use `null` in JSON or `auto` with `--set` for **Auto**. |
| **Prefer smaller bricks** | `prefer_smaller_bricks` | Favours smaller pieces in a mix of the sizes you enable, so one size doesn’t fill the tower. Each level still has to fit its purge, support, and filament limits. |
| **Piece sizes** | `brick_sizes` | Choose sizes in studs, for example `"2x4,2x3,1x1"`. |
| **Plate** | `allow_plates` | Allows 3.2 mm plates. Tiles also require this setting. |
| **Round** | `allow_round` | Turns up to about half of the 2×2 and 1×1 bricks into rounds on levels between the bottom and top ones. Scaffold fills the corners so a square brick can still sit above. Towers made only of larger bricks stay square. Near the top, a whole level can also become matching rounds. |
| **4×4 plate** and **Round 4×4 plate** | `allow_4x4_plates`, `allow_round_4x4_plates` | Allows either optional wide top plate. Find both under **Pieces → Top-level plates**. They require **Plate**. |
| **Finish the top block** | `finish_top_block` | Allows extra tower visits to finish the top piece when the print has suitable later layers, even at **0% Extra tower filament**. When purge continues to the model's last layer, the remaining tower layers print on their own after the model finishes. The tower through the final purge layer still has to fit the cap. |
| **Alternate the direction of each level** | `alternate_levels` | Lays pieces and scaffold across the gaps in the level below, like brickwork, so the tower doesn’t stand as separate columns. Levels stay lined up when the limits or tower shape leave no room to cross them. |
| **Allow mixed materials** | `allow_mixed_materials` | Allows a tower with different filament types. OrcaBricks normally keeps the stock tower when it detects different types that may not bond, such as PLA and PETG. |
| **Tower Z offset (mm)** | `tower_z_offset` | Under **Print & travel → First layer**, adds a vertical adjustment to the brick tower on top of the slicer’s Z offset. Defaults to `0`. Use `-0.05` or pass `--set tower_z_offset=-0.05` to move the tower 0.05 mm closer to the bed. |

Medium bricks are 6.4 mm tall before the studs. Tiles and slopes are top-level pieces.

**Fit & support** groups the breakaway spacer, studs and sockets, and scaffold settings. Each spacer has a solid cap to support the next piece. **Gap on top of bricks** keeps the spacer from gripping the studs. **Gap under bricks** sets the flat side of the next brick, which snaps off more easily and can be tighter. It also applies under scaffold, so every level snaps off by hand. **Print & travel** covers the first layer, extrusion, nozzle lift and tower footprint. The standalone editor uses the same tabs. Find the matching keys and defaults in [OrcaBricks-settings.json](OrcaBricks-settings.json).

The wide plates fit on the top level of towers about 32 mm wide and deep or larger. The round plate has 12 studs with the corners left out. OrcaBricks tries the normal layout if the larger plate can't fit the purge, support, or filament budget.

### Read the preview or a failure report

**Show bricks** opens a preview with piece totals, a breakdown by tower level, and the filament difference from the stock tower. The preview becomes available after you export G-code or send the print, when OrcaBricks runs.

If OrcaBricks skips the conversion or runs into an error, it keeps the original G-code. Open **Show details** for a plain-language report and any suggested next step. Expand **Technical details** for measurements or error messages when available.

| Report message | What to try |
| --- | --- |
| **Prime tower missing** | Enable **Prime tower** in your slicer and slice the multicolour print again. |
| **Prime tower is too small** | Enable a smaller brick size or use a wider prime tower. |
| **The prime tower needs more room** | Try a larger prime tower so the bricks can handle the purge on the busiest layer. **Show details** says why growing the tower by up to 1 mm per side didn’t help. |
| **The prime tower skips layers** | Set the prime tower to print on every layer. If your slicer has **No sparse layers** enabled, turn it off. |
| **Extra tower filament limit is too low** | Raise **Extra tower filament** or set it to **Auto**. |

### Run on an exported G-code file

To find your Python path, run `py -3 -c "import sys; print(sys.executable)"` on Windows or `python3 -c "import sys; print(sys.executable)"` on macOS or Linux. Append `--set allow_plates=false --set extra_filament_percent=10` to override individual settings for that run.

You can also run the script yourself on a plain `.gcode` export. From the folder containing the script and settings file, run the command below with your G-code filename.

```text
python OrcaBricks_any.py input.gcode -o output.gcode --config OrcaBricks-settings.json --preview OrcaBricks-preview.html
```

`-o` writes a separate G-code file on success. `--preview` saves either the brick preview or the failure report, so the HTML reflects the latest attempt.

### Update the standalone settings page

When changing the shared settings form or its defaults, regenerate the downloadable HTML from the repository root.

```text
python -c "from pathlib import Path; from OrcaBricks_any import render_config_page; Path('OrcaBricks-config.html').write_text(render_config_page(standalone=True), encoding='utf-8')"
```

### Make a GitHub release

Set the same version in the plugin metadata and `PLUGIN_VERSION` in `OrcaBricks_any.py`. With the workflow on the default branch, go to **Actions → Release OrcaBricks → Run workflow**. It builds `OrcaBricks-<version>.zip` and publishes it under the script version as the tag. For example, `0.7.1` publishes `OrcaBricks-0.7.1.zip` under tag `0.7.1`.

Run `python build_release.py` to build the same ZIP locally in `dist/`.

## License

OrcaBricks is released under the [MIT License](LICENSE).
