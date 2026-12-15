<p align="center">
  <img src="assets/scenebaker-title.svg" alt="SceneBaker" width="280"><br>
  <em>A complete pythonic scene baker for Sionna ray-tracing</em>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/CI_build-pass-238636" alt="CI build passed">
  <img src="https://img.shields.io/badge/Ruff-pass-238636" alt="Ruff passed">
  <img src="https://img.shields.io/badge/Sionna_RT-2.1.0%E2%80%932.2.1-0969da" alt="Sionna RT 2.1.0–2.2.1">
</p>

[![SceneBaker and Blender workflows side by side. Watch the Paris demo.](assets/scenebaker-vs-blender.jpg)](https://hslyu.github.io/assets/videos/scenebaker-linkedin.mp4)

## Quick start

```python
import scenebaker

# Jamsil, Seoul (south, north, west, east in degrees)
scene = scenebaker.load_scene(37.507, 37.513, 127.098, 127.108)
```

This call downloads OpenStreetMap data and returns a `sionna.rt.Scene`
with 3D meshes and radio materials.

<table>
  <tr><th>OSM with uniform ground</th><th>OSM materials + WorldCover</th></tr>
  <tr>
    <td><img src="assets/jamsil-previous.jpg" alt="Seokchon Lake with uniform ground in the earlier version"></td>
    <td><img src="assets/jamsil-worldcover.jpg" alt="Seokchon Lake with asphalt, trees, grass, and water"></td>
  </tr>
</table>

## Installation

Use **Python 3.10+**. The install command below includes **Sionna RT 2.1.0–2.2.1**
(`sionna-rt`), `rasterio` for WorldCover, and the [builder dependencies](requirements.txt).

```bash
git clone https://github.com/hslyu/sionna-scene-baker.git
cd sionna-scene-baker
python -m pip install -e .
```

## Scene options

| Option for `load_scene` | Effect |
| --- | --- |
| `terrain=True` | Download missing SRTM elevation tiles and build sloped ground. |
| `osm_materials=True` | Use OSM material and color tags, with conservative name matching for missing materials. |
| `worldcover="auto"` | Enable OSM materials and sample the ESA WorldCover 10 m map (experimental). |
| `worldcover="map.tif"` | Read land cover from a local WorldCover raster. |

```python
import scenebaker

scene = scenebaker.load_scene(37.507, 37.513, 127.098, 127.108, terrain=True, osm_materials=True)
```

## Scene queries

Use the `scene` from Quick start to query bounds, heights, and obstacles in
local coordinates measured in meters.

```python
x_min, x_max, y_min, y_max = scenebaker.bounds(scene)
ground_z = scenebaker.height(scene, 0, 0)
roof_or_ground_z = scenebaker.height(scene, 0, 0, buildings=True)
blocked = scenebaker.occupied(scene, 0, 0)
```

## XML/PLY export

To export scene files without installing Sionna RT, run these commands from
the repository root.

```bash
python -m pip install -r requirements.txt
python build_sionna_scene.py 37.507 37.513 127.098 127.108 --out-dir data/jamsil
```

The command writes Mitsuba XML and its PLY meshes to `data/jamsil`.
See the [usage guide](docs/usage.md) for offline builds.

## Map data

Map data © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright).
Land cover © [ESA WorldCover](https://esa-worldcover.org/en/data-access)
project 2021 / Contains modified Copernicus Sentinel data (2021) processed
by ESA WorldCover consortium.

## Citation

If you use SceneBaker in your research, please cite [the paper](https://arxiv.org/abs/2608.04546)!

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
