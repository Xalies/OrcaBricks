OrcaBricks for other slicers
============================

Use this package in Snapmaker Orca and other OrcaSlicer forks, as well as
Bambu Studio. It works with slicers that can pass G-code with a supported
prime tower to a post-processing script.

Set it up
---------

1. Extract the whole ZIP into a folder you can write to, such as
   C:\OrcaBricks, and keep the files together.

2. Install Python 3.12 or newer.
   https://www.python.org/downloads/

3. Find your Python path. Run the line for your system in a terminal and copy
   the path it prints.

   Windows
   py -3 -c "import sys; print(sys.executable)"

   macOS or Linux
   python3 -c "import sys; print(sys.executable)"

4. Turn on Advanced. In the Others tab, scroll down to Post-processing scripts
   and paste the command for your system as a single line. Keep the quotes,
   but replace the first path with the Python path from step 3 and the others
   with the folder you extracted the ZIP to.

   Windows
   "C:\Users\you\AppData\Local\Programs\Python\Python312\python.exe" "C:\OrcaBricks\OrcaBricks_any.py" --config "C:\OrcaBricks\OrcaBricks-settings.json" --preview "C:\OrcaBricks\OrcaBricks-preview.html"

   macOS or Linux
   "/usr/local/bin/python3" "/home/alex/OrcaBricks/OrcaBricks_any.py" --config "/home/alex/OrcaBricks/OrcaBricks-settings.json" --preview "/home/alex/OrcaBricks/OrcaBricks-preview.html"

5. Turn on Prime tower and slice your multicolour plate, then print or export
   the G-code.

6. Open OrcaBricks-preview.html to see the pieces or why conversion was skipped
   or failed. Some slicers keep showing the stock tower in their built-in
   preview.

   If the slicer says the post-processing script does not exist, the Python
   path is wrong. Check it against step 3.

Change settings
---------------

On Windows, open OrcaBricks-Configuration.cmd. Keep its window open while you
edit, then click Save changes.

On any system, you can open OrcaBricks-config.html in Chrome or Edge instead.
Click Open JSON, choose OrcaBricks-settings.json, make your edits and click
Save changes.

The defaults are a good place to start. Hover over any setting for help. These
are the ones worth knowing.

* Extra tower filament: how much more filament the tower can use than the
  stock one. Set it to 0% to stay within the stock amount.
* Same-size limit: stops one size from taking over the tower. Set it to 100%
  to turn it off.
* Piece types and Piece sizes: choose which pieces the tower can use.
* Stud fit clearance: raise it a little if the sockets are too tight on other
  bricks.
* Gap on top of bricks and Gap under bricks: a larger gap makes the levels
  easier to snap apart.

Help and source
---------------

https://github.com/Xalies/OrcaBricks
