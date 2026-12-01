# OrcaBricks outside OrcaSlicer

Install [Python 3.12 or newer](https://www.python.org/downloads/) and save [OrcaBricks_any.py](OrcaBricks_any.py) and [OrcaBricks-settings.json](OrcaBricks-settings.json) into a folder.

## Set up in Bambu Studio

1. In the **Prepare** tab, turn on **Advanced** and open **Others → Post-processing scripts** in the left settings sidebar.
2. Paste the command below on one line. Replace the paths with your own and keep the quotes.
3. Enable **Prime tower** and save your Process preset. Slice a multicolour print and export the G-code.

```text
"C:\Program Files\Python312\python.exe" "C:\OrcaBricks\OrcaBricks_any.py" --config "C:\OrcaBricks\OrcaBricks-settings.json" --preview "C:\OrcaBricks\OrcaBricks-preview.html"
```

To find the full Python path, run `py -3 -c "import sys; print(sys.executable)"` on Windows or `python3 -c "import sys; print(sys.executable)"` on macOS or Linux.

Bambu Studio supplies the G-code path. Open the HTML file written by `--preview` to see the pieces, or the reason OrcaBricks kept the original G-code.

## Change settings

Edit the [settings JSON](OrcaBricks-settings.json) and load it with `--config`. The file lists all the defaults. You can also ddd `--set key=value` override any setting in the config for a individual run.

```text
--set allow_plates=false --set extra_filament_percent=10
```

| Setting | What it does |
|---|---|
| `brick_sizes` | Choose sizes in studs. Example JSON value `"2x4,2x3,1x1"` |
| `prefer_smaller_bricks` | Set to `true` to favour smaller pieces where they fit |
| `allow_plates` | Set to `false` to turn off plates and tiles |
| `extra_filament_percent` | Cap the extra filament at 0–100% above the stock tower. A limit of `10` allows up to 22 g for a 20 g stock tower. Use `null` in JSON or `auto` with `--set` for Auto |
| `finish_top_block` | Allow extra filament and tower visits to finish the top level |
