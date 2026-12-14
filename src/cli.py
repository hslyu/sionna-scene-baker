"""Command-line interface for Python-only Sionna scene generation."""

from __future__ import annotations

import argparse
import math
import shutil
import tempfile
import weakref
import xml.etree.ElementTree as ET
from pathlib import Path

from .geometry import (
    ROAD_GROUPS,
    build_scene_meshes,
    ground_square_bounds,
    is_building,
    is_pedestrian_area,
    is_pedestrian_area_tags,
    is_water,
    terrain_vertices,
)
from .mitsuba_xml import write_scene_xml
from .osm_reader import read_osm
from .overpass import DEFAULT_OVERPASS_URL, download_osm
from .ply import read_binary_ply, write_binary_ply
from .projection import longitude_bounds, projection_from_bounds
from .scene_utils import register
from .terrain import TerrainModel, ensure_hgt_tiles
from .worldcover import read_worldcover


def build_scene(
    *,
    osm_path: Path,
    out_xml: Path,
    mesh_dir: Path,
    terrain_enabled: bool = False,
    terrain_dir: Path | None = None,
    clean: bool = True,
    ground_z: float = -0.8,
    road_z: float | None = None,
    area_z: float = 0.0,
    water_z: float = 0.2,
    vegetation_z: float = 0.0,
    vegetation_height: float = 0.5,
    min_ground_half_width: float = 700.0,
    terrain_grid_size: int | None = None,
    terrain_vegetation_clearance: float = 0.0,
    osm_materials: bool = False,
    worldcover: str | Path | None = None,
) -> None:
    osm_path, out_xml, mesh_dir = map(Path, (osm_path, out_xml, mesh_dir))
    if terrain_dir is not None:
        terrain_dir = Path(terrain_dir)
    if worldcover is not None and (not isinstance(worldcover, (str, Path)) or worldcover == ""):
        raise ValueError('worldcover must be None, "auto", or a path to a WorldCover raster')
    osm = read_osm(osm_path)
    projection = projection_from_bounds(*osm.bounds)
    bounds = ground_square_bounds(osm, projection, min_ground_half_width)
    if terrain_grid_size is None:
        # Match the source resolution for local scenes, bounding work on large maps.
        terrain_grid_size = 96 if worldcover is None else min(384, math.ceil((bounds[2] - bounds[0]) / 10) + 1)
    terrain = None
    if terrain_enabled:
        terrain_dir = terrain_dir or osm_path.parent.parent / "terrain"
        corners = [projection.unproject(x, y) for x in bounds[::2] for y in bounds[1::2]]
        south, west, north, east = terrain_download_bounds(osm, corners, include_roads=road_z is not None)
        ensure_hgt_tiles(
            terrain_dir,
            south=south,
            west=west,
            north=north,
            east=east,
            projection=projection,
            margin_m=min_ground_half_width if road_z is not None else 0.0,
        )
        terrain = TerrainModel.from_directory(
            terrain_dir,
            projection,
            center_lat=projection.lat0,
            center_lon=projection.lon0,
        )
        reference_ground = mesh_dir.parent / "meshes_sionna_terrain" / "terrain_ground.ply"
        if reference_ground.exists():
            terrain.base_elevation = terrain_ground_mean_z(
                osm,
                projection,
                terrain,
                ground_z=ground_z,
                min_ground_half_width=min_ground_half_width,
                grid_size=terrain_grid_size,
            ) - ply_mean_z(reference_ground)
            print(f"Aligned terrain ground height to {reference_ground}")

    ground_cover = None
    if worldcover is not None:
        ground_cover = read_worldcover(worldcover, projection, bounds, terrain_grid_size)

    meshes = build_scene_meshes(
        osm,
        projection,
        ground_z=ground_z,
        road_z=road_z,
        area_z=area_z,
        water_z=water_z,
        vegetation_z=vegetation_z + (terrain_vegetation_clearance if terrain_enabled else 0.0),
        vegetation_height=vegetation_height,
        min_ground_half_width=min_ground_half_width,
        terrain=terrain,
        terrain_grid_size=terrain_grid_size,
        osm_materials=osm_materials or worldcover is not None,
        ground_cover=ground_cover,
    )
    old_meshes = _scene_mesh_paths(out_xml, mesh_dir) if clean else set()
    mesh_dir.mkdir(parents=True, exist_ok=True)
    for name, mesh in meshes.items():
        write_binary_ply(mesh_dir / f"{name}.ply", mesh)

    write_scene_xml(out_xml, mesh_dir, meshes)
    for path in old_meshes - set(meshes):
        (mesh_dir / f"{path}.ply").unlink(missing_ok=True)
    print(f"Wrote {out_xml}")
    print(f"Wrote {len(meshes)} meshes to {mesh_dir}")
    for name in sorted(meshes):
        mesh = meshes[name]
        print(f"  {name}: vertices={len(mesh.vertices)} faces={len(mesh.faces)}")


