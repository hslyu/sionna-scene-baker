# Usage Guide

## Installation

Run the installer from the repository root in a fresh Python 3.10+ environment.

```bash
python -m pip install -e .
```

This installs SceneBaker, Sionna RT 2.1.0–2.2.1, and Rasterio. The editable install
points to this checkout, so keep it in place. Scripts and notebooks can import
`scenebaker` from any folder when they use the same Python environment.

For XML/PLY generation alone, run `python -m pip install -r requirements.txt`
and use the CLI from the repository root. Add `python -m pip install rasterio`
for WorldCover. The alternative `requirements-rt.txt` includes the builder
dependencies and Sionna RT, but leaves out Rasterio and SceneBaker itself.

If CPU rendering aborts during JIT compilation with an older LLVM, try LLVM 20.
Set `DRJIT_LIBLLVM_PATH` to its shared library if multiple versions coexist.

## Sionna RT compatibility

SceneBaker requires `sionna-rt>=2.1.0,<=2.2.1` for the full Python API.
The standalone XML/PLY exporter runs without Sionna RT. To select a specific
supported version, use `python -m pip install -e . "sionna-rt==2.1.0"`.

We tested each stable [standalone RT release](https://pypi.org/project/sionna-rt/#history)
through 2.2.1 in a separate Linux environment with Python 3.12 and the LLVM
CPU backend. For older releases, we relaxed the package version constraint
in a temporary copy and kept the scene generation code unchanged.

| Tested releases | Results |
| --- | --- |
| 2.1.0, 2.2.0, 2.2.1 | All tested modes passed, including terrain combined with WorldCover in Tysons. |
| 1.2.0, 1.2.1, 1.2.2, 2.0.0, 2.0.1 | Flat and terrain scenes passed with default materials. The ITU material `asphalt_concrete` was unavailable. |
| 1.0.0, 1.0.1, 1.0.2, 1.1.0 | Mitsuba returned a texture for an XML color that the RT material loader expected to read as RGB components. |

The checks used cached Austin and Jamsil maps, local elevation tiles and a
local WorldCover raster. They covered scene loading, bounds, ground and roof
height queries, occupancy, and a 10 m line-of-sight path on the flat Austin
scene. Both `osm_materials=True` and WorldCover can select the asphalt profile.

## Load a Scene

```python
import scenebaker

scene = scenebaker.load_scene(
    30.2816, 30.2895, -97.7428, -97.7338,
    terrain=True,
)
```

`scenebaker.load_scene(...)` builds the Sionna-ready XML/PLY files internally
and returns the result of `sionna.rt.load_scene(..., merge_shapes=False)`.
Generated files are temporary unless you pass `out_dir="data/austin"`.

Scenes loaded through `scenebaker` support these geometry queries.

```python
x_min, x_max, y_min, y_max = scenebaker.bounds(scene)
x, y = (x_min + x_max) / 2, (y_min + y_max) / 2
ground_z = scenebaker.height(scene, x, y)
top_z = scenebaker.height(scene, x, y, buildings=True)
blocked = scenebaker.occupied(scene, x, y)
```

`occupied(...)` ignores ground and vegetation surfaces, and returns `True`
only when another surface is at least 2 m above the local ground. Pass
`height=...` to change that threshold.

## Map downloads and reuse

The first call uses the public Overpass API. If it returns HTTP 429 or 502,
retry later or pass `overpass_url` (`--overpass-url` on the CLI) for another
Overpass server. To keep a local copy, set `out_dir` on the first call.

```python
import scenebaker

bbox = (37.5000, 37.5200, 127.0895, 127.1155)
scene = scenebaker.load_scene(*bbox, out_dir="jamsil")
scene = scenebaker.load_scene(
    *bbox, out_dir="jamsil", reuse_osm=True, worldcover="auto"
)
```

`reuse_osm=True` reads `jamsil/osm/map.osm` if present. Use the same bounds
each time. A missing file triggers a download. The second call still reads
WorldCover online. For offline use, supply a local raster or omit WorldCover,
and leave terrain off unless the elevation tiles are already available.

## Export from the Command Line

Generate a flat scene directly from a latitude/longitude bounding box:

```bash
python3 build_sionna_scene.py \
  <lat_min> <lat_max> <lon_min> <lon_max> \
  --out-dir data/<place>
```

For example, the UT Austin bbox used in this repository is:

```bash
python3 build_sionna_scene.py \
  30.2816 30.2895 -97.7428 -97.7338 \
  --out-dir data/ut
```

Generate a terrain-enabled scene by adding the optional `terrain` argument.
Terrain mode downloads missing SRTM `.hgt.gz` tiles into
`data/<place>/terrain` unless `--terrain-dir` is provided:

```bash
python3 build_sionna_scene.py \
  30.2816 30.2895 -97.7428 -97.7338 terrain \
  --out-dir data/ut \
  --terrain-dir data/ut/terrain
```

The equivalent package command is:

```bash
python3 -m src.cli bbox \
  <lat_min> <lat_max> <lon_min> <lon_max> [terrain] \
  --out-dir data/<place>
```

If `data/<place>/osm/map.osm` already exists, use `--reuse-osm` to skip the
Overpass download.

The command writes:

- `data/<place>/osm/map.osm`: OSM XML downloaded from Overpass.
- `data/<place>/<place>_scenebaker_no_terrain.xml`: flat Sionna-ready Mitsuba XML.
- `data/<place>/<place>_scenebaker_terrain.xml`: terrain-enabled Sionna-ready
  Mitsuba XML.
- `data/<place>/meshes_python*/`: generated PLY meshes for buildings, roads, paths,
  water, vegetation, pedestrian areas, and ground.

To build from an existing OSM extract without downloading from Overpass:

```bash
python3 -m src.cli build \
  --osm data/ut/osm/map.osm \
  --out-xml data/ut/ut_scenebaker_no_terrain.xml \
  --out-mesh-dir data/ut/meshes_python
```

`src` currently handles:

- OSM buildings and `building:part` volumes.
- Multipolygon buildings with inner rings.
- `height`, `building:height`, `building:levels`, `min_height`,
  `building:min_height`, and `building:min_level`.
- Simple `roof:height`, `roof:levels`, `roof:shape=gabled`, and
  `roof:shape=hipped` geometry.
- `building=roof` as open canopy roof surfaces, without false blocking walls.
- OSM roads and paths, including `width=*` where available.
- Water, pedestrian areas, and ground.
- Park and garden polygons as flat area surfaces.
- Vegetation and forest polygons as shallow 0.5 m foliage volumes by default;
  adjust with `--vegetation-height`.
- Optional SRTM `.hgt` / `.hgt.gz` terrain through `--terrain`.

A flat scene without WorldCover uses a four-vertex ground plane at
`z = -0.8`. With `--terrain`, the builder downloads any
missing terrain tiles under `--terrain-dir`, samples them, uses the resulting
terrain as the ground mesh, and places roads, areas, water, vegetation, and
building bases on that terrain. If a Blender-derived
`meshes_sionna_terrain/terrain_ground.ply`
reference is available next to the output mesh directory, the Python terrain is
vertically aligned to that reference ground datum.

Roads, including motorways and ramps, follow the exported ground triangles
with 1 cm of clearance. This avoids coincident faces and adds triangles on
slopes. Bridges and interchanges share a single layer. Use `road_z=0.3`
(`--road-z 0.3`) to set a fixed height on flat ground or an offset from
sampled terrain. The builder uses an explicit road width first, then 3.5 m
per lane. Motorways and ramps default to 12 m and 6 m respectively.

Terrain-mode vegetation and forest polygons are clipped to the OSM import
bounds and draped over terrain with subdivided polygon triangles, so large OSM
landuse polygons do not spill far outside the requested scene or disappear
under hilly terrain.

The OSM latitude/longitude values are projected into local scene coordinates in
meters. The projection is centered on the OSM file bounds. For the included UT
Austin extract, the projection center is:

```text
lat0 = 30.28555
lon0 = -97.73830
```

Sionna sees only the generated local `(x, y, z)` coordinates, not the original
latitude/longitude values.

## Optional Map Materials

By default the builder groups meshes by feature type. The following options
work with `load_scene`, `build_scene_from_bbox`, `build_scene`, and the CLI.

| Python | CLI | Effect |
| --- | --- | --- |
| `osm_materials=True` | `--osm-materials` | Use tags already present in the OSM data. |
| `worldcover="auto"` | `--worldcover` | Also read public ESA WorldCover tiles. No API key is needed. |
| `worldcover="map.tif"` | `--worldcover map.tif` | Use a single-band uint8 WorldCover raster in EPSG:4326. |

Place the coordinates and optional `terrain` argument before `--worldcover`
because it accepts an optional filename.

```bash
python build_sionna_scene.py 37.5000 37.5200 127.0895 127.1155 --out-dir data/jamsil --worldcover
```

### OSM material selection

[Building tags](https://wiki.openstreetmap.org/wiki/Simple_3D_Buildings) and
[surface tags](https://wiki.openstreetmap.org/wiki/Key:surface) take priority.
Walls and roofs use separate material and color tags. When a material is
missing, the [rules](../src/materials.py) check feature types and specific
phrases in `name`, `name:*` and `official_name`. Unknown material values or
conflicting name hints retain the default profile. Colors affect rendering
only. Check [ITU frequency ranges](https://github.com/NVlabs/sionna-rt/blob/v2.2.1/src/sionna/rt/radio_materials/itu.py)
before changing frequency, especially for ground types (1–10 GHz).

### Land cover and mesh size

ESA WorldCover 2021 v200 classifies land at about 10 m resolution. The
builder samples each cell center and assigns a radio profile and color.
Built-up ground uses concrete (`#898984`). Asphalt roads use `#37393B`
even when OSM segments specify other colors. Default tree, grass, and
water colors are `#385B42`, `#819760`, and `#438094`. Missing online tiles
trigger a warning. Unclassified cells keep the default ground material.

WorldCover targets 10 m spacing over the padded ground, capped at 384
vertices per side. The terrain grid otherwise defaults to 96. Set
`terrain_grid_size=N` or `--terrain-grid-size N` for an `(N-1)²` cell grid.
Matching cells merge on flat ground. In the wider Jamsil example above,
merging reduced the ground mesh from 156,800 triangles (two per cell) to
11,822 while preserving the sampled boundaries. Sloped ground keeps the
elevation grid.

Use local bounds. The builder selects the shorter longitude span across
the antimeridian. Terrain requires SRTM coverage.

## Reference data

Files under `data/` use Git LFS. New scenes need none of these files.
The following commands fetch the reference data in an existing clone.

```bash
git lfs install
git lfs pull
```

## Optional Reference Baseline

The Blender-derived scenes are optional reference baselines for paper figures,
diagnostics, and sanity checks. They are not part of the Pythonic scene-building
scheme. Users can build scenes with `build_sionna_scene.py` without downloading
or opening any `.blend` file.

If reference data are provided separately through Git LFS, place them under the
corresponding `data/<place>/` directory. The Blender converter can then generate
reference Sionna XMLs for comparison:

```bash
python3 blender/convert_scene_for_sionna.py \
  data/ut/ut_raw_blender_no_terrain.xml \
  data/ut/ut_blender_no_terrain.xml \
  --mesh-out-dir data/ut/meshes_sionna_no_terrain

python3 blender/convert_scene_for_sionna.py \
  data/ut/ut_raw_blender_terrain.xml \
  data/ut/ut_blender_terrain.xml \
  --mesh-out-dir data/ut/meshes_sionna_terrain
```

The converter exists to normalize Blender/Mitsuba exports into Sionna-compatible
reference scenes. It is not required for new scene generation.

Compare a generated scene against a Blender-derived reference:

```bash
python3 src/compare.py \
  data/ut/ut_blender_no_terrain.xml \
  data/ut/ut_scenebaker_no_terrain.xml \
  --json data/ut/python_scene_compare.json
```

This comparison is diagnostic. The Blender scene is a useful baseline for
paper-facing comparisons and for finding missing topology, but OSM tags and the
Python implementation are the source of truth for the repository workflow.

## Open the Export in Sionna RT

Open the XML from a Python environment with the RT dependencies installed.
Keep each XML beside the mesh folder it references.

```python
from sionna.rt import load_scene

scene = load_scene("data/ut/ut_scenebaker_no_terrain.xml", merge_shapes=False)
print(len(scene.objects))
```

## Blender Reference Preparation

This section is only for producing or updating the optional reference baseline.
If a Blender reference scene still has OSM roads or paths as curves, run this
inside Blender before exporting it to Mitsuba:

```bash
blender your_scene.blend --background --python blender/blender_prepare_sionna_export.py
```

This converts curve/surface/text objects to meshes, triangulates them, and
applies transforms.

## Notes

The material constants for custom road, vegetation, and water surfaces are
starter values. Tune them for the carrier frequency and environment you want to
model.
