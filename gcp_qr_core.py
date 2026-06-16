from __future__ import annotations

import io
import json
import re
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, unquote, urlparse
from urllib.request import Request, urlopen

import qrcode
from PIL import Image
from qrcode.constants import ERROR_CORRECT_H


BASE_DIR = Path(__file__).resolve().parent
DEFAULT_CODE = "2025/DC2-08"
DEFAULT_LAT = "21.47672"
DEFAULT_LONG = "106.11277"
DEFAULT_ICON_PDF = BASE_DIR / "gcp_bnn-mt.pdf"
DEFAULT_OUTPUT = "qr_gcp.png"
DEFAULT_QR_SIZE = 1400
DEFAULT_LOGO_RATIO = 0.22
DEFAULT_MODE = "json"
DEFAULT_OUTPUT_FORMAT = "auto"
DEFAULT_PRINT_SIZE_MM = 100.0
DEFAULT_DPI = 600
DEFAULT_VN2000_SCALE = 0.9999
DEFAULT_VN2000_FALSE_EASTING = 500000.0
DEFAULT_VN2000_FALSE_NORTHING = 0.0
REDIRECT_TIMEOUT_SECONDS = 10
GOOGLE_MAPS_SHARE_HOSTS = {
    "maps.app.goo.gl",
    "goo.gl",
}

COORDINATE_PAIR_RE = re.compile(
    r"(?<!\d)(-?\d{1,2}(?:\.\d+)?),\s*(-?\d{1,3}(?:\.\d+)?)(?!\d)"
)


def format_coordinate(value: float) -> str:
    text = f"{value:.8f}".rstrip("0").rstrip(".")
    if text == "-0":
        return "0"
    return text


def parse_float(value: str | float | int | None, field_name: str) -> float:
    if value is None or str(value).strip() == "":
        raise ValueError(f"{field_name} is required.")
    try:
        return float(str(value).strip())
    except ValueError as exc:
        raise ValueError(f"{field_name} must be a number.") from exc


def parse_positive_float(value: str | float | int | None, field_name: str) -> float:
    parsed = parse_float(value, field_name)
    if parsed <= 0:
        raise ValueError(f"{field_name} must be greater than 0.")
    return parsed


def parse_positive_int(value: str | int | None, field_name: str) -> int:
    if value is None or str(value).strip() == "":
        raise ValueError(f"{field_name} is required.")
    try:
        parsed = int(str(value).strip())
    except ValueError as exc:
        raise ValueError(f"{field_name} must be an integer.") from exc
    if parsed <= 0:
        raise ValueError(f"{field_name} must be greater than 0.")
    return parsed


def validate_coordinates(lat: str | float, long: str | float) -> None:
    lat_value = parse_float(lat, "Latitude")
    long_value = parse_float(long, "Longitude")

    if not -90 <= lat_value <= 90:
        raise ValueError("Latitude must be between -90 and 90.")
    if not -180 <= long_value <= 180:
        raise ValueError("Longitude must be between -180 and 180.")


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
        raise RuntimeError("PyMuPDF is required to render the PDF logo.") from exc

    with fitz.open(pdf_path) as document:
        if document.page_count == 0:
            raise RuntimeError(f"{pdf_path} has no pages")
        page = document.load_page(0)
        scale = size / max(page.rect.width, page.rect.height)
        pixmap = page.get_pixmap(matrix=fitz.Matrix(scale, scale), alpha=True)
        image = Image.frombytes("RGBA", (pixmap.width, pixmap.height), pixmap.samples)
    return contain_in_square(image, size)


def build_payload(code: str, lat: str, long: str) -> dict[str, str]:
    if not code.strip():
        raise ValueError("Code is required for GCP JSON.")
    validate_coordinates(lat, long)
    return {"Type": "GCP", "Code": code.strip(), "Lat": lat.strip(), "Long": long.strip()}


def build_maps_url(lat: str, long: str) -> str:
    validate_coordinates(lat, long)
    return f"https://maps.google.com/local?q={lat.strip()},{long.strip()}"


