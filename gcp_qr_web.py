#!/usr/bin/env python3
"""
Standalone web UI for generating GCP QR codes.
"""

from __future__ import annotations

import argparse
import io
import json
import re
import sys
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, quote, unquote, urlparse
from urllib.request import Request, urlopen

try:
    import qrcode
    from PIL import Image
    from qrcode.constants import ERROR_CORRECT_H
except ModuleNotFoundError as exc:
    missing = exc.name or "required package"
    print(
        f"Missing Python package: {missing}\n"
        "Install dependencies with:\n"
        "  /Users/cuong/miniforge3/bin/python -m pip install -r requirements.txt",
        file=sys.stderr,
    )
    raise SystemExit(1) from exc


BASE_DIR = Path(__file__).resolve().parent
DEFAULT_ICON_PDF = BASE_DIR / "gcp_bnn-mt.pdf"
DEFAULT_CODE = "2025/DC2-08"
DEFAULT_LAT = "21.47672"
DEFAULT_LONG = "106.11277"
DEFAULT_LOGO_RATIO = 0.22
DEFAULT_PNG_SIZE = 1400
DEFAULT_PRINT_SIZE_MM = 100.0
DEFAULT_DPI = 600
REDIRECT_TIMEOUT_SECONDS = 10
GOOGLE_MAPS_SHARE_HOSTS = {
    "maps.app.goo.gl",
    "goo.gl",
}

COORDINATE_PAIR_RE = re.compile(
    r"(?<!\d)(-?\d{1,2}(?:\.\d+)?),\s*(-?\d{1,3}(?:\.\d+)?)(?!\d)"
)