def _scene_mesh_paths(xml: Path, mesh_dir: Path) -> set[str]:
    """Limit stale mesh cleanup to files referenced by the previous export."""
    if not xml.is_file():
        return set()
    try:
        root = ET.parse(xml).getroot()
    except ET.ParseError:
        return set()
    directory = mesh_dir.resolve()
    paths = (xml.parent / node.attrib["value"]
             for node in root.findall("shape[@type='ply']/string[@name='filename'][@value]"))
    return {path.stem for path in paths if path.suffix == ".ply" and path.parent.resolve() == directory}


def terrain_ground_mean_z(
    osm,
    projection,
    terrain: TerrainModel,
    *,
    ground_z: float,
    min_ground_half_width: float,
    grid_size: int,
) -> float:
    bounds = ground_square_bounds(osm, projection, min_ground_half_width)
    vertices = terrain_vertices(bounds, terrain, ground_z, max(2, grid_size))
    return sum(vertex[2] for vertex in vertices) / len(vertices)


def terrain_download_bounds(osm, corners=(), *, include_roads: bool = True) -> tuple[float, float, float, float]:
    # Vegetation, parks and ground-following roads are clipped before sampling.
    lats = [osm.bounds[0], osm.bounds[2], *(lat for lat, _ in corners)]
    lons = [osm.bounds[1], osm.bounds[3], *(lon for _, lon in corners)]

    def add_way_nodes(way) -> None:
        for ref in way.node_refs:
            node = osm.nodes.get(ref)
            if node is not None:
                lats.append(node.lat)
                lons.append(node.lon)

    for relation in osm.relations:
        if (
            is_building(relation.tags)
            or is_water(relation.tags)
            or is_pedestrian_area_tags(relation.tags)
        ):
            for member in relation.members:
                if member.member_type == "way":
                    way = osm.ways.get(member.ref)
                    if way is not None:
                        add_way_nodes(way)

    for way in osm.ways.values():
        if (
            is_building(way.tags)
            or is_water(way.tags)
            or is_pedestrian_area(way)
            or (include_roads and way.tags.get("highway") in ROAD_GROUPS)
        ):
            add_way_nodes(way)

    west, east = longitude_bounds(lons)
    return min(lats), west, max(lats), east


def ply_mean_z(path: Path) -> float:
    vertices, _ = read_binary_ply(path, read_faces=False)
    return sum(map(float, vertices[:, 2])) / len(vertices)


def _build_options(args: argparse.Namespace) -> dict:
    keys = (
        "terrain_dir",
        "clean",
        "ground_z",
        "road_z",
        "area_z",
        "water_z",
        "vegetation_z",
        "vegetation_height",
        "min_ground_half_width",
        "terrain_grid_size",
        "terrain_vegetation_clearance",
        "osm_materials",
        "worldcover",
    )
    return {key: getattr(args, key) for key in keys}


def build(args: argparse.Namespace) -> None:
    build_scene(
        osm_path=args.osm,
        out_xml=args.out_xml,
        mesh_dir=args.out_mesh_dir,
        terrain_enabled=args.terrain,
        **_build_options(args),
    )


def bbox(args: argparse.Namespace) -> None:
    build_scene_from_bbox(
        args.lat_min,
        args.lat_max,
        args.lon_min,
        args.lon_max,
        terrain=args.terrain or args.terrain_mode == "terrain",
        out_dir=args.out_dir,
        reuse_osm=args.reuse_osm,
        overpass_url=args.overpass_url,
        overpass_timeout=args.overpass_timeout,
        **_build_options(args),
    )


