# OrcaBricks

OrcaBricks turns the prime tower from a multicolour OrcaSlicer print into stackable building bricks, plates, and tiles. It aims to stay close to the stock tower’s footprint and filament use while keeping the purge tower’s job first.

The pieces you get depend on your tower size, layer height, and flush volumes. You can switch off individual piece types in the settings. Expect mixed colours, some cleanup, and variation in fit and finish. Options like finishing the top block can use extra filament. So far, all my 0.6.8 tests have passed.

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

### Preview your bricks

Slice a multicolour plate, then **export G-code or send the job to your printer**. When OrcaBricks finishes, click **Show bricks** in the notification to see the piece totals, the contents of each tower level, and the filament difference compared with stock. Use **Last brick preview** in the plugin settings to reopen the level breakdown during the same OrcaSlicer session.

## Bambu Studio and other slicers

OrcaBricks can also run as a standalone Python post-processing script. The [manual settings guide](README-manual-settings.md) covers setup, the separate HTML preview, and how to edit [OrcaBricks-settings.json](OrcaBricks-settings.json) and load it with `--config`.

## Contributing

OrcaBricks is still a work in progress. The source is public, and tweaks and improvements are welcome.
