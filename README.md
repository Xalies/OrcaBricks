# OrcaBricks

OrcaBricks turns the prime tower from a multicolour OrcaSlicer print into stackable building bricks, plates, and tiles. It aims to stay close to the stock tower’s footprint and filament use while keeping the purge tower’s job first.

The pieces you get depend on your tower size, layer height, and flush volumes. You can switch off individual piece types in the settings. Expect mixed colours, some cleanup, and variation in fit and finish. Options like finishing the top block can use extra filament. So far, all my 0.6.8 tests have passed.

## Set up in OrcaSlicer

These steps use OrcaSlicer 2.5.2 with Python plugin support. [OrcaSlicer plugin setup guide](https://www.orcaslicer.com/wiki/plugins/plugins_getting_started)

1. Open **File → Plugins** and look for **OrcaBricks Prime Tower** in the plugin browser. To install the file from this repository, use the arrow beside **Install plugin**, choose **Install local plugin**, and select [OrcaBricks_any.py](OrcaBricks_any.py).
2. Turn on **Activate** for **OrcaBricks Prime Tower**.
3. In **Prepare**, turn on **Advanced**. Go to **Process → Others → Slicing Pipeline Plugin**, click **Add plugin**, and select **Brick Prime Tower**.
4. Enable **Prime tower** under **Process → Multimaterial** and save the Process preset.

### Change settings

- To change a **Process preset**, go to **Process → Others → Plugin Configuration → Capabilities → Configure…**. Edit the settings, click **Apply to preset**, then save the Process preset.
- To change **global defaults**, go to **File → Plugins**, select **OrcaBricks Prime Tower**, then open **Config → Brick Prime Tower**. Edit the settings and click **Save**.

### Preview your bricks

Slice a multicolour plate, then **export G-code or send the job to your printer**. When OrcaBricks finishes, click **Show bricks** in the notification to see the piece totals, the contents of each tower level, and the filament difference compared with stock. Use **Last brick preview** in the plugin settings to reopen the level breakdown during the same OrcaSlicer session.

## Bambu Studio and other slicers

OrcaBricks can also run as a standalone Python post-processing script. The [manual settings guide](README-manual-settings.md) covers setup, the separate HTML preview, and how to edit [OrcaBricks-settings.json](OrcaBricks-settings.json) and load it with `--config`.

## Contributing

OrcaBricks is still a work in progress. The source is public, and tweaks and improvements are welcome.
