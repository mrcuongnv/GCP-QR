# GCP QR Tool

Tool tạo QR code cho điểm tọa độ GCP. QR có logo ở giữa lấy từ `gcp_bnn-mt.pdf` và hỗ trợ xuất PNG/PDF qua CLI hoặc web UI.

## Files

- `gcp_qr.py`: CLI tạo QR.
- `gcp_qr_core.py`: logic lõi dùng chung cho CLI và web app.
- `gcp_qr_web.py`: web app độc lập, dùng Python stdlib HTTP server.
- `gcp_bnn-mt.pdf`: logo dùng ở giữa QR.
- `gcp_bnn-mt.svg`: file nguồn để chỉnh logo và export lại PDF.
- `Dockerfile`, `docker-compose.yml`: chạy web app trong container.

## Local Run

Tạo môi trường Python độc lập:

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

Chạy web UI:

```bash
python gcp_qr_web.py --host 127.0.0.1 --port 8000
```

Mở:

```text
http://127.0.0.1:8000
```

## Docker Compose

Build và chạy:

```bash
docker compose up --build -d
```

Dừng:

```bash
docker compose down
```

Web UI chạy tại:

```text
http://127.0.0.1:8000
```

## CLI Examples

Tạo QR chứa Google Maps URL:

```bash
python gcp_qr.py \
  --mode maps-url \
  --lat 21.47672 \
  --long 106.11277 \
  --output qr_gcp.png
```

Tạo PDF in 100 mm ở 600 DPI:

```bash
python gcp_qr.py \
  --mode maps-url \
  --lat 21.47672 \
  --long 106.11277 \
  --output qr_gcp.pdf \
  --print-size-mm 100 \
  --dpi 600
```

Tạo QR từ tọa độ VN-2000 bằng EPSG nguồn chính xác:

```bash
python gcp_qr.py \
  --input-crs vn2000 \
  --vn2000-easting 500000 \
  --vn2000-northing 2375000 \
  --source-epsg 3405 \
  --mode maps-url \
  --output qr_gcp.png
```

Tạo QR từ VN-2000 bằng kinh tuyến trục khi không có EPSG:

```bash
python gcp_qr.py \
  --input-crs vn2000 \
  --vn2000-easting 500000 \
  --vn2000-northing 2375000 \
  --vn2000-central-meridian 105.75 \
  --mode maps-url \
  --output qr_gcp.png
```

Với VN-2000, `--vn2000-easting` là Easting/Y và `--vn2000-northing` là Northing/X theo mét. Nên ưu tiên `--source-epsg` nếu biết EPSG của hệ chiếu địa phương, vì VN-2000 có nhiều biến thể theo múi chiếu và kinh tuyến trục.

## QR Content

JSON mode:

```json
{"Type":"GCP","Code":"2025/DC2-08","Lat":"21.47672","Long":"106.11277"}
```

Google Maps URL mode:

```text
https://maps.google.com/local?q=21.47672,106.11277
```

Web UI cũng hỗ trợ paste link chia sẻ Google Maps dạng `https://maps.app.goo.gl/...`; server sẽ resolve redirect rồi lấy tọa độ từ URL đích.

## License

MIT License. See [LICENSE](LICENSE).
