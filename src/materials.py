"""Sionna radio material XML definitions."""

from __future__ import annotations

import re
import unicodedata
import xml.etree.ElementTree as ET
from dataclasses import dataclass


def _linear_rgb(color: str) -> str:
    """Convert sRGB hex to linear components for Mitsuba's <rgb>."""
    rgb = [v / 255 for v in bytes.fromhex(color)]
    linear = [v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4 for v in rgb]
    return " ".join(f"{v:.6f}" for v in linear)


MATERIALS = {
    "building_wall": {
        "plugin": "itu-radio-material",
        "itu_type": "concrete",
        "thickness": 0.20,
        "scattering_coefficient": 0.10,
        "xpd_coefficient": 0.00,
    },
    "building_roof": {
        "plugin": "itu-radio-material",
        "itu_type": "concrete",
        "thickness": 0.15,
        "scattering_coefficient": 0.10,
        "xpd_coefficient": 0.00,
    },
    "road": {
        "plugin": "radio-material",
        "relative_permittivity": 3.18,
        "conductivity": 0.003,
        "thickness": 0.05,
        "scattering_coefficient": 0.20,
        "xpd_coefficient": 0.00,
        "color": _linear_rgb("37393b"),
    },
    "vegetation": {
        "plugin": "radio-material",
        "relative_permittivity": 1.50,
        "conductivity": 0.010,
        "thickness": 0.50,
        "scattering_coefficient": 0.60,
        "xpd_coefficient": 0.10,
        "color": _linear_rgb("385b42"),
    },
    "park": {
        "plugin": "radio-material",
        "relative_permittivity": 2.00,
        "conductivity": 0.020,
        "thickness": 0.10,
        "scattering_coefficient": 0.30,
        "xpd_coefficient": 0.00,
        "color": _linear_rgb("819760"),
    },
    "water": {
        "plugin": "radio-material",
        "relative_permittivity": 80.0,
        "conductivity": 0.50,
        "thickness": 0.10,
        "scattering_coefficient": 0.02,
        "xpd_coefficient": 0.00,
        "color": _linear_rgb("438094"),
    },
    "ground": {
        "plugin": "itu-radio-material",
        "itu_type": "medium_dry_ground",
        "thickness": 0.10,
        "scattering_coefficient": 0.30,
        "xpd_coefficient": 0.00,
    },
}


# Only canonical keys from this table and validated hex digits reach XML/PLY IDs.
# The values are Sionna ITU types, or one of our existing custom profiles.
BUILDING_MATERIALS = {
    "concrete": "concrete", "reinforced_concrete": "concrete", "cement_block": "concrete",
    "brick": "brick", "bricks": "brick", "clay_brick": "brick",
    "glass": "glass", "mirror": "glass", "glass_panels": "glass",
    "wood": "wood", "timber": "wood", "log": "wood", "wooden": "wood",
    "plywood": "plywood", "marble": "marble",
    "metal": "metal", "metal_sheet": "metal", "sheet_metal": "metal",
    "steel": "metal", "aluminium": "metal", "aluminum": "metal",
    "copper": "metal", "zinc": "metal", "corrugated_metal": "metal",
    "clay_tiles": "brick", "terracotta": "brick",
}
SURFACES = {
    **BUILDING_MATERIALS,
    "asphalt": "asphalt_concrete", "asphalt_concrete": "asphalt_concrete",
    "concrete:plates": "concrete", "concrete:lanes": "concrete",
    "paving_stones": "concrete", "woodchips": "wood",
    "earth": "medium_dry_ground", "ground": "medium_dry_ground",
    "dirt": "medium_dry_ground", "sand": "very_dry_ground", "mud": "wet_ground",
    "grass": "park", "grass_paver": "park",
}

# Match phrases in their own feature category, never arbitrary substrings
# like "wood" in "Woodland Hall" or "water" in "Water Tower".
BUILDING_NAMES = {
    r"\b(?:greenhouse|glasshouse|gewächshaus|invernadero)\b(?! gas)|유리\s*온실|玻璃[温溫]室": "glass",
    r"\b(?:log cabin|timber house|wooden (?:house|hall))\b|한옥$|목조주택": "wood",
    r"\bbrick (?:house|hall|building)\b|벽돌(?:집|건물)": "brick",
    r"\b(?:metal shed|steel hangar)\b|철제창고": "metal",
}
SURFACE_NAMES = {
    r"\b(?:boardwalk|wooden deck|holzsteg)\b|(?:목재|나무)\s*데크|木道": "wood",
    r"\b(?:lawn|grass field)\b|잔디\s*(?:밭|광장|구장)": "park",
    r"\b(?:sand court|sandpit)\b|모래(?:밭|놀이터)": "very_dry_ground",
    r"\b(?:brick path|brick plaza)\b|벽돌길": "brick",
}
COLORS = {
    "white": "ffffff", "black": "000000", "grey": "808080", "gray": "808080",
    "red": "ff0000", "green": "008000", "blue": "0000ff", "yellow": "ffff00",
    "brown": "a52a2a", "beige": "f5f5dc", "silver": "c0c0c0", "orange": "ffa500",
    "darkgrey": "a9a9a9", "lightgrey": "d3d3d3", "maroon": "800000",
}


