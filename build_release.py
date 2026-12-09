import json
import tomllib
from pathlib import Path
from tempfile import NamedTemporaryFile
from zipfile import ZIP_DEFLATED, ZipFile

from OrcaBricks_any import DEFAULTS, PLUGIN_VERSION, render_config_page


def main():
    root = Path(__file__).resolve().parent
    script = root / "OrcaBricks_any.py"
    _, _, header = script.read_text(encoding="utf-8").partition("# /// script\n")
    metadata = header.split("\n# ///", 1)[0]
    metadata = tomllib.loads("\n".join(line.removeprefix("#").removeprefix(" ") for line in metadata.splitlines()))
    if metadata["tool"]["orcaslicer"]["plugin"]["version"] != PLUGIN_VERSION:
        raise SystemExit("The plugin metadata version and PLUGIN_VERSION must match to build a release.")

    dist = root / "dist"
    dist.mkdir(exist_ok=True)
    output = dist / f"OrcaBricks-{PLUGIN_VERSION}.zip"

    # Package the script defaults so local edits stay out of the release.
    with NamedTemporaryFile(dir=dist, suffix=".zip", delete=False) as staging:
        temporary_path = Path(staging.name)
    try:
        with ZipFile(temporary_path, "w", compression=ZIP_DEFLATED) as archive:
            archive.write(root / ".github" / "release" / "README.txt", "README.txt")
            archive.write(script, script.name)
            archive.write(root / "OrcaBricks-Configuration.cmd", "OrcaBricks-Configuration.cmd")
            archive.writestr("OrcaBricks-settings.json", json.dumps(DEFAULTS, indent=2) + "\n")
            archive.writestr("OrcaBricks-config.html", render_config_page(standalone=True))
            archive.write(root / "LICENSE", "LICENSE")
        temporary_path.replace(output)
    finally:
        temporary_path.unlink(missing_ok=True)

    print(output)


if __name__ == "__main__":
    main()
