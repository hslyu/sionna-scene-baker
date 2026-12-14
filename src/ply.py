"""Read and write binary PLY meshes."""

from __future__ import annotations

import struct
from pathlib import Path

from typing import TYPE_CHECKING

import numpy as np

if TYPE_CHECKING:
    from .geometry import Mesh


def write_binary_ply(path: Path, mesh: Mesh) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    header = (
        "ply\n"
        "format binary_little_endian 1.0\n"
        f"element vertex {len(mesh.vertices)}\n"
        "property float x\n"
        "property float y\n"
        "property float z\n"
        f"element face {len(mesh.faces)}\n"
        "property list uchar int vertex_indices\n"
        "end_header\n"
    ).encode("ascii")

    with path.open("wb") as f:
        f.write(header)
        for vertex in mesh.vertices:
            f.write(struct.pack("<fff", *vertex))
        for face in mesh.faces:
            f.write(struct.pack("<Biii", 3, *face))


PLY_SCALAR_TYPES = {
    "char": "b",
    "int8": "b",
    "uchar": "B",
    "uint8": "B",
    "short": "h",
    "int16": "h",
    "ushort": "H",
    "uint16": "H",
    "int": "i",
    "int32": "i",
    "uint": "I",
    "uint32": "I",
    "float": "f",
    "float32": "f",
    "double": "d",
    "float64": "d",
}


def read_binary_ply(path: Path, *, read_faces: bool = True) -> tuple[np.ndarray, int | np.ndarray]:
    with path.open("rb") as handle:
        header = []
        while True:
            line = handle.readline()
            if not line:
                raise ValueError(f"{path} ended before PLY header finished")
            decoded = line.decode("ascii").strip()
            header.append(decoded)
            if decoded == "end_header":
                break

        if not header or header[0] != "ply":
            raise ValueError(f"{path} is not a PLY file")
        fmt_line = next((line for line in header if line.startswith("format ")), "")
        if "binary_little_endian" in fmt_line:
            endian = "<"
        elif "binary_big_endian" in fmt_line:
            endian = ">"
        else:
            raise ValueError(f"{path} must be binary PLY, got {fmt_line!r}")

        vertex_count = None
        face_count = 0
        vertex_types = []
        face_count_type = "uchar"
        face_index_type = "int"
        in_vertex = False
        in_face = False
        for line in header:
            parts = line.split()
            if parts[:2] == ["element", "vertex"]:
                vertex_count = int(parts[2])
                in_vertex = True
                in_face = False
            elif parts[:2] == ["element", "face"]:
                face_count = int(parts[2])
                in_vertex = False
                in_face = True
            elif parts[:1] == ["element"]:
                in_vertex = False
                in_face = False
            elif in_vertex and len(parts) >= 3 and parts[0] == "property":
                if parts[1] == "list":
                    raise ValueError(f"{path} has list property in vertex element")
                vertex_types.append(parts[1])
            elif in_face and len(parts) >= 5 and parts[:2] == ["property", "list"]:
                face_count_type = parts[2]
                face_index_type = parts[3]

        if vertex_count is None:
            raise ValueError(f"{path} has no vertex element")
        if len(vertex_types) < 3:
            raise ValueError(f"{path} has fewer than three vertex properties")

        vertex_fmt = endian + "".join(_ply_type(t) for t in vertex_types)
        vertex_step = struct.calcsize(vertex_fmt)
        vertices = np.empty((vertex_count, len(vertex_types)), dtype=np.float64)
        for idx in range(vertex_count):
            vertices[idx] = struct.unpack(vertex_fmt, handle.read(vertex_step))

        if not read_faces:
            return vertices[:, :3], face_count

        count_fmt = endian + _ply_type(face_count_type)
        count_step = struct.calcsize(count_fmt)
        index_type = _ply_type(face_index_type)
        index_step = struct.calcsize(endian + index_type)
        faces = []
        for _ in range(face_count):
            count = struct.unpack(count_fmt, handle.read(count_step))[0]
            data = handle.read(int(count) * index_step)
            indices = struct.unpack(endian + index_type * int(count), data)
            for tri_idx in range(1, int(count) - 1):
                faces.append((indices[0], indices[tri_idx], indices[tri_idx + 1]))

    return vertices[:, :3], np.asarray(faces, dtype=np.int64)


def _ply_type(name: str) -> str:
    try:
        return PLY_SCALAR_TYPES[name]
    except KeyError:
        raise ValueError(f"unsupported PLY scalar type {name!r}") from None
