# OrcaBricks

OrcaBricks turns the prime tower from a multicolour print into stackable bricks, plates, and tiles. It aims to stay close to the stock tower’s size and filament use. The printer’s purge comes first, so the piece mix and fit vary by print, and some cleanup may be needed.

## Install in OrcaSlicer

These steps use OrcaSlicer 2.5.2 with Python plugin support. Open **Plugins** from the menu beside **File** on Windows or Linux, or **File → Plugins** on macOS. Use the arrow beside the install button to switch between the two install options.

* **OrcaCloud.** Sign in to OrcaCloud, click **Install plugin**, and subscribe to **OrcaBricks Prime Tower** in Plugin Hub. Return to **Plugins** and click **Refresh** if needed.
* **Local file.** Save [OrcaBricks\_any.py](OrcaBricks_any.py) using **Download raw file**. Click **Install local plugin** and select the file.

Check **Activate** for **OrcaBricks Prime Tower** in the Plugins window.

## Use it

1. In **Prepare**, select **Global** beside **Process** in the left sidebar and switch to **Advanced** or **Expert**.
2. In **Others**, scroll to **Slicing Pipeline Plugin** and click **Add plugin**. Choose **Brick Prime Tower — OrcaBricks Prime Tower** and click **OK**.
3. In **Multimaterial**, enable **Prime tower**. Save the preset using the disk icon beside its name.
4. Slice a multicolour print, then **export G-code** or **send it to the printer**. Click **Show bricks** to preview the pieces or **Show details** to see why a conversion was skipped or failed.

**Last brick preview** in the plugin settings reopens the latest successful preview during the same OrcaSlicer session.

## Settings

* **This preset.** In **Others → Plugin Configuration**, click **Configure…** beside **Capabilities**. Click **Apply to preset**, then save the preset.
* **Defaults.** In **Plugins**, select **OrcaBricks Prime Tower**, open **Config → Brick Prime Tower**, and click **Save** after editing.

Use **Extra filament** to cap filament above the stock tower or leave it on **Auto**. Turn on **Prefer smaller bricks** if you’d like more small pieces where they fit.

## Bambu Studio and other slicers

See the [standalone setup and settings guide](README-others.md).

OrcaBricks is a work in progress. Contributions are welcome.

---

## Detailed guide

### How OrcaBricks plans a tower

OrcaBricks uses the stock prime tower’s footprint and the amount of filament the printer needs to purge on each print layer. It looks for a stack of pieces that fits both. A brick level spans multiple print layers, so one layer with a large purge can affect which pieces fit that whole level.

The planner can use scaffold to support wider pieces above or try a taller stack when several thin plates would create more waste. The tower size, print layer height, and purge amounts affect the result. Pieces can have mixed colours and may need cleanup before they fit together.

### Setup and saved settings

Installing and activating the plugin makes **Brick Prime Tower** available to add to a Process preset. If you can’t see **Slicing Pipeline Plugin**, check that **Global** is selected and the mode switch is on **Advanced** or **Expert**. In **Others**, the section is just below **Post-processing Scripts**.

**Apply to preset** applies your changes to the current preset in OrcaSlicer. Save that preset with its disk icon to keep the changes after you close OrcaSlicer. To change the plugin’s global defaults instead, use **Config → Brick Prime Tower** in the **Plugins** window and click **Save**.

### What the settings do

| Setting | What it does |
| --- | --- |
| **Extra filament** | Limits the whole tower, including scaffold and finishing the top. If the stock tower uses 20 g, **10%** allows up to 22 g. **Auto** uses the default planning rules. |
| **Prefer smaller bricks** | Favours more small pieces when layouts cover the same area and tries smaller sizes first in scaffold space. The planner can try larger pieces if needed to fit the print limits. |
| **Piece types and sizes** | Choose which sizes to allow. Medium bricks are 6.4 mm tall and plates are 3.2 mm tall, before the studs. Tiles and slopes are top-level pieces. Tiles require plates to be enabled. |
| **Finish the top block** | Allows extra tower visits to finish the top piece when the print has suitable later layers and the filament limit permits it. |
| **Rotate alternate brick levels by 90°** | Turns levels where the layout allows it. This requires a solid spacer cap and can add scaffold. |
| **Allow mixed materials** | Allows a tower with different filament types. OrcaBricks normally keeps the stock tower when it detects different types that may not bond, such as PLA and PETG. |

The **Breakaway** section controls the gap between pieces and the spacer around the studs. **Studs and sockets** controls fit. **Fill and support** covers scaffold and hidden-line flow, and **Print and travel** covers speeds and nozzle lift. Standalone users can find the matching keys and defaults in [OrcaBricks-settings.json](OrcaBricks-settings.json).

### Read the preview or a failure report

**Show bricks** opens a preview with piece totals, a breakdown by tower level, and the filament difference from the stock tower. The preview becomes available after you export G-code or send the print, when OrcaBricks runs.

If OrcaBricks skips the conversion or runs into an error, it keeps the original G-code. Open **Show details** for a plain-language report and any suggested next step. Expand **Technical details** for measurements or error messages when available.

| Report message | What to try |
| --- | --- |
| **Prime tower missing** | Enable **Prime tower** in your slicer and slice the multicolour print again. |
| **Prime tower is too small** | Enable a smaller brick size or use a wider prime tower. |
| **The prime tower needs more room** | Try a larger prime tower so the bricks can handle the purge on the busiest layer. |
| **The prime tower skips layers** | Set the prime tower to print on every layer. If your slicer has **No sparse layers** enabled, turn it off. |
| **Extra filament limit is too low** | Raise **Extra filament** or set it to **Auto**. |

### Run on an exported G-code file

For Bambu Studio setup, see [OrcaBricks outside OrcaSlicer](README-others.md). You can also run the script yourself on a plain `.gcode` export using Python 3.12 or newer. From the folder containing the script and settings file, run the command below with your G-code filename.

```text
python OrcaBricks_any.py input.gcode -o output.gcode --config OrcaBricks-settings.json --preview OrcaBricks-preview.html
```

`-o` writes a separate G-code file on success. `--preview` saves either the brick preview or the failure report, so the HTML reflects the latest attempt.
