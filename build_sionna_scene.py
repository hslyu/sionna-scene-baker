#!/usr/bin/env python3
"""Build a Sionna-ready scene from a latitude/longitude bounding box."""

from __future__ import annotations

import argparse

from src.cli import add_bbox_options, bbox


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Download OSM data for a bbox and generate a Sionna-ready scene.",
    )
    add_bbox_options(parser)
    bbox(parser.parse_args())


if __name__ == "__main__":
    main()
