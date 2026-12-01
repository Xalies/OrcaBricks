# OrcaBricks

OrcaBricks turns the prime tower from a multicolour OrcaSlicer print into stackable bricks, plates, and tiles. The printer’s purge comes first, and OrcaBricks aims to reuse that filament while staying close to the stock tower’s footprint and filament use.

The pieces you get depend on your tower size, layer height, and how much filament the printer flushes when changing colours. Expect mixed colours, some cleanup, and variation in fit and finish from print to print.

## Set up in OrcaSlicer

These steps use OrcaSlicer 2.5.2 with Python plugin support. [OrcaSlicer plugin setup guide](https://www.orcaslicer.com/wiki/plugins/plugins_getting_started)

On Windows and Linux, click the main menu button beside **File** and choose **Plugins**. On macOS, choose **File → Plugins**.

### Install from OrcaCloud

1. Sign in to OrcaCloud. In the **Plugins** window, click **Install plugin** to open Plugin Hub. If the button shows **Install local plugin**, use its arrow to switch to **Install plugin** first.
2. Search Plugin Hub for **OrcaBricks Prime Tower** and click **Subscribe**.
3. Return to **Plugins** in OrcaSlicer. Click **Refresh** if needed, then check **Activate** for **OrcaBricks Prime Tower**. [OrcaCloud plugin guide](https://github.com/OrcaSlicer/OrcaSlicer/wiki/plugins_cloud)

### Install manually

1. Open [OrcaBricks_any.py on GitHub](https://github.com/Xalies/OrcaBricks/blob/main/OrcaBricks_any.py#file-metadata-and-controls) and click **Download raw file** to save the `.py` file.
2. In the **Plugins** window, use the arrow beside the install button to select **Install local plugin**. Click **Install local plugin** to open the file picker, then select the downloaded `.py` file.
3. Check **Activate** for **OrcaBricks Prime Tower** if needed.

### Add OrcaBricks to a Process preset

1. Click **Prepare** at the top of OrcaSlicer. In the left sidebar below **Filament**, select **Global** beside the **Process** heading. Set the three-position switch on that row to **Advanced** (middle) or **Expert** (right).
2. Click **Others**, the rightmost tab below the preset dropdown. Scroll past **Post-processing Scripts** to **Slicing Pipeline Plugin**.
3. Click **Add plugin**, choose **Brick Prime Tower — OrcaBricks Prime Tower**, then click **OK**.
4. Click **Multimaterial** in the same row of tabs and turn on **Prime tower**. Click the disk icon beside the preset name to save the Process preset.

### Change settings

- To change a **Process preset**, open the **Others** tab in the left sidebar on **Prepare**. Scroll to **Plugin Configuration**, just below **Slicing Pipeline Plugin**, and click **Configure…** beside **Capabilities**. Edit the settings, click **Apply to preset**, then save with the disk icon beside the preset name.
- To change **global defaults**, select **OrcaBricks Prime Tower** in the **Plugins** window, then open **Config → Brick Prime Tower**. Edit the settings and click **Save**.

The **Extra filament** slider limits how much more the brick tower can use than the stock prime tower. For a 20 g stock tower, **10%** allows up to 22 g in total, including scaffold and the top piece. **Auto** uses the default planning rules. OrcaBricks keeps the stock tower if the limit rules out the brick layouts it tries.

Turn on **Prefer smaller bricks** to favour more small pieces when layouts cover the same area and to try smaller sizes first when replacing scaffold. You can also choose which sizes and piece types to allow.

### Preview your bricks

Slice a multicolour plate, then **export G-code or send the job to your printer**. When OrcaBricks finishes, click **Show bricks** in the notification to see the piece totals, the contents of each tower level, and the filament difference compared with stock. Use **Last brick preview** in the plugin settings to reopen the level breakdown during the same OrcaSlicer session.

If OrcaBricks skips the conversion or runs into an error, click **Show details** in the notification. The HTML report explains what happened in plain language and suggests what to try when there’s a clear next step. In standalone mode, `--preview` saves either the brick preview or the failure report.

## Bambu Studio and other slicers

OrcaBricks can also run as a standalone Python post-processing script. The [manual settings guide](README-manual-settings.md) covers setup, the separate HTML preview, and how to edit [OrcaBricks-settings.json](OrcaBricks-settings.json) and load it with `--config`.

## Contributing

OrcaBricks is still a work in progress. The source is public, and tweaks and improvements are welcome.
