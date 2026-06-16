#!/usr/bin/env python3
"""
Generate a QR code for a Ground Control Point (GCP).

Payload schema:
{"Type":"GCP","Code":"2025/DC2-08","Lat":"21.47672","Long":"106.11277"}

Google Maps URL schema:
https://maps.google.com/local?q=21.47672,106.11277
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

try:
    import qrcode
    from PIL import Image
    from qrcode.constants import ERROR_CORRECT_H
except ModuleNotFoundError as exc:
    missing = exc.name or "required package"
    print(
        f"Missing Python package: {missing}\n"
        "Install dependencies with:\n"
        "  python3 -m pip install -r requirements.txt",
        file=sys.stderr,
    )
    raise SystemExit(1) from exc


DEFAULT_CODE = "2025/DC2-08"
DEFAULT_LAT = "21.47672"
DEFAULT_LONG = "106.11277"
DEFAULT_ICON_PDF = "gcp_bnn-mt.pdf"
DEFAULT_OUTPUT = "qr_gcp.png"
DEFAULT_QR_SIZE = 1400
DEFAULT_LOGO_RATIO = 0.22
DEFAULT_MODE = "json"
DEFAULT_OUTPUT_FORMAT = "auto"
DEFAULT_PRINT_SIZE_MM = 100.0
DEFAULT_DPI = 600


def contain_in_square(image: Image.Image, size: int) -> Image.Image:
    image = image.convert("RGBA")
    image.thumbnail((size, size), Image.Resampling.LANCZOS)

    square = Image.new("RGBA", (size, size), (255, 255, 255, 0))
    square.alpha_composite(image, ((size - image.width) // 2, (size - image.height) // 2))
    return square


def render_pdf_logo(pdf_path: Path, size: int) -> Image.Image:
    if not pdf_path.exists():
        raise RuntimeError(f"PDF logo file not found: {pdf_path}")

    try:
        import fitz
    except ModuleNotFoundError as exc:
        raise RuntimeError("PyMuPDF is not installed") from exc

    with fitz.open(pdf_path) as document:
        if document.page_count == 0:
            raise RuntimeError(f"{pdf_path} has no pages")
        page = document.load_page(0)
        scale = size / max(page.rect.width, page.rect.height)
        pixmap = page.get_pixmap(matrix=fitz.Matrix(scale, scale), alpha=True)
        image = Image.frombytes(
            "RGBA", (pixmap.width, pixmap.height), pixmap.samples
        )
    return contain_in_square(image, size)


def validate_coordinates(lat: str, long: str) -> None:
    lat_value = float(lat)
    long_value = float(long)

    if not -90 <= lat_value <= 90:
        raise ValueError("Latitude must be between -90 and 90.")
    if not -180 <= long_value <= 180:
        raise ValueError("Longitude must be between -180 and 180.")


def build_payload(code: str, lat: str, long: str) -> dict[str, str]:
    validate_coordinates(lat, long)

    return {
        "Type": "GCP",
        "Code": code,
        "Lat": lat,
        "Long": long,
    }


def build_maps_url(lat: str, long: str) -> str:
    validate_coordinates(lat, long)
    return f"https://maps.google.com/local?q={lat},{long}"


def build_qr_content(mode: str, code: str, lat: str, long: str) -> str:
    if mode == "maps-url":
        return build_maps_url(lat, long)

    payload = build_payload(code, lat, long)
    return json.dumps(payload, ensure_ascii=False, separators=(",", ":"))


def build_qr_with_logo(
    qr_text: str,
    logo: Image.Image,
    qr_size: int,
    logo_ratio: float,
) -> Image.Image:
    qr = qrcode.QRCode(
        version=None,
        error_correction=ERROR_CORRECT_H,
        box_size=20,
        border=4,
    )
    qr.add_data(qr_text)
    qr.make(fit=True)

    qr_image = qr.make_image(fill_color="black", back_color="white").convert("RGBA")
    qr_image = qr_image.resize((qr_size, qr_size), Image.Resampling.NEAREST)

    logo_size = round(qr_size * logo_ratio)
    logo = contain_in_square(logo, logo_size)

    padding = round(logo_size * 0.12)
    logo_background = Image.new(
        "RGBA",
        (logo_size + padding * 2, logo_size + padding * 2),
        (255, 255, 255, 255),
    )
    qr_image.alpha_composite(
        logo_background,
        (
            (qr_size - logo_background.width) // 2,
            (qr_size - logo_background.height) // 2,
        ),
    )
    qr_image.alpha_composite(
        logo,
        ((qr_size - logo.width) // 2, (qr_size - logo.height) // 2),
    )

    return qr_image.convert("RGB")


def resolve_output_format(output_path: Path, output_format: str) -> str:
    if output_format != "auto":
        return output_format
    if output_path.suffix.lower() == ".pdf":
        return "pdf"
    return "png"


def resolve_qr_size(output_format: str, qr_size: int | None, print_size_mm: float, dpi: int) -> int:
    if qr_size is not None:
        return qr_size
    if output_format == "pdf":
        return round(print_size_mm / 25.4 * dpi)
    return DEFAULT_QR_SIZE


def validate_output_settings(
    qr_size: int,
    print_size_mm: float,
    dpi: int,
    logo_ratio: float,
) -> None:
    if qr_size <= 0:
        raise ValueError("QR size must be greater than 0.")
    if print_size_mm <= 0:
        raise ValueError("Print size must be greater than 0.")
    if dpi <= 0:
        raise ValueError("DPI must be greater than 0.")
    if not 0 < logo_ratio < 0.35:
        raise ValueError("Logo ratio must be greater than 0 and smaller than 0.35.")


def save_qr_image(
    qr_image: Image.Image,
    output_path: Path,
    output_format: str,
    dpi: int,
) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    if output_format == "pdf":
        qr_image.save(output_path, "PDF", resolution=dpi)
        return
    qr_image.save(output_path, "PNG")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Generate a QR code for a Ground Control Point (GCP)."
    )
    parser.add_argument("--code", default=DEFAULT_CODE, help="GCP point code.")
    parser.add_argument(
        "--mode",
        choices=("json", "maps-url"),
        default=DEFAULT_MODE,
        help="QR content mode: JSON GCP payload or Google Maps URL.",
    )
    parser.add_argument("--lat", default=DEFAULT_LAT, help="GCP latitude.")
    parser.add_argument(
        "--long",
        "--lon",
        "--lng",
        dest="long",
        default=DEFAULT_LONG,
        help="GCP longitude.",
    )
    parser.add_argument(
        "-o",
        "--output",
        default=DEFAULT_OUTPUT,
        help="Output QR image path.",
    )
    parser.add_argument(
        "--output-format",
        choices=("auto", "png", "pdf"),
        default=DEFAULT_OUTPUT_FORMAT,
        help="Output file format. Auto uses .pdf extension for PDF, otherwise PNG.",
    )
    parser.add_argument(
        "--icon-pdf",
        default=DEFAULT_ICON_PDF,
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
        default=DEFAULT_PRINT_SIZE_MM,
        help="Printed QR width and height in millimeters when exporting PDF.",
    )
    parser.add_argument(
        "--dpi",
        type=int,
        default=DEFAULT_DPI,
        help="Render resolution used for PDF export.",
    )
    parser.add_argument(
        "--logo-ratio",
        type=float,
        default=DEFAULT_LOGO_RATIO,
        help="Center logo width as a ratio of QR width.",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    output_path = Path(args.output)
    output_format = resolve_output_format(output_path, args.output_format)
    qr_size = resolve_qr_size(output_format, args.qr_size, args.print_size_mm, args.dpi)

    try:
        validate_output_settings(qr_size, args.print_size_mm, args.dpi, args.logo_ratio)
        qr_text = build_qr_content(args.mode, args.code, args.lat, args.long)
    except ValueError as exc:
        print(f"Invalid input: {exc}", file=sys.stderr)
        return 2

    logo_size = round(qr_size * args.logo_ratio)
    try:
        logo = render_pdf_logo(Path(args.icon_pdf), logo_size)
    except RuntimeError as exc:
        print(f"Could not render PDF logo: {exc}", file=sys.stderr)
        return 1

    qr_image = build_qr_with_logo(
        qr_text=qr_text,
        logo=logo,
        qr_size=qr_size,
        logo_ratio=args.logo_ratio,
    )
    save_qr_image(qr_image, output_path, output_format, args.dpi)

    print(f"Created QR: {output_path}")
    print(f"Output format: {output_format.upper()}")
    if output_format == "pdf":
        print(f"Print size: {args.print_size_mm:g} mm at {args.dpi} DPI")
    print("QR content:")
    print(qr_text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
