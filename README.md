# OrcaBricks

OrcaBricks turns the prime tower from a multicolour print into stackable bricks, plates, tiles, and slopes. It aims to stay close to the stock tower’s size and filament use. The printer’s purge comes first, so the piece mix and fit vary by print, and some cleanup may be needed.

<p align="center">
  <img src="images/dragon-brick-tower.jpg" width="480" alt="A printed dragon beside its brick prime tower, with loose printed bricks in front of them">
  <br>
  <em>A multicolour dragon and the brick tower that printed with it.</em>
</p>

## Manual setup for OrcaSlicer forks and other slicers

Use this setup in ***Snapmaker Orca** and other OrcaSlicer forks, as well as **Bambu Studio**. It works with slicers that can pass G-code with a supported prime tower to a post-processing script.

1. **Download the files.** Get `OrcaBricks-<version>.zip` from the [latest release](https://github.com/Xalies/OrcaBricks/releases/latest). Extract the whole ZIP into a folder you can write to, such as `C:\OrcaBricks`, and keep the files together.
2. **Install Python.** You need [Python 3.12 or newer](https://www.python.org/downloads/).
3. **Find your Python path.** Run the line for your system in a terminal and copy the path it prints.

   * Windows: `py -3 -c "import sys; print(sys.executable)"`
   * macOS or Linux: `python3 -c "import sys; print(sys.executable)"`

4. **Edit the command.** Turn on **Advanced**. In the **Others** tab, scroll down to **Post-processing scripts** and paste this (for Windows). Keep the quotes, but replace the first path with the Python path from step 3 and the others with the folder you extracted the ZIP to.

   ```text
   "C:\Users\you\AppData\Local\Programs\Python\Python312\python.exe" "C:\OrcaBricks\OrcaBricks_any.py" --config "C:\OrcaBricks\OrcaBricks-settings.json" --preview "C:\OrcaBricks\OrcaBricks-preview.html"
   ```

5. Turn on **Prime tower** and slice your multicolour plate, then print or export the G-code. Open `OrcaBricks-preview.html` to see the pieces or why conversion was skipped or failed. Some slicers keep showing the stock tower in their built-in preview.

   If the slicer says the post-processing script does not exist, the Python path is wrong. Check it against step 3.

To edit the config, open `OrcaBricks-config.html` in your browser and use **Open JSON** to select a settings file. On Windows you can also just open `OrcaBricks-Configuration.cmd`.

*Please note theres a bug in Snapmaker Orca that skips post processing scripts when trying to print directly, it works when exporting only 

## Install in OrcaSlicer

These steps use OrcaSlicer 2.5.2 with Python plugin support. Open **Plugins** from the menu beside **File** on Windows or Linux, or **File → Plugins** on macOS. Use the arrow beside the install button to switch between the two install options.

* **OrcaCloud.** Sign in to OrcaCloud, click **Install plugin**, and subscribe to **OrcaBricks Prime Tower** in Plugin Hub. Return to **Plugins** and click **Refresh** if needed.
* **Local file.** Save [OrcaBricks\_any.py](OrcaBricks_any.py) using **Download raw file**. Click **Install local plugin** and select the file.

Check **Activate** for **OrcaBricks Prime Tower** in the Plugins window, then set up your print.

1. In **Prepare** switch to **Advanced** or **Expert**.
2. In **Others** scroll to **Slicing Pipeline Plugin** and click **Add plugin**. Choose **Brick Prime Tower — OrcaBricks Prime Tower** and click **OK**. If you can’t see it, check that **Global** is selected.
3. In **Multimaterial** enable **Prime tower**.
4. Slice a multicolour print, then **export G-code** or **send it to the printer**. Click **Show bricks** to preview the pieces or **Show details** to see why a conversion was skipped or failed.

To change settings for one preset, go to **Others → Plugin Configuration** and click **Configure…** beside **Capabilities**. Click **Apply to preset**, then save the preset. To change them for every preset, select **OrcaBricks Prime Tower** in **Plugins**, open **Config → Brick Prime Tower**, and click **Save defaults**.

## Settings worth knowing

The defaults are a good place to start. Hover over any setting for help.

| Setting | What it does |
| --- | --- |
| **Extra tower filament** | How much more filament the tower can use than the stock one. Set it to **0%** to stay within the stock amount. More filament can turn more of the tower into bricks. |
| **Prefer smaller bricks** | Makes more small pieces, in a mix of sizes. |
| **Same-size limit** | Stops one size from taking over the tower. At the default `50%`, it aims for no more than half the pieces being the same size, such as 2x4. Set it to `100%` to turn it off. |
| **Finish the top block** | Uses a little extra filament to complete the top pieces. This doesn’t count toward the limit above. |
| **Piece types** and **Piece sizes** | Choose which pieces the tower can use. **45° corner slope** tops a 4×4 stud tower with four 2×2 corners when the last colour changes leave enough room. |
| **Stud fit clearance** | Raise it a little if the sockets are too tight on other bricks. |
| **Gap on top of bricks** and **Gap under bricks** | A larger gap makes the levels easier to snap apart. A smaller one holds the tower together better. |
| **Tower Z offset** | Prints the tower slightly closer to the bed so it sticks better. The default is `-0.05`, and it’s reduced on first layers thinner than 0.2 mm. Set it to `0` if the bottom bricks look squashed. |

## If the tower isn’t converted

OrcaBricks keeps your original G-code if it can’t make bricks, so the print still works as normal. The preview or **Show details** tells you why.

| Message | What to try |
| --- | --- |
| **Prime tower missing** | Enable **Prime tower** in your slicer and slice the multicolour print again. |
| **Prime tower is too small** | Enable a smaller brick size or use a wider prime tower. |
| **The prime tower needs more room** | Use a larger prime tower. |
| **The prime tower skips layers** | Turn off **No sparse layers** in your slicer so the tower prints on every layer. |
| **Extra tower filament limit is too low** | Raise **Extra tower filament** or set it to **Auto**. |

## Print the pieces on their own

You can also download the pieces as [STLs for printing](reference-pieces/OrcaBricks-reference-pieces.zip) or [STEP models for CAD](reference-pieces/OrcaBricks-reference-step.zip). They’re the same sizes the plugin makes by default, so one 2×4 is a quick way to check the fit on your printer. See the [piece list](reference-pieces/) for all 43.

OrcaBricks is a work in progress. Contributions are welcome.

## License

OrcaBricks is released under the [MIT License](LICENSE).
