"""Build matching STEP and STL libraries with FreeCAD's Python interpreter."""

import math
from pathlib import Path
import re
import sys
import tempfile
import zipfile

from FreeCAD import Vector
import Mesh
import MeshPart
import Part


ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parent))
from OrcaBricks_any import (BRICK_H, DEFAULTS, EDGE, MEDIUM_BRICK_H, PITCH, PLATE_H,
                            spacer_clearance_limits)


STEP_ROOT = ROOT / "step"
TIMESTAMP = re.compile(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d")

STUD_R = DEFAULTS["stud_diameter"] / 2
STUD_H = DEFAULTS["stud_height"]
TIP_R = DEFAULTS["stud_tip_radius"]
SOCKET_R = round(STUD_R + DEFAULTS["stud_clearance"], 8)
SOCKET_DEPTH = DEFAULTS["socket_depth"]
HEIGHTS = {"brick": BRICK_H, "medium-brick": MEDIUM_BRICK_H, "plate": PLATE_H,
           "tile": PLATE_H, "slope": BRICK_H, "corner-slope": BRICK_H}
WALL = DEFAULTS["line_width"]
CAP = 0.20


def grid(nx, ny, rounded):
    for i in range(nx):
        for j in range(ny):
            if rounded and nx == 4 and i in (0, 3) and j in (0, 3):
                continue
            yield (i - (nx - 1) / 2) * PITCH, (j - (ny - 1) / 2) * PITCH


def stud():
    # The overlap also supports the slight overhang on the 2x2 round.
    post = Part.makeCylinder(STUD_R, STUD_H + 0.15, Vector(0, 0, -0.15))
    lip = [e for e in post.Edges if e.BoundBox.ZMin > STUD_H - 1e-6]
    return post.makeFillet(TIP_R, lip).Solids[0]


def slope(width):
    half = PITCH - EDGE
    h = HEIGHTS["slope"]
    profile = [(-half, 0), (-half, h - half), (-WALL, h - WALL),
               (-WALL, h), (half, h), (half, 0), (-half, 0)]
    wire = Part.makePolygon([Vector(-width / 2, y, z) for y, z in profile])
    return Part.Face(wire).extrude(Vector(width, 0, 0))


def corner_slope(width):
    # Keep what sits under two slopes at right angles. The low corner faces -X and -Y.
    side = slope(width)
    side.rotate(Vector(0, 0, 0), Vector(0, 0, 1), -90)
    return slope(width).common(side)


def piece(nx, ny, kind, rounded):
    height = HEIGHTS[kind]
    # A slope always rises along Y and has one raised row.
    if kind == "slope" and ny != 2:
        nx, ny = ny, nx
    w, d = nx * PITCH - 2 * EDGE, ny * PITCH - 2 * EDGE
    if kind == "slope":
        base = slope(w)
    elif kind == "corner-slope":
        base = corner_slope(w)
    elif rounded:
        base = Part.makeCylinder(w / 2 - EDGE, height)
    else:
        base = Part.makeBox(w, d, height, Vector(-w / 2, -d / 2, 0))

    centres = list(grid(nx, ny, rounded))
    holes = [Part.makeCylinder(SOCKET_R, SOCKET_DEPTH, Vector(x, y, 0)) for x, y in centres]
    base = base.cut(holes)
    if kind == "tile":
        return base
    post = stud()
    studs = [post.translated(Vector(x, y, height)) for x, y in centres
             if not kind.endswith("slope") or (y > 0 and (kind == "slope" or x > 0))]
    return base.fuse(studs)


def pockets(count):
    # Leave a full wall at the perimeter and half a rib on each interior edge.
    for i in range(count):
        start = (i - count / 2) * PITCH
        lo = start + (EDGE + WALL if i == 0 else WALL / 2)
        hi = start + PITCH - (EDGE + WALL if i == count - 1 else WALL / 2)
        yield lo, hi - lo


def spacer(nx, ny, rounded):
    if not rounded:
        w, d = nx * PITCH - 2 * EDGE, ny * PITCH - 2 * EDGE
        base = Part.makeBox(w, d, STUD_H + CAP, Vector(-w / 2, -d / 2, 0))
        cells = [Part.makeBox(dx, dy, STUD_H, Vector(x, y, 0))
                 for x, dx in pockets(nx) for y, dy in pockets(ny)]
        return base.cut(cells)

    r = nx * PITCH / 2 - 2 * EDGE
    base = Part.makeCylinder(r, STUD_H + CAP).cut(Part.makeCylinder(r - WALL, STUD_H))
    if nx == 1:
        return base
    reach = r - WALL / 2
    ribs = [Part.makeBox(2 * reach, WALL, STUD_H, Vector(-reach, -WALL / 2, 0)),
            Part.makeBox(WALL, 2 * reach, STUD_H, Vector(-WALL / 2, -reach, 0))]
    # Taper the rim cutouts during the last three 0.20 mm layers below the cap.
    lower = STUD_H - 0.60
    inner, outer = spacer_clearance_limits(DEFAULTS, capped=True)
    relief = Part.makeCylinder(STUD_R + outer, lower).fuse(
        Part.makeCone(STUD_R + outer, STUD_R + inner, 0.60, Vector(0, 0, lower)))
    return base.fuse(ribs).cut([relief.translated(Vector(x, y, 0))
                                for x, y in grid(nx, ny, True)])


def model(name):
    size, kind = name.split("-", 1)
    nx, ny = map(int, size.split("x"))
    rounded = kind.startswith("round-")
    kind = kind.removeprefix("round-")
    if kind == "capped-spacer":
        shape = spacer(nx, ny, rounded)
    else:
        shape = piece(nx, ny, kind, rounded)
    solid, = shape.removeSplitter().Solids
    if not solid.isValid() or solid.Volume <= 0:
        raise ValueError(f"Invalid solid for {name}")
    return solid


def export_step(solid, path):
    solid.exportStep(str(path))
    data = path.read_text(encoding="ascii")
    data = data.replace("Open CASCADE Shape Model", path.name)
    data = re.sub(r"Open CASCADE STEP translator [^']+", f"OrcaBricks {path.stem}", data)
    path.write_text(data, encoding="ascii", newline="\n")
    imported = Part.read(str(path))
    imported.check(True)
    if (not imported.isValid() or len(imported.Solids) != 1
            or len(imported.Shells) != 1 or not imported.Shells[0].isClosed()
            or not math.isclose(solid.Volume, imported.Volume, rel_tol=1e-6)):
        raise ValueError(f"STEP verification failed for {path.name}")
    return imported


def export_stl(solid, path):
    # Keep the 48-sided stud and socket walls used for the printed fit test.
    mesh = MeshPart.meshFromShape(Shape=solid, LinearDeflection=0.0112,
                                  AngularDeflection=0.262, Relative=False)
    mesh.write(str(path))
    saved = Mesh.Mesh(str(path))
    if (not saved.isSolid() or saved.countComponents() != 1
            or saved.hasNonUniformOrientedFacets() or saved.hasSelfIntersections()
            or not math.isclose(saved.Volume, solid.Volume, rel_tol=0.002)):
        raise ValueError(f"STL verification failed for {path.name}")


def catalogue():
    sizes = DEFAULTS["brick_sizes"].split(",")
    for kind in ("brick", "medium-brick", "plate", "tile"):
        for size in sizes:
            yield Path(kind + "s") / f"{size}-{kind}.step"
        for size in ("1x1", "2x2"):
            yield Path("round") / f"{size}-round-{kind}.step"
    yield Path("plates/4x4-plate.step")
    yield Path("round/4x4-round-plate.step")
    for size in ("1x2", "2x2", "2x3", "2x4"):
        yield Path("slopes") / f"{size}-slope.step"
    yield Path("slopes/2x2-corner-slope.step")
    for size in [*sizes, "1x1-round", "2x2-round"]:
        yield Path("spacers") / f"{size}-capped-spacer.step"


def package(name, folder, paths):
    with zipfile.ZipFile(ROOT / f"{name}.zip", "w", zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
        archive.write(ROOT.parent / "LICENSE", f"{name}/LICENSE")
        guide = folder / "README.md"
        if folder == ROOT:
            # Only include the standalone print guide in the STL download.
            text = guide.read_text(encoding="utf-8")
            start = text.index("## STL folders")
            end = text.index("## Rebuild the reference files")
            info = zipfile.ZipInfo.from_file(guide, f"{name}/README.md")
            archive.writestr(info, "# OrcaBricks STL models\n\n" + text[start:end].rstrip() + "\n",
                             compress_type=zipfile.ZIP_DEFLATED)
        else:
            archive.write(guide, f"{name}/README.md")
        for rel in paths:
            archive.write(folder / rel, f"{name}/{rel.as_posix()}")


def build():
    paths = sorted(catalogue())
    if len(set(paths)) != 52:
        raise ValueError("Expected 43 pieces and 9 spacers")
    with tempfile.TemporaryDirectory() as temporary:
        stage = Path(temporary)
        for rel in paths:
            (stage / rel.parent).mkdir(exist_ok=True)
            solid = export_step(model(rel.stem), stage / rel)
            export_stl(solid, (stage / rel).with_suffix(".stl"))
        for rel in paths:
            stl = rel.with_suffix(".stl")
            (ROOT / stl.parent).mkdir(exist_ok=True)
            mesh = (stage / stl).read_bytes()
            if not (ROOT / stl).exists() or (ROOT / stl).read_bytes() != mesh:
                (ROOT / stl).write_bytes(mesh)
            dest = STEP_ROOT / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            data = (stage / rel).read_text(encoding="ascii")
            # Keep existing files when only the export timestamp changed.
            if dest.exists() and TIMESTAMP.sub("", dest.read_text(encoding="ascii")) == TIMESTAMP.sub("", data):
                continue
            dest.write_text(data, encoding="ascii", newline="\n")
    package("OrcaBricks-reference-step", STEP_ROOT, paths)
    package("OrcaBricks-reference-pieces", ROOT, [p.with_suffix(".stl") for p in paths])
    print(f"Verified {len(paths)} STEP/STL pairs and wrote both ZIPs")


if __name__ == "__main__":
    build()