def build_qr_content(mode: str, code: str, lat: str, long: str) -> str:
    if mode == "maps-url":
        return build_maps_url(lat, long)
    if mode == "json":
        payload = build_payload(code, lat, long)
        return json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    raise ValueError("Invalid QR content mode.")


def find_coordinate_pair(value: str) -> tuple[str, str] | None:
    decoded = unquote(value)
    for match in COORDINATE_PAIR_RE.finditer(decoded):
        lat, long = match.groups()
        try:
            validate_coordinates(lat, long)
        except ValueError:
            continue
        return lat, long
    return None


def is_google_maps_share_url(value: str) -> bool:
    parsed = urlparse(value)
    return parsed.scheme in ("http", "https") and parsed.netloc.lower() in GOOGLE_MAPS_SHARE_HOSTS


def resolve_google_maps_share_url(value: str) -> str:
    if not is_google_maps_share_url(value):
        return value

    headers = {
        "User-Agent": "GCP-QR-Generator/1.0",
        "Accept": "text/html,*/*",
    }
    errors: list[str] = []
    for method in ("HEAD", "GET"):
        request_headers = dict(headers)
        if method == "GET":
            request_headers["Range"] = "bytes=0-0"

        request = Request(value, headers=request_headers, method=method)
        try:
            with urlopen(request, timeout=REDIRECT_TIMEOUT_SECONDS) as response:
                return response.geturl()
        except HTTPError as exc:
            if exc.url and exc.url != value:
                return exc.url
            errors.append(f"{method} returned HTTP {exc.code}")
            if method == "HEAD":
                continue
        except URLError as exc:
            errors.append(f"{method} failed: {exc.reason}")
            if method == "HEAD":
                continue

    detail = "; ".join(errors) if errors else "unknown error"
    raise ValueError(f"Could not resolve Google Maps share URL: {detail}")


def parse_google_url_without_redirect(value: str) -> tuple[str, str] | None:
    parsed = urlparse(value)
    query = parse_qs(parsed.query)
    for key in ("q", "query", "ll", "center"):
        for candidate in query.get(key, []):
            pair = find_coordinate_pair(candidate)
            if pair:
                return pair

    return find_coordinate_pair(value)


def parse_google_url(value: str) -> tuple[str, str]:
    value = value.strip()
    if not value:
        raise ValueError("Google Maps URL is required.")

    pair = parse_google_url_without_redirect(value)
    if pair:
        return pair

    if is_google_maps_share_url(value):
        resolved_url = resolve_google_maps_share_url(value)
        pair = parse_google_url_without_redirect(resolved_url)
        if pair:
            return pair

    raise ValueError("Could not find a lat,long pair in the Google Maps URL.")


def require_pyproj():
    try:
        from pyproj import CRS, Transformer
    except ModuleNotFoundError as exc:
        raise RuntimeError("pyproj is required for VN-2000 conversion.") from exc
    return CRS, Transformer


def build_vn2000_tmerc_crs(
    central_meridian: float,
    scale: float = DEFAULT_VN2000_SCALE,
    false_easting: float = DEFAULT_VN2000_FALSE_EASTING,
    false_northing: float = DEFAULT_VN2000_FALSE_NORTHING,
):
    CRS, _ = require_pyproj()
    proj4 = (
        f"+proj=tmerc +lat_0=0 +lon_0={central_meridian} +k={scale} "
        f"+x_0={false_easting} +y_0={false_northing} +ellps=WGS84 "
        "+towgs84=-191.90441429,-39.30318279,-111.45032835,"
        "-0.00928836,0.01975479,-0.00427372,0.252906278 "
        "+units=m +no_defs +type=crs"
    )
    return CRS.from_proj4(proj4)