def build_scene_from_bbox(
    lat_min: float,
    lat_max: float,
    lon_min: float,
    lon_max: float,
    *,
    terrain: bool | str = False,
    out_dir: Path = Path("data/custom"),
    reuse_osm: bool = False,
    overpass_url: str = DEFAULT_OVERPASS_URL,
    overpass_timeout: int = 180,
    terrain_dir: Path | None = None,
    clean: bool = True,
    ground_z: float = -0.8,
    road_z: float | None = None,
    area_z: float = 0.0,
    water_z: float = 0.2,
    vegetation_z: float = 0.0,
    vegetation_height: float = 0.5,
    min_ground_half_width: float = 700.0,
    terrain_grid_size: int | None = None,
    terrain_vegetation_clearance: float = 0.0,
    osm_materials: bool = False,
    worldcover: str | Path | None = None,
) -> Path:
    south, north = sorted((lat_min, lat_max))
    terrain_enabled = terrain == "terrain" or terrain is True
    out_dir = Path(out_dir)
    scene_prefix = out_dir.name or "scene"
    terrain_suffix = "terrain" if terrain_enabled else "no_terrain"
    osm_path = out_dir / "osm" / "map.osm"
    mesh_dir = out_dir / ("meshes_python_terrain" if terrain_enabled else "meshes_python")
    out_xml = out_dir / f"{scene_prefix}_scenebaker_{terrain_suffix}.xml"
    terrain_dir = Path(terrain_dir) if terrain_dir is not None else out_dir / "terrain"

    if not reuse_osm or not osm_path.exists():
        if not (-90 <= south < north <= 90 and -180 <= lon_min <= 180 and -180 <= lon_max <= 180):
            raise ValueError("Expected valid geographic bounds in degrees")
        west, east = longitude_bounds([lon_min, lon_max])
        if west == east or west - east == 360:
            raise ValueError("Longitude bounds must span a nonzero distance")
        print(f"Downloading OSM to {osm_path}")
        download_osm(
            osm_path,
            south=south,
            west=west,
            north=north,
            east=east,
            overpass_url=overpass_url,
            timeout=overpass_timeout,
        )
    else:
        print(f"Using existing OSM: {osm_path}")

    build_scene(
        osm_path=osm_path,
        out_xml=out_xml,
        mesh_dir=mesh_dir,
        terrain_enabled=terrain_enabled,
        terrain_dir=terrain_dir,
        clean=clean,
        ground_z=ground_z,
        road_z=road_z,
        area_z=area_z,
        water_z=water_z,
        vegetation_z=vegetation_z,
        vegetation_height=vegetation_height,
        min_ground_half_width=min_ground_half_width,
        terrain_grid_size=terrain_grid_size,
        terrain_vegetation_clearance=terrain_vegetation_clearance,
        osm_materials=osm_materials,
        worldcover=worldcover,
    )
    return out_xml


def load_scene(
    lat_min: float,
    lat_max: float,
    lon_min: float,
    lon_max: float,
    terrain: bool | str = False,
    *,
    out_dir: Path | None = None,
    reuse_osm: bool = False,
    overpass_url: str = DEFAULT_OVERPASS_URL,
    overpass_timeout: int = 180,
    merge_shapes: bool = False,
    terrain_dir: Path | None = None,
    clean: bool = True,
    ground_z: float = -0.8,
    road_z: float | None = None,
    area_z: float = 0.0,
    water_z: float = 0.2,
    vegetation_z: float = 0.0,
    vegetation_height: float = 0.5,
    min_ground_half_width: float = 700.0,
    terrain_grid_size: int | None = None,
    terrain_vegetation_clearance: float = 0.0,
    osm_materials: bool = False,
    worldcover: str | Path | None = None,
):
    try:
        from sionna.rt import load_scene as sionna_load_scene
    except ImportError as exc:  # pragma: no cover - depends on optional Sionna install
        raise ImportError("scenebaker.load_scene requires sionna-rt (pip install sionna-rt)") from exc

    temp_out_dir = None
    if out_dir is None:
        temp_out_dir = Path(tempfile.mkdtemp(prefix="sionna-scene-baker-"))
        out_dir = temp_out_dir

    try:
        scene_xml = build_scene_from_bbox(
            lat_min,
            lat_max,
            lon_min,
            lon_max,
            terrain=terrain,
            out_dir=out_dir,
            reuse_osm=reuse_osm,
            overpass_url=overpass_url,
            overpass_timeout=overpass_timeout,
            terrain_dir=terrain_dir,
            clean=clean,
            ground_z=ground_z,
            road_z=road_z,
            area_z=area_z,
            water_z=water_z,
            vegetation_z=vegetation_z,
            vegetation_height=vegetation_height,
            min_ground_half_width=min_ground_half_width,
            terrain_grid_size=terrain_grid_size,
            terrain_vegetation_clearance=terrain_vegetation_clearance,
            osm_materials=osm_materials,
            worldcover=worldcover,
        )
        scene = sionna_load_scene(str(scene_xml), merge_shapes=merge_shapes)
        register(scene, scene_xml)
    except Exception:
        if temp_out_dir is not None:
            shutil.rmtree(temp_out_dir, ignore_errors=True)
        raise
    if temp_out_dir is not None:
        _cleanup_with_scene(scene, temp_out_dir)
    return scene


