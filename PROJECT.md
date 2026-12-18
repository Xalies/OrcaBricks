# OrcaBricks project handover

## Indexer Snapshot
- Summary: OrcaBricks turns the prime tower in a multicolour G-code export into stackable bricks, plates, and tiles.
- Audience: Multicolour 3D printing users running OrcaSlicer or another slicer that can run the post-processing script.
- Stage: Testing
- Next: Print the A–D breakaway test at 0.20 mm and compare release and socket quality before changing the tower joints.
- Workflow: Follow [README.md](README.md) and the G-code checks in [AGENTS.md](AGENTS.md). Rebuild STEP and STL files using [the library guide](reference-pieces/README.md#rebuild-the-reference-files).
- Keep: Preserve `OrcaBricks_any.py`, the standalone settings and configuration files, `build_release.py`, `.github/workflows/`, `reference-pieces/`, and the local G-code, fit tests and layout fixtures in `tests/`.

## Breakaway calibration

The user could not separate the 0.7.5 tower. The two recent 0.20 mm exports in `tests/` have approximately 0.292 mm between the lower brick and its spacer and 0.250 mm from the solid cap to the upper brick. The physical cause has not been isolated.

The local-only [A–D test STL](tests/breakaway-fit/OrcaBricks-2x3-breakaway-ABCD.stl) contains four aligned 2×3 stacks. Each has a standard brick, a modelled capped spacer and a plate. Both pieces carry the same recessed letter. Gaps below/above the spacer in mm are A 0.20/0.20, B 0.40/0.20, C 0.20/0.40 and D 0.40/0.40. Use one object at 100% with fixed 0.20 mm layers, supports off and no raft. Assess release on both sides and whether the upper sockets stay usable.

Checked 12 separate watertight bodies, label orientation, 4.98 mm studs and 5.10 mm sockets. OrcaSlicer 2.5.2 CLI test profiles with 0.20 and 0.25 mm first layers preserved all four combinations. Verified the deck-to-grid, stud-to-cap and cap-to-plate clearances from the sliced extrusion heights and that each cap spans the six studs. No physical test of this fixture yet.

The [FreeCAD single stack](tests/breakaway-fit/OrcaBricks-2x3-adjustable.FCStd) has an **Adjust gaps** variable set. Reopened it and verified independent movement of both gaps. The [single STEP stack](tests/breakaway-fit/OrcaBricks-2x3-breakaway.step) contains three solid bodies. Both start at the 0.7.5 nominal 0.292/0.250 mm clearances. Ordinary slicing rounds gaps to print layers. These models use the simplified reference spacer and bracket the release problem. The plugin sets its own Z heights and the gap limit at 0.20 mm layers is 0.30 mm. Confirm any proposed change on a real tower. Plugin, installation and defaults are unchanged.

## Matched reference library and plugin fit

The user confirmed the 2×4 F test fitted genuine bricks above and below and held in printed sockets. The local 0.7.5 plugin, standalone JSON and HTML, STEP solids and STLs now all use 4.98 mm studs, 5.10 mm sockets and 0.06 mm clearance per side. Fit on separated tower pieces still needs checking.

The local, uncommitted [FreeCAD generator](reference-pieces/build_step.py) builds 42 pieces and nine capped spacers from the plugin defaults. It reopens each STEP solid, creates a corresponding STL and packages the [STEP ZIP](reference-pieces/OrcaBricks-reference-step.zip) and [STL ZIP](reference-pieces/OrcaBricks-reference-pieces.zip). It preserves the slope profile, 2×2 round's open sockets and stud ledges, and the larger studs' spacer relief. The CAD files have analytic faces and no calibration letters.

FreeCAD 1.1.4 reimported all 51 STEP files as single closed solids. Shape checks, dimensions, calculated volumes and 27 spacer assemblies passed. Verified all 51 STL meshes as watertight and checked 137 studs and 180 sockets. Rebuilding produced identical model files and both archives matched the corresponding files. The OrcaSlicer 2.5.2 CLI rejects STEP by extension. It sliced the regenerated 2×4 STL at 0.20 and 0.08 mm. Direct STEP import in the GUI was not checked.

The installed local script matched the workspace byte for byte. OrcaSlicer was closed. Its global `OrcaBricks_any` entry had retained the old 4.80/0.09 values, so only those two fields in `orca_plugins/config.json` were updated. Other settings, legacy entries and presets were preserved. The prior script and configuration are backed up outside the repository in `%LOCALAPPDATA%/OrcaBricks/backups/20261217-202853-pre-fit/`. The standalone JSON retains its existing round 4×4 preference. A temporary standalone release build matched the plugin defaults. No new version was published.

The installed script was exercised through the CLI with the saved settings and an original 0.20 mm U1 three-colour export. With plates disabled it made four 2×3 bricks on two levels. Factory defaults made four 2×3 medium bricks and two plates on three levels. Both preserved 9,426 model extrusion moves and 208 tool commands. Normal stud and socket paths matched 4.98/5.10 mm, with intentional tip rounding and first-layer mouth relief. A separate 0.08 mm fixture exceeded the default purge capacity with both fits and safely kept the input. At the previous nondefault 190% hidden-flow test limit, that fixture now also skips at Z 11.40 mm (70.9 mm³ required, 68.5 mm³ available). Live GUI export and physical tower fit remain untested.

## 2×4 stud calibration

The user found C's 4.92 mm studs close but slightly weak under a genuine brick. The second test isolated stud diameter to keep socket geometry consistent. The user selected F.

The local-only [D/E/F stud test](tests/OrcaBricks-2x4-studs-DEF.stl) contains three full-size 2×4 bricks with 4.94, 4.96 and 4.98 mm studs respectively. Use the previously printed C as the baseline. All three have C's underside, stud height, tip rounding, spacing and body dimensions. Only the stud diameter and identification letters vary. No plugin defaults or library models changed.

Verified three watertight shells, 24 studs and the unchanged undersides against C. OrcaSlicer 2.5.2 sliced the file with temporary 0.20 mm and 0.08 mm profiles. The outer wall paths retained the approximately 0.02 mm diameter steps on all 24 straight stud sections.

### Previous combined test

The original 2×4 reference had weak grip under a genuine brick and slightly tight sockets on top of it. The local-only [combined test STL](tests/OrcaBricks-2x4-fit-ABC.stl) puts both checks on each of three full-size bricks. Each letter is recessed 0.40 mm into the deck. Stud and socket diameters in mm are A 4.84/5.02, B 4.88/5.06 and C 4.92/5.10. The original reference was 4.80/4.98. Pitch, tip rounding, stud height and socket depth are unchanged.

For the plugin, stud fit clearance is half the difference between the chosen socket and stud diameters. No plugin or reference library changes were made during the A/B/C test itself.

Verified three separate watertight shells, all 24 studs and 24 sockets, and the recessed lettering. OrcaSlicer 2.5.2 sliced the STL with temporary test profiles at 0.20 mm with a 0.25 mm first layer and 0.08 mm with a 0.20 mm first layer.

## Release and workspace state

- `0.7.1` is the latest tag visible in this checkout. The local `main` and `origin/main` refs point to that tag. GitHub release publication status is unverified.
- The local, uncommitted `0.7.5` test build keeps the 0.7.4 fit update, settings layout and budget help, solid brick bodies, cleaner surface passes, the **Finish the top block** filament exemption, per-level smaller-piece fitting, and tower Z offsets. The version bump only distinguishes the updated test build. It has not been published.
- Installed at `%APPDATA%/OrcaSlicer/orca_plugins/OrcaBricks_any.py/OrcaBricks_any.py`. The file matched the workspace byte for byte. The plugin header, runtime constant and local install record all report 0.7.5. Saved settings were unchanged. The preceding script and install record are in `%LOCALAPPDATA%/OrcaBricks/backups/20261217-203644-pre-0.7.5/`.
- Compilation, CLI help and temporary 0.7.5 release archive validation passed. The installed script converted the 0.20 mm U1 three-colour fixture with saved settings. Only the `; BRICKTOWER v0.7.5:` version changed compared with the previous fit build. OrcaSlicer was closed during installation.

## Settings editor

The local 0.7.4 build now exposes OrcaSlicer’s native restore command. Under **Plugins → Config**, **Restore defaults** asks OrcaSlicer to confirm and save the 43 built-in OrcaBricks values. In a preset, **Use global defaults** removes that preset’s override after confirmation. Save the preset to keep that change. The preset button is disabled when the preset already inherits global settings or is read-only. Hosts without the restore command load the built-in values for review before Save or Apply. The standalone editor retains its JSON Reset action.

Verified the installed script against the workspace and checked the factory settings against the local release build. In a sandboxed browser using OrcaSlicer’s installed configuration bridge, simulated confirmation and cancellation, read-only presets, pending saves, and the older-host fallback. The tests used temporary settings. A live restore with a real OrcaSlicer profile remains untested.

The selected Orca-style layout is in the plugin and standalone editor. **Tower**, **Pieces**, **Fit & support**, and **Print & travel** divide the settings into compact tabs and keep Save visible in the footer. Help opens from the settings themselves on hover, keyboard focus or tap, and Escape dismisses it. **Tower Z offset** is under **Print & travel → First layer**. The square and round 4×4 plates are grouped under **Top-level plates** in the right column of **Pieces**.

Browser checks covered the plugin at the measured, short and narrow pane sizes, including light and dark appearance, preset apply and restore, read-only presets, and validation. Standalone checks covered JSON load and save, plus the local editor's conflicting-change check. `OrcaBricks-config.html` matches the script's standalone renderer, and a test `0.7.3` release ZIP contained both updated files. A G-code fixture with a −0.05 mm manual offset matched the previous build's output and preview apart from the version banner in the G-code.

The standalone editor now uses a browser panel up to 1180 px wide, with larger labels, controls and spacing. Wide screens arrange Tower, Fit & support, and Print & travel settings in columns. Narrow screens stack the affected groups. Short browser windows use page scrolling with a sticky Save footer. The static HTML and `--edit-config` launcher use the shared renderer, with the wider styles scoped to standalone mode.

Browser checks covered the larger layout in light and dark, small and short viewports, and both standalone JSON editing paths using temporary settings. Before the tooltip button removal, the standalone expansion kept the embedded editor pixel-identical across all four tabs at 630 × 400, 390 × 361, and 630 × 164 px. The release builder included the matching static editor and script in a temporary ZIP.

**Extra tower filament** is the total percentage allowance above the stock prime tower. The planner checks required purge and hidden flow on each layer separately. With **Finish the top block** enabled, filament after the final purge layer is counted separately, including at a 0% allowance. The label changed in both editors and the HTML report. The saved `extra_filament_percent` key and planner logic are shared with earlier builds. CLI checks compared both 0% finish cases and a budget skip with the previous build and matched after normalizing the updated report wording. Browser checks covered the tooltip interactions, slider and Save access in short panes, preset apply, direct JSON editing and the local launcher. 0% serialized as `0`, and Auto as `null`.

The budget help now describes the whole tower and its existing footprint. **Finish the top block** uses the requested short wording about its exemption. Rotation and scaffold replacement describe their Auto allowances and the percentage limit. The four changes were verified in the embedded, standalone and launcher renderers.

## Slicer Z offsets

OrcaSlicer 2.5.2 wrote the nominal first-layer Z in the G-code comment and applied the printer profile's `z_offset` to motion commands. OrcaBricks used the comment for its emitted coordinates. A profile with a negative offset could therefore leave the generated tower farther from the bed than the stock tower.

The script now checks the configured offset against steady first-layer extrusion moves from the stock tower. When the moves confirm it, the script applies the offset to generated brick and spacer path Z coordinates. Layer thickness and extrusion are calculated in the original nominal coordinates. Travel clearance uses the generated tower's commanded Z alongside the original slicer moves.

### Verification

- With a 0.25 mm initial layer and a −0.10 mm slicer offset, both towers commanded Z 0.15 mm on the first layer. All 110 generated tower layers, including spacer passes and injected finishing visits, shifted down 0.10 mm compared with the earlier output. The plugin configuration lookup path produced the same heights when the export omitted the setting.
- With a 0.20 mm initial layer, 0.16 mm regular layers and a +0.10 mm offset, both towers commanded Z 0.30, 0.46 and 0.62 mm on the first three layers. The matching zero-offset export commanded Z 0.20, 0.36 and 0.52 mm. A test with contradictory offset metadata also matched the stock tower's commanded Z.
- The representative exports retained their model extrusion moves and tool order. A no-tower export kept the original file intact and wrote the expected HTML report. Python compilation, CLI help and `git diff --check` passed.
- Physical adhesion after the fix, including any nozzle-specific calibration differences on toolchangers, still needs a print test.

## Manual tower adjustment

**Print & travel → First layer → Tower Z offset (mm)** defaults to 0 and accepts signed values in 0.01 mm steps. Standalone users can set `tower_z_offset` in `OrcaBricks-settings.json` or pass `--set tower_z_offset=-0.05`. The manual value adds to the confirmed slicer offset for the entire tower, including spacers and finishing layers. The model keeps its slicer heights and the tower keeps its layer spacing.

For a negative setting that consumes the first-layer gap or takes a positive stock nozzle Z to zero or lower, OrcaBricks keeps the stock tower and writes a skip report. Presets saved before the new field load with a manual offset of 0.

With a 0.20 mm first layer, an offset of −0.05 mm moved the generated start from Z 0.20 to 0.15 mm. On an export with +0.10 mm slicer offset it moved the start from Z 0.30 to 0.25 mm. End-to-end checks across the stack covered either sign, the 0 default, the skip case, original model extrusion, tool order, and travel clearance. The standalone and plugin settings pages use the same field and default.

A native U1 slice with 0.08 mm regular layers and a 0.20 mm first layer also moved from Z 0.20 to 0.15 mm at −0.05. With a +0.03 mm slicer offset, the same manual adjustment moved the start from Z 0.23 to 0.18 mm. The fixture used a 190% hidden-flow limit to fit its purge volume. All 269 generated tower layers shifted by the same amount, and original model extrusion and tool order passed comparison.

## Settings layout prototypes

The local [layout gallery](tests/config-layout-demos/index.html) compares a sidebar, two tabs, and a single continuous page. Each design reuses the existing settings form so the same controls and values carry across views. The **Editor** switch shows a demo preset or standalone JSON workflow. Demo preset saves stay in the tab and standalone saves download a separate JSON copy. The preview uses the three-colour test export with 12 pieces across three levels.

The shared Framed sheet style (seed `1063374411`) uses the existing OrcaBricks mark, typeface and green palette. The three layouts passed the frontend inspector at 1440, 768 and 390 px with zero failures or warnings. File-based browser testing covered navigation, editing and validation, preview, mock preset apply, JSON import and copy, reset and the mobile category picker.

The gallery now defaults to a **630 × 400 px** settings pane, rounded from the live Windows Plugins → Config view. The **OrcaSlicer pane** selector also has **630 × 164 px** for a short Plugins splitter position and **570 × 501 px** and **390 × 361 px** for the default and minimum Process preset dialogs. The latter sizes are projections from the local OrcaSlicer dialog source, installed host CSS and Windows frame insets at 100% scaling. They vary with window size, DPI and the Plugins splitter.

All three layouts use compact setup rows, expandable help and a save footer outside the inner scroll area. The sidebar becomes a category picker when the iframe is narrow. Standalone uses the browser's available space. Browser QA verified 24 plug-in combinations across four pane sizes, three layouts and two browser widths, plus standalone at both widths. The final design inspector reported no failures. Its desktop whitespace warnings reflect the intentionally constrained plugin viewport on the comparison page.

The fourth layout, **Orca style**, is now the default in the gallery. Its teal tab underline, neutral panels, 4 px control corners and aligned number fields follow the installed OrcaSlicer host conventions. It has Tower, Pieces, Fit & support, and Print & travel tabs. The **First layer** group puts brim loops, first-layer speed and Tower Z offset at the top of Print & travel. The matching standalone demo uses the same design and keeps the JSON controls. The gallery still shares one live settings form across layouts.

Browser QA passed all four pane sizes at both tested browser widths, including preview, tab navigation, save, standalone JSON download, switching layouts with unsaved values, and routing invalid settings to their tab. Light and dark captures were reviewed at the minimum and measured pane sizes. The [Orca style comparison](tests/config-layout-demos/orca-style-preview.jpg) shows the Tower and Print & travel tabs side by side.

The Orca-style demo now uses per-setting **?** help on mouse hover, keyboard focus and tap. The originally visible Tower Z offset explanation is in its tooltip. The same design applies in the standalone demo. The square and round 4×4 options are under **Top-level plates**, below **Piece sizes** in the right column. Their original toggles and saved values carry across the gallery's layouts. [Help and Pieces preview](tests/config-layout-demos/orca-style-help-preview.jpg)

Browser checks covered hover, focus, Escape, click, tap, stable row geometry and retained Tower Z edits at the measured, minimum and short Orca pane sizes and in standalone. The Pieces checks confirmed both 4×4 controls stay in the right column and retain their values when switching layouts.

These prototypes are local-only under the ignored `tests/` folder. The gallery uses a saved copy of the pre-redesign form in `tests/config-layout-demos/gallery-source.html` so it can still compare the original layouts. Rebuilding with `python tests/config-layout-demos/build_demo.py` produces the same gallery.
