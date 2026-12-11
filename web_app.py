"""Local browser interface for the gap analyzer. Uses Python's standard library."""

from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import parse_qs, urlsplit

from gap_analyzer import compute_gaps, write_markdown_report


ROOT = Path(__file__).resolve().parent
MAX_BODY = 1024 * 1024
STATIC_FILES = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/app.css": ("app.css", "text/css; charset=utf-8"),
    "/app.js": ("app.js", "text/javascript; charset=utf-8"),
}


def read_json(filename: str):
    return json.loads((ROOT / filename).read_text(encoding="utf-8"))


def catalog(dataset: str) -> dict:
    if dataset == "iso2022":
        controls = read_json("iso27001_controls_catalog_2022.json")
        implementation = read_json("iso27001_implemented_template_2022.json")
        label = "ISO 27001:2022 — repository catalog"
    elif dataset == "sample":
        controls = [
            {"id": cid, "title": meta.get("title", ""), "domain": "Demo"}
            for cid, meta in read_json("samples/iso_27001_controls.json").items()
        ]
        implementation = read_json("samples/implemented_controls.json")
        label = "Bundled demo — 5 sample controls"
    else:
        raise ValueError("Choose the iso2022 or sample dataset.")
    return {
        "dataset": dataset,
        "label": label,
        "controls": controls,
        "implementation": implementation,
    }


def normalize_implementation(value) -> dict:
    if isinstance(value, dict) and "controls" in value:
        value = value["controls"]
    if isinstance(value, list) and all(isinstance(item, str) for item in value):
        return dict.fromkeys(value, True)
    if isinstance(value, dict) and all(isinstance(flag, bool) for flag in value.values()):
        return value
    raise ValueError("Implementation must be a list of control IDs, an object with a controls list, or an ID-to-boolean map.")


def analyze(payload: dict) -> dict:
    if not isinstance(payload, dict):
        raise ValueError("The request must be a JSON object.")
    data = catalog(payload.get("dataset", "iso2022"))
    if "implementation" not in payload:
        raise ValueError("An implementation map is required.")
    implementation = normalize_implementation(payload["implementation"])
    controls_map = {control["id"]: control for control in data["controls"]}
    implemented_ids = {cid for cid, flag in implementation.items() if flag}
    results, summary, gaps = compute_gaps(
        controls_map, list(controls_map), implemented_ids, implementation
    )
    # Numeric ordering makes A.5.2 precede A.5.10 in the browser and reports.
    results.sort(key=lambda item: tuple(int(part) for part in item["id"].split(".")[1:]))
    for result in results:
        result["domain"] = controls_map[result["id"]].get("domain", "")
    gaps = [result["id"] for result in results if not result["implemented"]]
    unknown = sorted(set(implementation) - set(controls_map))
    meta = {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "controls": data["label"],
        "implementation": "Local browser assessment",
        "tool": "iso27001-gap-analyzer",
        "version": "1.1.0",
        "dataset": data["dataset"],
    }
    # Reuse the CLI renderer without overwriting the user's existing reports.
    with TemporaryDirectory(prefix="iso27001-report-") as folder:
        path = Path(folder) / "gap_report.md"
        write_markdown_report(str(path), meta, summary, results, gaps)
        markdown = path.read_text(encoding="utf-8")
    return {
        "meta": meta,
        "summary": summary,
        "results": results,
        "gaps": gaps,
        "warnings": ["Unknown control IDs ignored: " + ", ".join(unknown)] if unknown else [],
        "markdown": markdown,
    }


class WebHandler(BaseHTTPRequestHandler):
    server_version = "ISO27001Local/1.0"

    def send_content(self, status: int, content: bytes, content_type: str):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(content)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy", "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'")
        self.end_headers()
        self.wfile.write(content)

    def send_json(self, status: int, value):
        self.send_content(status, json.dumps(value, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")

    def is_local_request(self) -> bool:
        port = self.server.server_address[1]
        allowed_hosts = {f"127.0.0.1:{port}", f"localhost:{port}"}
        if self.headers.get("Host", "") not in allowed_hosts:
            self.send_json(403, {"error": "This application is available on localhost only."})
            return False
        origin = self.headers.get("Origin")
        if origin and origin not in {f"http://{host}" for host in allowed_hosts}:
            self.send_json(403, {"error": "Requests must come from the local application."})
            return False
        return True

    def do_GET(self):
        if not self.is_local_request():
            return
        url = urlsplit(self.path)
        if url.path == "/api/health":
            self.send_json(200, {"status": "ok", "app": "iso27001-gap-analyzer"})
        elif url.path == "/api/catalog":
            dataset = parse_qs(url.query).get("dataset", ["iso2022"])[0]
            try:
                self.send_json(200, catalog(dataset))
            except ValueError as exc:
                self.send_json(400, {"error": str(exc)})
        elif url.path in STATIC_FILES:
            filename, content_type = STATIC_FILES[url.path]
            self.send_content(200, (ROOT / "web" / filename).read_bytes(), content_type)
        else:
            self.send_json(404, {"error": "Not found."})

    def do_POST(self):
        if not self.is_local_request():
            return
        if urlsplit(self.path).path != "/api/analyze":
            self.send_json(404, {"error": "Not found."})
            return
        if self.headers.get_content_type() != "application/json":
            self.send_json(415, {"error": "Send the assessment as application/json."})
            return
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if size <= 0 or size > MAX_BODY:
                self.send_json(413, {"error": "Send a JSON request between 1 byte and 1 MB."})
                return
            payload = json.loads(self.rfile.read(size).decode("utf-8"))
            self.send_json(200, analyze(payload))
        except (ValueError, UnicodeDecodeError) as exc:
            self.send_json(400, {"error": str(exc)})


def main():
    parser = argparse.ArgumentParser(description="Run the ISO 27001 Gap Analyzer locally in a browser.")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()
    server = ThreadingHTTPServer(("127.0.0.1", args.port), WebHandler)
    print(f"ISO 27001 Gap Analyzer is running at http://localhost:{server.server_port}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