def _cleanup_with_scene(scene, path: Path) -> None:
    try:
        weakref.finalize(scene, shutil.rmtree, path, ignore_errors=True)
    except TypeError:
        try:
            scene._scenebaker_temp_dir = _TempSceneFiles(path)
        except AttributeError:
            pass


class _TempSceneFiles:
    def __init__(self, path: Path) -> None:
        self.path = path

    def __del__(self) -> None:
        try:
            shutil.rmtree(self.path, ignore_errors=True)
        except Exception:
            pass


def add_build_options(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--ground-z", type=float, default=-0.8)
    parser.add_argument("--road-z", type=float, help="Override road Z in meters (default: follow ground + 0.01 m)")
    parser.add_argument("--area-z", type=float, default=0.0)
    parser.add_argument("--water-z", type=float, default=0.2)
    parser.add_argument("--vegetation-z", type=float, default=0.0)
    parser.add_argument("--vegetation-height", type=float, default=0.5)
    parser.add_argument("--min-ground-half-width", type=float, default=700.0)
    parser.add_argument("--terrain", action="store_true")
    parser.add_argument("--terrain-dir", type=Path)
    parser.add_argument("--terrain-grid-size", type=int,
                        help="Grid vertices per side (default: 96, or ~10 m spacing up to 384 with WorldCover)")
    parser.add_argument("--terrain-vegetation-clearance", type=float, default=0.0)
    parser.add_argument("--osm-materials", action="store_true",
                        help="Use OSM materials, colors and conservative name hints")
    parser.add_argument("--worldcover", nargs="?", const="auto", metavar="auto|FILE",
                        help="Experimental ESA WorldCover ground grid (also enables --osm-materials)")
    parser.add_argument("--no-clean", action="store_false", dest="clean",
                        help="Keep meshes from the previous export that are no longer referenced")
    parser.set_defaults(clean=True)


def add_bbox_options(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("lat_min", type=float)
    parser.add_argument("lat_max", type=float)
    parser.add_argument("lon_min", type=float)
    parser.add_argument("lon_max", type=float)
    parser.add_argument("terrain_mode", nargs="?", choices=("terrain",))
    parser.add_argument("--out-dir", type=Path, default=Path("data/custom"))
    parser.add_argument("--reuse-osm", action="store_true")
    parser.add_argument("--overpass-url", default=DEFAULT_OVERPASS_URL)
    parser.add_argument("--overpass-timeout", type=int, default=180)
    add_build_options(parser)


def main() -> None:
    parser = argparse.ArgumentParser()
    subparsers = parser.add_subparsers(dest="command", required=True)

    build_parser = subparsers.add_parser("build")
    build_parser.add_argument("--osm", type=Path, default=Path("data/custom/osm/map.osm"))
    build_parser.add_argument("--out-xml", type=Path, default=Path("data/custom/custom_scenebaker_no_terrain.xml"))
    build_parser.add_argument("--out-mesh-dir", type=Path, default=Path("data/custom/meshes_python"))
    add_build_options(build_parser)
    build_parser.set_defaults(func=build)

    bbox_parser = subparsers.add_parser("bbox")
    add_bbox_options(bbox_parser)
    bbox_parser.set_defaults(func=bbox)

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
