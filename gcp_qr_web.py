#!/usr/bin/env python3
"""
Standalone web UI for generating GCP QR codes.
"""

from __future__ import annotations

import argparse
import sys
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, quote

import gcp_qr_core as core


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
      grid-template-columns: 1fr 1fr 1fr;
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
            <input type="radio" name="source" value="wgs84" checked>
            <span>WGS84</span>
          </label>
          <label>
            <input type="radio" name="source" value="url">
            <span>Google URL</span>
          </label>
          <label>
            <input type="radio" name="source" value="vn2000">
            <span>VN-2000</span>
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

        <div id="vn2000Panel" class="source-panel stack" hidden>
          <label>
            Code
            <input name="vn2000_code" value="2025/DC2-08" autocomplete="off">
          </label>
          <div class="row">
            <label>
              Easting / Y (m)
              <input name="vn2000_easting" inputmode="decimal" autocomplete="off">
            </label>
            <label>
              Northing / X (m)
              <input name="vn2000_northing" inputmode="decimal" autocomplete="off">
            </label>
          </div>
          <label>
            Transform method
            <select name="vn2000_method">
              <option value="epsg" selected>Source EPSG</option>
              <option value="custom">Custom central meridian</option>
            </select>
          </label>
          <div id="vn2000EpsgPanel">
            <label>
              Source EPSG
              <input name="source_epsg" placeholder="Example: 3405" autocomplete="off">
            </label>
          </div>
          <div id="vn2000CustomPanel" class="stack" hidden>
            <label>
              Central meridian
              <input name="vn2000_central_meridian" placeholder="Example: 105.75" inputmode="decimal" autocomplete="off">
            </label>
            <div class="row">
              <label>
                Scale
                <input name="vn2000_scale" value="0.9999" inputmode="decimal">
              </label>
              <label>
                False easting
                <input name="vn2000_false_easting" value="500000" inputmode="decimal">
              </label>
            </div>
            <label>
              False northing
              <input name="vn2000_false_northing" value="0" inputmode="decimal">
            </label>
          </div>
          <p class="hint">VN-2000 cần đúng EPSG hoặc kinh tuyến trục theo khu vực đo. QR sinh ra luôn dùng WGS84 lat/long cho Google Maps.</p>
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
    const vn2000Panel = document.getElementById('vn2000Panel');
    const vn2000EpsgPanel = document.getElementById('vn2000EpsgPanel');
    const vn2000CustomPanel = document.getElementById('vn2000CustomPanel');
    const preview = document.getElementById('preview');
    const placeholder = document.getElementById('placeholder');
    const errorBox = document.getElementById('error');
    const qrContent = document.getElementById('qrContent');
    const downloadLink = document.getElementById('downloadLink');
    let currentObjectUrl = null;

    function setSource(source) {
      coordsPanel.hidden = source !== 'wgs84';
      urlPanel.hidden = source !== 'url';
      vn2000Panel.hidden = source !== 'vn2000';
    }

    function setVn2000Method(method) {
      vn2000EpsgPanel.hidden = method !== 'epsg';
      vn2000CustomPanel.hidden = method !== 'custom';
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
      } else if (data.get('source') === 'vn2000') {
        data.set('code', data.get('vn2000_code') || '');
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
      } else if (event.target.name === 'vn2000_method') {
        setVn2000Method(event.target.value);
      }
    });

    for (const button of document.querySelectorAll('button[data-format]')) {
      button.addEventListener('click', () => generate(button.dataset.format));
    }
  </script>
</body>
</html>
"""


def get_first(fields: dict[str, list[str]], key: str, default: str = "") -> str:
    values = fields.get(key)
    if not values:
        return default
    return values[0].strip()


def generate_from_fields(fields: dict[str, list[str]]) -> tuple[bytes, str, str]:
    source = get_first(fields, "source", "wgs84")
    mode = get_first(fields, "mode", "maps-url")
    output_format = get_first(fields, "output_format", "png")
    code = get_first(fields, "code", core.DEFAULT_CODE)

    if source == "url":
        lat, long = core.parse_google_url(get_first(fields, "google_url"))
    elif source == "vn2000":
        method = get_first(fields, "vn2000_method", "epsg")
        lat, long = core.resolve_wgs84_coordinates(
            input_crs="vn2000",
            vn2000_easting=get_first(fields, "vn2000_easting"),
            vn2000_northing=get_first(fields, "vn2000_northing"),
            source_epsg=get_first(fields, "source_epsg") if method == "epsg" else None,
            vn2000_central_meridian=(
                get_first(fields, "vn2000_central_meridian") if method == "custom" else None
            ),
            vn2000_scale=get_first(fields, "vn2000_scale", str(core.DEFAULT_VN2000_SCALE)),
            vn2000_false_easting=get_first(
                fields,
                "vn2000_false_easting",
                str(core.DEFAULT_VN2000_FALSE_EASTING),
            ),
            vn2000_false_northing=get_first(
                fields,
                "vn2000_false_northing",
                str(core.DEFAULT_VN2000_FALSE_NORTHING),
            ),
        )
    else:
        lat, long = core.resolve_wgs84_coordinates(
            input_crs="wgs84",
            lat=get_first(fields, "lat", core.DEFAULT_LAT),
            long=get_first(fields, "long", core.DEFAULT_LONG),
        )

    qr_text = core.build_qr_content(mode, code, lat, long)

    if output_format == "pdf":
        print_size_mm = core.parse_positive_float(
            get_first(fields, "print_size_mm", str(core.DEFAULT_PRINT_SIZE_MM)),
            "Print size",
        )
        dpi = core.parse_positive_int(get_first(fields, "dpi", str(core.DEFAULT_DPI)), "DPI")
        qr_size = round(print_size_mm / 25.4 * dpi)
    elif output_format == "png":
        dpi = core.DEFAULT_DPI
        qr_size = core.DEFAULT_QR_SIZE
    else:
        raise ValueError("Output format must be PNG or PDF.")

    payload, content_type = core.generate_qr_bytes(
        qr_text,
        output_format=output_format,
        qr_size=qr_size,
        dpi=dpi,
    )
    return payload, content_type, qr_text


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
