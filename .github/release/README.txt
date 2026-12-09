OrcaBricks for other slicers
============================

Use this package with Bambu Studio, Snapmaker Orca, and other slicers that
can pass G-code with a supported prime tower to a post-processing script.
OrcaBricks turns part of that tower into stackable pieces. The pieces you
get depend on the tower size and how much filament is purged on each layer.

Set up the post-processing script
---------------------------------

1. Extract the whole ZIP into a folder you can write to. Keep the files
   together. Install Python 3.12 or newer if needed.
   https://www.python.org/downloads/

2. In Bambu Studio or an OrcaSlicer fork, open Prepare, turn on Advanced,
   then look under Others for Post-processing scripts. In another slicer,
   look for the equivalent field and check how it passes the G-code path.

3. Paste one command below as a single line. Replace the example paths with
   your own and keep the quotes. The slicer adds the G-code path.

   Windows
   "C:\Program Files\Python312\python.exe" "C:\OrcaBricks\OrcaBricks_any.py" --config "C:\OrcaBricks\OrcaBricks-settings.json" --preview "C:\OrcaBricks\OrcaBricks-preview.html"

   macOS or Linux
   "/usr/local/bin/python3" "/home/alex/OrcaBricks/OrcaBricks_any.py" --config "/home/alex/OrcaBricks/OrcaBricks-settings.json" --preview "/home/alex/OrcaBricks/OrcaBricks-preview.html"

   To find the Python path on Windows, run this in a terminal.
   py -3 -c "import sys; print(sys.executable)"

   On macOS or Linux, run this in a terminal.
   python3 -c "import sys; print(sys.executable)"

4. Enable Prime tower, slice a multicolour print, then export the sliced
   file. In Bambu Studio, use Export plate sliced file. You can save your
   print preset to keep the command for next time.

Change settings
---------------

On Windows, double-click OrcaBricks-Configuration.cmd. It opens your
browser with OrcaBricks-settings.json loaded. Keep the launcher window open
while editing and click Save changes to update the file.

You can also open OrcaBricks-config.html in Chrome or Edge. Click Open JSON,
choose OrcaBricks-settings.json, then make your edits and click Save changes.
Allow file access if asked. A text editor also works for editing the JSON.
The slicer reads that file on the next run through --config.

View the result
---------------

Open OrcaBricks-preview.html after the script runs. It shows the pieces it
planned or explains why it kept the original tower. The report stays in the
path given by --preview and reflects the latest run. Your slicer's own
preview may still show the stock tower.

Project source and issues
https://github.com/Xalies/OrcaBricks

Slicer references for the post-processing field
https://www.orcaslicer.com/wiki/print_settings/others/others_settings_post_processing_scripts
https://github.com/bambulab/BambuStudio/blob/master/src/slic3r/GUI/Tab.cpp#L3196-L3208