HTML = """<!doctype html>
<html lang="vi">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>GCP QR Generator</title>
  <style>
    :root {
      color-scheme: light;
      --bg: #f4f6f8;
      --panel: #ffffff;
      --text: #1f2933;
      --muted: #5f6b7a;
      --line: #d8dee6;
      --accent: #0f5f9f;
      --accent-dark: #0b4777;
      --danger: #b42318;
    }

    * { box-sizing: border-box; }

    body {
      margin: 0;
      min-height: 100vh;
      background: var(--bg);
      color: var(--text);
      font-family: Arial, Helvetica, sans-serif;
      font-size: 15px;
    }

    main {
      width: min(1180px, calc(100vw - 32px));
      margin: 0 auto;
      padding: 28px 0;
      display: grid;
      grid-template-columns: minmax(360px, 440px) minmax(0, 1fr);
      gap: 20px;
      align-items: start;
    }

    h1 {
      margin: 0 0 18px;
      font-size: 24px;
      line-height: 1.2;
      letter-spacing: 0;
    }

    h2 {
      margin: 0 0 14px;
      font-size: 16px;
      line-height: 1.3;
      letter-spacing: 0;
    }

    .panel {
      background: var(--panel);
      border: 1px solid var(--line);
      border-radius: 8px;
      padding: 18px;
      box-shadow: 0 8px 24px rgba(18, 38, 63, 0.06);
    }

    .stack { display: grid; gap: 14px; }

    label {
      display: grid;
      gap: 6px;
      font-weight: 700;
    }

    input, textarea, select {
      width: 100%;
      border: 1px solid var(--line);
      border-radius: 6px;
      padding: 10px 11px;
      color: var(--text);
      background: #fff;
      font: inherit;
    }

    textarea {
      min-height: 92px;
      resize: vertical;
      line-height: 1.45;
    }

    input:focus, textarea:focus, select:focus {
      outline: 2px solid rgba(15, 95, 159, 0.22);
      border-color: var(--accent);
    }

    .row {
      display: grid;
      grid-template-columns: 1fr 1fr;
      gap: 12px;
    }

    .segments {
      display: grid;
      grid-template-columns: 1fr 1fr;
      gap: 6px;
      padding: 4px;
      border: 1px solid var(--line);
      border-radius: 8px;
      background: #eef2f6;
    }

    .segments label {
      display: block;
      font-weight: 700;
    }

    .segments input {
      position: absolute;
      opacity: 0;
      pointer-events: none;
    }

    .segments span {
      display: block;
      min-height: 38px;
      padding: 10px 8px;
      border-radius: 6px;
      text-align: center;
      color: var(--muted);
      cursor: pointer;
    }

    .segments input:checked + span {
      background: #fff;
      color: var(--accent-dark);
      box-shadow: 0 1px 4px rgba(18, 38, 63, 0.12);
    }

    .source-panel[hidden] { display: none; }

    .actions {
      display: flex;
      gap: 10px;
      flex-wrap: wrap;
      padding-top: 4px;
    }

    button, .download {
      border: 0;
      border-radius: 6px;
      padding: 10px 14px;
      color: #fff;
      background: var(--accent);
      font: inherit;
      font-weight: 700;
      cursor: pointer;
      text-decoration: none;
      text-align: center;
    }

    button:hover, .download:hover { background: var(--accent-dark); }

    button.secondary {
      background: #334155;
    }

    button.secondary:hover {
      background: #1f2937;
    }

    .download[hidden] { display: none; }

    .preview-box {
      min-height: 580px;
      display: grid;
      grid-template-rows: auto 1fr auto;
      gap: 14px;
    }

    .preview-surface {
      min-height: 420px;
      border: 1px dashed var(--line);
      border-radius: 8px;
      display: grid;
      place-items: center;
      background: #fff;
      overflow: hidden;
    }

    .preview-surface img {
      width: min(100%, 560px);
      height: auto;
      display: block;
    }

    .placeholder {
      color: var(--muted);
      text-align: center;
      padding: 24px;
    }

    .qr-content {
      min-height: 44px;
      padding: 10px;
      border: 1px solid var(--line);
      border-radius: 6px;
      background: #f8fafc;
      color: var(--muted);
      overflow-wrap: anywhere;
      font-family: Menlo, Consolas, monospace;
      font-size: 13px;
      line-height: 1.45;
    }

    .error {
      min-height: 22px;
      color: var(--danger);
      font-weight: 700;
    }

    .hint {
      margin: -4px 0 0;
      color: var(--muted);
      font-size: 13px;
      line-height: 1.4;
    }

    @media (max-width: 860px) {
      main {
        grid-template-columns: 1fr;
        width: min(100vw - 24px, 640px);
        padding: 18px 0;
      }

      .row { grid-template-columns: 1fr; }
      .preview-box { min-height: auto; }
      .preview-surface { min-height: 320px; }
    }
  </style>
</head>
<body>
  <main>
    <section class="panel">
      <h1>GCP QR Generator</h1>
      <form id="qrForm" class="stack">
        <div class="segments" aria-label="Input source">
          <label>
            <input type="radio" name="source" value="coords" checked>
            <span>Code / Lat / Long</span>
          </label>
          <label>
            <input type="radio" name="source" value="url">
            <span>Google URL</span>
          </label>
        </div>

        <div id="coordsPanel" class="source-panel stack">
          <label>
            Code
            <input name="code" value="2025/DC2-08" autocomplete="off">
          </label>
          <div class="row">
            <label>
              Lat
              <input name="lat" value="21.47672" inputmode="decimal" autocomplete="off">
            </label>
            <label>
              Long
              <input name="long" value="106.11277" inputmode="decimal" autocomplete="off">
            </label>
          </div>
        </div>

        <div id="urlPanel" class="source-panel stack" hidden>
          <label>
            Google Maps URL
            <textarea name="google_url" placeholder="https://maps.google.com/local?q=21.47672,106.11277"></textarea>
          </label>
          <label>
            Code
            <input name="url_code" value="2025/DC2-08" autocomplete="off">
          </label>
          <p class="hint">Hỗ trợ URL có dạng q=lat,long, query=lat,long, ll=lat,long, /@lat,long hoặc link chia sẻ maps.app.goo.gl.</p>
        </div>

        <label>
          QR content
          <select name="mode">
            <option value="json">GCP JSON</option>
            <option value="maps-url" selected>Google Maps URL</option>
          </select>
        </label>

        <div class="row">
          <label>
            Print size (mm)
            <input name="print_size_mm" value="100" inputmode="decimal">
          </label>
          <label>
            DPI
            <input name="dpi" value="600" inputmode="numeric">
          </label>
        </div>

        <div class="actions">
          <button type="button" data-format="png">Generate PNG</button>
          <button type="button" class="secondary" data-format="pdf">Generate PDF</button>
          <a id="downloadLink" class="download" hidden download>Download PDF</a>
        </div>

        <div id="error" class="error" role="alert"></div>
      </form>
    </section>

    <section class="panel preview-box">
      <h2>Preview</h2>
      <div class="preview-surface">
        <div id="placeholder" class="placeholder">PNG preview will appear here.</div>
        <img id="preview" alt="Generated QR code" hidden>
      </div>
      <div id="qrContent" class="qr-content">QR content will appear here.</div>
    </section>
  </main>

  <script>
    const form = document.getElementById('qrForm');
    const coordsPanel = document.getElementById('coordsPanel');
    const urlPanel = document.getElementById('urlPanel');
    const preview = document.getElementById('preview');
    const placeholder = document.getElementById('placeholder');
    const errorBox = document.getElementById('error');
    const qrContent = document.getElementById('qrContent');
    const downloadLink = document.getElementById('downloadLink');
    let currentObjectUrl = null;

    function setSource(source) {
      coordsPanel.hidden = source !== 'coords';
      urlPanel.hidden = source !== 'url';
    }

    function clearObjectUrl() {
      if (currentObjectUrl) {
        URL.revokeObjectURL(currentObjectUrl);
        currentObjectUrl = null;
      }
    }

    async function generate(format) {
      errorBox.textContent = '';
      downloadLink.hidden = true;

      const data = new URLSearchParams(new FormData(form));
      data.set('output_format', format);
      if (data.get('source') === 'url') {
        data.set('code', data.get('url_code') || '');
      }

      try {
        const response = await fetch('/generate', {
          method: 'POST',
          headers: { 'Content-Type': 'application/x-www-form-urlencoded;charset=UTF-8' },
          body: data
        });
        const qrHeader = response.headers.get('X-QR-Content');
        if (qrHeader) {
          qrContent.textContent = decodeURIComponent(qrHeader);
        }
        if (!response.ok) {
          const message = await response.text();
          throw new Error(message || 'Could not generate QR.');
        }

        clearObjectUrl();
        const blob = await response.blob();
        currentObjectUrl = URL.createObjectURL(blob);

        if (format === 'png') {
          preview.src = currentObjectUrl;
          preview.hidden = false;
          placeholder.hidden = true;
          return;
        }

        downloadLink.href = currentObjectUrl;
        downloadLink.download = 'gcp_qr.pdf';
        downloadLink.hidden = false;
      } catch (error) {
        errorBox.textContent = error.message;
      }
    }

    form.addEventListener('change', (event) => {
      if (event.target.name === 'source') {
        setSource(event.target.value);
      }
    });

    for (const button of document.querySelectorAll('button[data-format]')) {
      button.addEventListener('click', () => generate(button.dataset.format));
    }
  </script>
</body>
</html>
"""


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
        image = Image.frombytes("RGBA", (pixmap.width, pixmap.height), pixmap.samples)
    return contain_in_square(image, size)


