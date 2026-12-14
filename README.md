# SceneBaker

**From four coordinates to a Sionna RT scene in one Python call.**
SceneBaker downloads OpenStreetMap data, builds 3D meshes, assigns radio
materials, and loads the scene. To switch cities, change the bounds and
rerun the same script. No Blender add-ons or manual XML edits are required.

```python
import scenebaker

# Jamsil, Seoul (south, north, west, east in degrees)
scene = scenebaker.load_scene(37.507, 37.513, 127.098, 127.108)
```

[![Paris demo comparing one SceneBaker call with manual setup in Blender](assets/scenebaker-vs-blender.jpg)](https://hslyu.github.io/assets/videos/scenebaker-linkedin.mp4)

[Watch the Paris comparison (22 s)](https://hslyu.github.io/assets/videos/scenebaker-linkedin.mp4)
· [Paris notebook preview (GIF)](assets/scenebaker-paris.gif)
· [Supported versions](#sionna-rt-compatibility)

## Quick start

**Python 3.10+ · [Sionna RT 2.1.0–2.2.1](docs/usage.md#sionna-rt-compatibility).**
The editable install includes Sionna RT and `rasterio` for WorldCover.

```bash
git clone https://github.com/hslyu/sionna-scene-baker.git
cd sionna-scene-baker
python -m pip install -e .
```

Run the example above from any directory in the same environment.
The call [downloads map data from Overpass](docs/usage.md#map-downloads-and-reuse)
and returns a `sionna.rt.Scene`.
The default scene uses flat ground. Add `terrain=True` for elevation or
`worldcover="auto"` for land cover. You can combine both.

<table>
  <tr><th>Earlier version · OSM</th><th>OSM materials + WorldCover</th></tr>
  <tr>
    <td><img src="assets/jamsil-previous.jpg" alt="Seokchon Lake with uniform ground in the earlier version"></td>
    <td><img src="assets/jamsil-worldcover.jpg" alt="Same view with dark asphalt, tree cover, grass and blue-green water"></td>
  </tr>
</table>

*A wider view of Jamsil with the same camera and lighting. [Map credits](#map-data).*

## How it works

1. **Map to geometry.** SceneBaker projects the map into local meters, extrudes
   buildings, and fits roads to the ground mesh with 1 cm of clearance.
2. **Geometry to materials.** Each feature type has a default radio material.
   OSM tags can refine walls, roofs, and roads. On flat ground, SceneBaker
   merges adjacent WorldCover cells of the same class to reduce mesh size.
   Radio properties are estimates.
3. **Meshes to Sionna.** SceneBaker writes Mitsuba XML and binary PLY files,
   then loads them with `merge_shapes=False`. Pass `out_dir="jamsil"` to keep
   the files. Otherwise they are temporary.

| Option for `load_scene` | Effect |
| --- | --- |
| `terrain=True` | Download missing SRTM elevation tiles and build sloped ground. |
| `osm_materials=True` | Use OSM material and color tags, with conservative name matching for missing materials. |
| `worldcover="auto"` | Enable OSM materials and sample the ESA WorldCover 10 m map (experimental). |
| `worldcover="map.tif"` | Read land cover from a local WorldCover raster. |

## Query the scene

```python
x_min, x_max, y_min, y_max = scenebaker.bounds(scene)
ground_z = scenebaker.height(scene, 0, 0)
roof_or_ground_z = scenebaker.height(scene, 0, 0, buildings=True)
blocked = scenebaker.occupied(scene, 0, 0)
```

The origin is the map center. Coordinates and heights are in meters.

## Export XML and PLY only

For a lightweight build without Sionna RT, run these commands from the
repository root in a separate environment.

```bash
python -m pip install -r requirements.txt
python build_sionna_scene.py 37.507 37.513 127.098 127.108 --out-dir data/jamsil
```

See the [usage guide](docs/usage.md) for offline builds, Overpass errors,
terrain settings, and material rules. Explore the [Python implementation](src/)
or the [Blender reference tools](blender/).

## Sionna RT compatibility

| Tested `sionna-rt` releases | Result |
| --- | --- |
| **2.1.0, 2.2.0, 2.2.1** | **Supported.** Flat ground, terrain, OSM materials, and WorldCover all passed. |
| 1.2.0–2.0.1 | Flat ground and terrain passed. Tagged asphalt fails to load with OSM materials or WorldCover. |
| 1.0.0–1.1.0 | Scene loading failed on material colors. |

The [test conditions and version list](docs/usage.md#sionna-rt-compatibility)
cover all 12 stable standalone RT releases through 2.2.1.

## Map data

Map data © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright).
Land cover © [ESA WorldCover](https://esa-worldcover.org/en/data-access)
project 2021 / Contains modified Copernicus Sentinel data (2021) processed
by ESA WorldCover consortium.

## Citation

If you use SceneBaker in your research, please cite [the paper](https://arxiv.org/abs/2608.04546).

```bibtex
@misc{lyu2026-scenebaker,
      title={SceneBaker: Radio-Ready Scene Generation for Sionna Ray-Tracing},
      author={Hyeonsu Lyu and Minwoo Kim and Sojeong Park and Hyun Jong Yang},
      year={2026},
      eprint={2608.04546},
      archivePrefix={arXiv},
      primaryClass={eess.SP},
      url={https://arxiv.org/abs/2608.04546},
}
```