def transform_projected_to_wgs84(
    easting: str | float,
    northing: str | float,
    *,
    source_epsg: str | int | None = None,
    central_meridian: str | float | None = None,
    scale: str | float = DEFAULT_VN2000_SCALE,
    false_easting: str | float = DEFAULT_VN2000_FALSE_EASTING,
    false_northing: str | float = DEFAULT_VN2000_FALSE_NORTHING,
) -> tuple[str, str]:
    _, Transformer = require_pyproj()
    easting_value = parse_float(easting, "VN-2000 easting")
    northing_value = parse_float(northing, "VN-2000 northing")

    if source_epsg is not None and str(source_epsg).strip():
        epsg_text = str(source_epsg).strip()
        if epsg_text.lower().startswith("epsg:"):
            epsg_text = epsg_text.split(":", 1)[1]
        source_crs = f"EPSG:{epsg_text}"
    else:
        if central_meridian is None or str(central_meridian).strip() == "":
            raise ValueError("VN-2000 conversion requires a source EPSG or central meridian.")
        source_crs = build_vn2000_tmerc_crs(
            central_meridian=parse_float(central_meridian, "VN-2000 central meridian"),
            scale=parse_positive_float(scale, "VN-2000 scale"),
            false_easting=parse_float(false_easting, "VN-2000 false easting"),
            false_northing=parse_float(false_northing, "VN-2000 false northing"),
        )

    transformer = Transformer.from_crs(source_crs, "EPSG:4326", always_xy=True)
    long_value, lat_value = transformer.transform(easting_value, northing_value)
    validate_coordinates(str(lat_value), str(long_value))
    return format_coordinate(lat_value), format_coordinate(long_value)


def resolve_wgs84_coordinates(
    *,
    input_crs: str,
    lat: str | None = None,
    long: str | None = None,
    vn2000_easting: str | None = None,
    vn2000_northing: str | None = None,
    source_epsg: str | None = None,
    vn2000_central_meridian: str | None = None,
    vn2000_scale: str | float = DEFAULT_VN2000_SCALE,
    vn2000_false_easting: str | float = DEFAULT_VN2000_FALSE_EASTING,
    vn2000_false_northing: str | float = DEFAULT_VN2000_FALSE_NORTHING,
) -> tuple[str, str]:
    if input_crs == "wgs84":
        lat_value = parse_float(lat, "Latitude")
        long_value = parse_float(long, "Longitude")
        validate_coordinates(str(lat_value), str(long_value))
        return format_coordinate(lat_value), format_coordinate(long_value)

    if input_crs == "vn2000":
        return transform_projected_to_wgs84(
            easting=vn2000_easting,
            northing=vn2000_northing,
            source_epsg=source_epsg,
            central_meridian=vn2000_central_meridian,
            scale=vn2000_scale,
            false_easting=vn2000_false_easting,
            false_northing=vn2000_false_northing,
        )

    raise ValueError("Input CRS must be wgs84 or vn2000.")


def build_qr_image(
    qr_text: str,
    logo: Image.Image,
    qr_size: int,
    logo_ratio: float = DEFAULT_LOGO_RATIO,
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
    background = Image.new(
        "RGBA",
        (logo_size + padding * 2, logo_size + padding * 2),
        (255, 255, 255, 255),
    )
    qr_image.alpha_composite(
        background,
        ((qr_size - background.width) // 2, (qr_size - background.height) // 2),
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


def generate_qr_bytes(
    qr_text: str,
    *,
    output_format: str,
    qr_size: int,
    dpi: int = DEFAULT_DPI,
    icon_pdf: Path = DEFAULT_ICON_PDF,
    logo_ratio: float = DEFAULT_LOGO_RATIO,
) -> tuple[bytes, str]:
    logo = render_pdf_logo(icon_pdf, round(qr_size * logo_ratio))
    qr_image = build_qr_image(qr_text, logo, qr_size, logo_ratio)

    buffer = io.BytesIO()
    if output_format == "pdf":
        qr_image.save(buffer, "PDF", resolution=dpi)
        return buffer.getvalue(), "application/pdf"
    if output_format == "png":
        qr_image.save(buffer, "PNG")
        return buffer.getvalue(), "image/png"
    raise ValueError("Output format must be PNG or PDF.")