def validate_coordinates(lat: str, long: str) -> None:
    lat_value = float(lat)
    long_value = float(long)

    if not -90 <= lat_value <= 90:
        raise ValueError("Latitude must be between -90 and 90.")
    if not -180 <= long_value <= 180:
        raise ValueError("Longitude must be between -180 and 180.")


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


def build_qr_with_logo(qr_text: str, logo: Image.Image, qr_size: int) -> Image.Image:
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

    logo_size = round(qr_size * DEFAULT_LOGO_RATIO)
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


def parse_positive_float(value: str, field_name: str) -> float:
    try:
        parsed = float(value)
    except ValueError as exc:
        raise ValueError(f"{field_name} must be a number.") from exc
    if parsed <= 0:
        raise ValueError(f"{field_name} must be greater than 0.")
    return parsed


def parse_positive_int(value: str, field_name: str) -> int:
    try:
        parsed = int(value)
    except ValueError as exc:
        raise ValueError(f"{field_name} must be an integer.") from exc
    if parsed <= 0:
        raise ValueError(f"{field_name} must be greater than 0.")
    return parsed


def get_first(fields: dict[str, list[str]], key: str, default: str = "") -> str:
    values = fields.get(key)
    if not values:
        return default
    return values[0].strip()


def generate_from_fields(fields: dict[str, list[str]]) -> tuple[bytes, str, str]:
    source = get_first(fields, "source", "coords")
    mode = get_first(fields, "mode", "maps-url")
    output_format = get_first(fields, "output_format", "png")
    code = get_first(fields, "code", DEFAULT_CODE)

    if source == "url":
        lat, long = parse_google_url(get_first(fields, "google_url"))
    else:
        lat = get_first(fields, "lat", DEFAULT_LAT)
        long = get_first(fields, "long", DEFAULT_LONG)
        validate_coordinates(lat, long)

    qr_text = build_qr_content(mode, code, lat, long)

    if output_format == "pdf":
        print_size_mm = parse_positive_float(
            get_first(fields, "print_size_mm", str(DEFAULT_PRINT_SIZE_MM)),
            "Print size",
        )
        dpi = parse_positive_int(get_first(fields, "dpi", str(DEFAULT_DPI)), "DPI")
        qr_size = round(print_size_mm / 25.4 * dpi)
    elif output_format == "png":
        dpi = DEFAULT_DPI
        qr_size = DEFAULT_PNG_SIZE
    else:
        raise ValueError("Output format must be PNG or PDF.")

    logo = render_pdf_logo(DEFAULT_ICON_PDF, round(qr_size * DEFAULT_LOGO_RATIO))
    qr_image = build_qr_with_logo(qr_text, logo, qr_size)

    buffer = io.BytesIO()
    if output_format == "pdf":
        qr_image.save(buffer, "PDF", resolution=dpi)
        return buffer.getvalue(), "application/pdf", qr_text

    qr_image.save(buffer, "PNG")
    return buffer.getvalue(), "image/png", qr_text


