#!/usr/bin/env python3
"""
Generate a QR code for a Ground Control Point (GCP).
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import gcp_qr_core as core


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Generate a QR code for a Ground Control Point (GCP)."
    )
    parser.add_argument("--code", default=core.DEFAULT_CODE, help="GCP point code.")
    parser.add_argument(
        "--mode",
        choices=("json", "maps-url"),
        default=core.DEFAULT_MODE,
        help="QR content mode: JSON GCP payload or Google Maps URL.",
    )
    parser.add_argument(
        "--input-crs",
        choices=("wgs84", "vn2000"),
        default="wgs84",
        help="Coordinate input CRS. Google Maps output is always WGS84 lat/long.",
    )
    parser.add_argument("--lat", default=core.DEFAULT_LAT, help="WGS84 latitude.")
    parser.add_argument(
        "--long",
        "--lon",
        "--lng",
        dest="long",
        default=core.DEFAULT_LONG,
        help="WGS84 longitude.",
    )
    parser.add_argument(
        "--vn2000-easting",
        help="VN-2000 projected easting in meters, often called Y in local documents.",
    )
    parser.add_argument(
        "--vn2000-northing",
        help="VN-2000 projected northing in meters, often called X in local documents.",
    )
    parser.add_argument(
        "--source-epsg",
        help="Exact source EPSG code for the VN-2000 projected CRS, for example EPSG:3405.",
    )
    parser.add_argument(
        "--vn2000-central-meridian",
        help="Central meridian for custom VN-2000 Transverse Mercator conversion.",
    )
    parser.add_argument(
        "--vn2000-scale",
        default=str(core.DEFAULT_VN2000_SCALE),
        help="Scale factor for custom VN-2000 Transverse Mercator conversion.",
    )
    parser.add_argument(
        "--vn2000-false-easting",
        default=str(core.DEFAULT_VN2000_FALSE_EASTING),
        help="False easting for custom VN-2000 Transverse Mercator conversion.",
    )
    parser.add_argument(
        "--vn2000-false-northing",
        default=str(core.DEFAULT_VN2000_FALSE_NORTHING),
        help="False northing for custom VN-2000 Transverse Mercator conversion.",
    )
    parser.add_argument(
        "-o",
        "--output",
        default=core.DEFAULT_OUTPUT,
        help="Output QR image path.",
    )
    parser.add_argument(
        "--output-format",
        choices=("auto", "png", "pdf"),
        default=core.DEFAULT_OUTPUT_FORMAT,
        help="Output file format. Auto uses .pdf extension for PDF, otherwise PNG.",
    )
    parser.add_argument(
        "--icon-pdf",
        default=str(core.DEFAULT_ICON_PDF),
        help="PDF file used as the QR center logo.",
    )
    parser.add_argument(
        "--qr-size",
        type=int,
        default=None,
        help=(
            "Output QR width and height in pixels. Defaults to 1400 for PNG; "
            "for PDF it is calculated from --print-size-mm and --dpi."
        ),
    )
    parser.add_argument(
        "--print-size-mm",
        type=float,
        default=core.DEFAULT_PRINT_SIZE_MM,
        help="Printed QR width and height in millimeters when exporting PDF.",
    )
    parser.add_argument(
        "--dpi",
        type=int,
        default=core.DEFAULT_DPI,
        help="Render resolution used for PDF export.",
    )
    parser.add_argument(
        "--logo-ratio",
        type=float,
        default=core.DEFAULT_LOGO_RATIO,
        help="Center logo width as a ratio of QR width.",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    output_path = Path(args.output)
    output_format = core.resolve_output_format(output_path, args.output_format)
    qr_size = core.resolve_qr_size(output_format, args.qr_size, args.print_size_mm, args.dpi)

    try:
        core.validate_output_settings(qr_size, args.print_size_mm, args.dpi, args.logo_ratio)
        lat, long = core.resolve_wgs84_coordinates(
            input_crs=args.input_crs,
            lat=args.lat,
            long=args.long,
            vn2000_easting=args.vn2000_easting,
            vn2000_northing=args.vn2000_northing,
            source_epsg=args.source_epsg,
            vn2000_central_meridian=args.vn2000_central_meridian,
            vn2000_scale=args.vn2000_scale,
            vn2000_false_easting=args.vn2000_false_easting,
            vn2000_false_northing=args.vn2000_false_northing,
        )
        qr_text = core.build_qr_content(args.mode, args.code, lat, long)
        logo = core.render_pdf_logo(Path(args.icon_pdf), round(qr_size * args.logo_ratio))
        qr_image = core.build_qr_image(qr_text, logo, qr_size, args.logo_ratio)
        core.save_qr_image(qr_image, output_path, output_format, args.dpi)
    except (RuntimeError, ValueError) as exc:
        print(f"Invalid input: {exc}", file=sys.stderr)
        return 2

    print(f"Created QR: {output_path}")
    print(f"Output format: {output_format.upper()}")
    if args.input_crs == "vn2000":
        print(f"Converted WGS84: {lat},{long}")
    if output_format == "pdf":
        print(f"Print size: {args.print_size_mm:g} mm at {args.dpi} DPI")
    print("QR content:")
    print(qr_text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
