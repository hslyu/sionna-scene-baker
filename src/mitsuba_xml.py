"""Mitsuba XML writer for Sionna scenes."""

from __future__ import annotations

import os
import xml.etree.ElementTree as ET
from pathlib import Path

from .geometry import Mesh
from .materials import MATERIALS, make_material_xml, material_for_mesh


def _shape_id(base: str) -> str:
    if base == "Plane":
        return "py_ground"
    if base.startswith("map_osm_"):
        base = base.removeprefix("map_osm_").replace("-", "_")
    return f"py_{base}"


def use_face_normals(mesh_name: str) -> bool:
    return "building" in mesh_name or "roof" in mesh_name


def write_scene_xml(xml_path: Path, mesh_dir: Path, meshes: dict[str, Mesh]) -> None:
    xml_path.parent.mkdir(parents=True, exist_ok=True)
    root = ET.Element("scene", {"version": "3.0.0"})
    ET.SubElement(root, "integrator", {"type": "path"})
    materials = MATERIALS.copy()
    names = sorted(meshes)
    for name in names:
        material = meshes[name].material
        if material is not None:
            materials[material.id] = material.parameters()
    for material_id, params in materials.items():
        root.append(make_material_xml(material_id, params))

    for mesh_name in names:
        material = meshes[mesh_name].material
        base, separator, suffix = mesh_name.partition("__")
        mesh_path = mesh_dir / f"{mesh_name}.ply"
        shape = ET.SubElement(root, "shape", {
            "type": "ply",
            "id": _shape_id(base) + separator + suffix,
        })
        ET.SubElement(shape, "string", {
            "name": "filename",
            "value": Path(os.path.relpath(mesh_path, xml_path.parent)).as_posix(),
        })
        ET.SubElement(shape, "boolean", {
            "name": "face_normals",
            "value": str(use_face_normals(mesh_name)).lower(),
        })
        ET.SubElement(shape, "ref", {
            "id": f"mat-{material.id if material else material_for_mesh(mesh_name)}",
            "name": "bsdf",
        })

    ET.indent(root, space="    ")
    ET.ElementTree(root).write(xml_path, encoding="utf-8", xml_declaration=True)