class GCPQRHandler(BaseHTTPRequestHandler):
    server_version = "GCPQR/1.0"

    def do_GET(self) -> None:
        if self.path in ("/", "/index.html"):
            body = HTML.encode("utf-8")
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        self.send_error(HTTPStatus.NOT_FOUND)

    def do_POST(self) -> None:
        if self.path != "/generate":
            self.send_error(HTTPStatus.NOT_FOUND)
            return

        try:
            content_length = int(self.headers.get("Content-Length", "0"))
            body = self.rfile.read(content_length).decode("utf-8")
            fields = parse_qs(body, keep_blank_values=True)
            payload, content_type, qr_text = generate_from_fields(fields)
        except Exception as exc:
            message = str(exc).encode("utf-8")
            self.send_response(HTTPStatus.BAD_REQUEST)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.send_header("Content-Length", str(len(message)))
            self.end_headers()
            self.wfile.write(message)
            return

        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("X-QR-Content", quote(qr_text))
        if content_type == "application/pdf":
            self.send_header("Content-Disposition", 'attachment; filename="gcp_qr.pdf"')
        self.end_headers()
        self.wfile.write(payload)

    def log_message(self, format: str, *args: object) -> None:
        print(f"{self.address_string()} - {format % args}", file=sys.stderr)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Serve the GCP QR web UI.")
    parser.add_argument("--host", default="127.0.0.1", help="Host to bind.")
    parser.add_argument("--port", type=int, default=8000, help="Port to bind.")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    server = ThreadingHTTPServer((args.host, args.port), GCPQRHandler)
    print(f"Serving GCP QR web UI at http://{args.host}:{args.port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping server.")
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