@dataclass(frozen=True)
class Material:
    role: str
    kind: str = ""
    color: str = ""

    @property
    def suffix(self) -> str:
        return "".join(f"__{value}" for value in (self.kind, self.color) if value)

    @property
    def id(self) -> str:
        return self.role + self.suffix

    def parameters(self) -> dict[str, float | str]:
        params = MATERIALS[self.role].copy()
        if self.kind in MATERIALS:
            params = MATERIALS[self.kind].copy()
        elif self.kind:
            params.update(plugin="itu-radio-material", itu_type=self.kind)
            for key in ("color", "relative_permittivity", "conductivity"):
                params.pop(key, None)
        if self.color:
            params["color"] = _linear_rgb(self.color)
        elif self.role == "road" and self.kind == "asphalt_concrete":
            # Keep tagged asphalt as dark as adjoining untagged roads.
            params["color"] = MATERIALS["road"]["color"]
        return params


# WorldCover 2021 v200 classes. The surface profiles are proxies, not measurements.
# Unmapped pixels (including snow/ice) keep the original ground material.
LAND_COVER = {
    10: Material("ground", "vegetation"),             # tree cover
    20: Material("ground", "vegetation", "80964c"),   # shrubland
    30: Material("ground", "park"),                   # grassland
    40: Material("ground", "park", "b5af61"),         # cropland
    50: Material("ground", "concrete", "898984"),     # built-up, lighter than the asphalt roads
    60: Material("ground", "very_dry_ground", "c6b291"),
    80: Material("ground", "water"),
    90: Material("ground", "wet_ground", "629d88"),
    95: Material("ground", "wet_ground", "397f68"),   # mangroves
    100: Material("ground", "park", "b0b581"),        # moss and lichen
}


def _color(value: str) -> str:
    value = value.strip().casefold()
    if re.fullmatch(r"#[0-9a-f]{3}", value):
        return "".join(c * 2 for c in value[1:])
    if re.fullmatch(r"#[0-9a-f]{6}", value):
        return value[1:]
    return COLORS.get(value, "")


def _name_hint(role: str, tags: dict[str, str]) -> str:
    building = role in {"building_wall", "building_roof"}
    rules = BUILDING_NAMES if building else SURFACE_NAMES
    if building and (tags.get("building:part") or tags.get("building")) == "greenhouse":
        return "glass"
    # Conflicting labels in different languages are weak evidence.
    hints = set()
    for key, value in tags.items():
        if key not in {"name", "official_name"} and not key.startswith("name:"):
            continue
        name = " ".join(unicodedata.normalize("NFKC", value).casefold().split())
        hints.update(kind for pattern, kind in rules.items() if re.search(pattern, name))
    if len(hints) != 1:
        return ""
    kind = hints.pop()
    if kind == "park" and tags.get("highway") and tags.get("area") != "yes":
        return ""  # Lawn Road is not evidence of a grass surface.
    # A brick/wooden building name says little about the roof.
    return kind if role != "building_roof" or kind == "glass" else ""


def material_for_tags(role: str, tags: dict[str, str]) -> Material:
    if role == "building_roof":
        keys, prefix = ("roof:material",), "roof:"
    elif role == "building_wall":
        keys, prefix = ("building:material", "facade:material", "material"), "building:"
    else:
        keys, prefix = ("surface", "material"), ""

    raw = next((tags[k].strip().casefold() for k in keys if tags.get(k, "").strip()), "")
    color = _color(tags.get(prefix + "colour") or tags.get(prefix + "color", ""))
    if role == "water":
        return Material(role, color=color)

    # Ambiguous/unsupported explicit values should not turn into name guesses.
    lookup = BUILDING_MATERIALS if prefix else SURFACES
    kind = lookup.get(re.sub(r"[ -]+", "_", raw), "")
    if not raw:
        kind = _name_hint(role, tags)
    if role == "road" and kind == "asphalt_concrete":
        color = ""  # Use one asphalt color even across differently tagged segments.
    return Material(role, kind, color)


def material_for_mesh(mesh_name: str) -> str:
    mesh_name = mesh_name.partition("__")[0]
    if "water" in mesh_name:
        return "water"
    if "vegetation" in mesh_name or "forest" in mesh_name:
        return "vegetation"
    if "areas_park" in mesh_name:
        return "park"
    if "road" in mesh_name or "path" in mesh_name or "areas_" in mesh_name:
        return "road"
    if "roof" in mesh_name:
        return "building_roof"
    if "building" in mesh_name:
        return "building_wall"
    return "ground"


def make_material_xml(material_id: str, params: dict[str, float | str]) -> ET.Element:
    bsdf = ET.Element("bsdf", {"type": str(params["plugin"]), "id": f"mat-{material_id}"})
    if params["plugin"] == "itu-radio-material":
        ET.SubElement(bsdf, "string", {"name": "type", "value": str(params["itu_type"])})
        keys = ("thickness", "scattering_coefficient", "xpd_coefficient")
    else:
        keys = (
            "relative_permittivity",
            "conductivity",
            "thickness",
            "scattering_coefficient",
            "xpd_coefficient",
        )
    for key in keys:
        ET.SubElement(bsdf, "float", {"name": key, "value": str(params[key])})
    if "color" in params:
        ET.SubElement(bsdf, "rgb", {"name": "color", "value": str(params["color"])})
    return bsdf
