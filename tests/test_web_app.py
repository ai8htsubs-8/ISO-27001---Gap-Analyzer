"""HTTP smoke checks for the local browser application (standard library only)."""

import http.client
import json
from pathlib import Path
import sys
import threading
import unittest
from http.server import ThreadingHTTPServer


sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from web_app import WebHandler


class LocalApplicationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), WebHandler)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.port = cls.server.server_address[1]

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=5)

    def request(self, method, path, payload=None, raw=None, extra_headers=None):
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        headers = {}
        body = raw
        if payload is not None:
            body = json.dumps(payload).encode("utf-8")
        if body is not None:
            headers["Content-Type"] = "application/json"
            headers["Origin"] = f"http://127.0.0.1:{self.port}"
        headers.update(extra_headers or {})
        try:
            connection.request(method, path, body=body, headers=headers)
            response = connection.getresponse()
            data = response.read()
            content_type = response.getheader("Content-Type", "")
            if "application/json" in content_type:
                data = json.loads(data)
            return response.status, content_type, data
        finally:
            connection.close()

    def catalog(self, dataset):
        status, _, data = self.request("GET", f"/api/catalog?dataset={dataset}")
        self.assertEqual(status, 200, data)
        return data

    def analyze(self, dataset, implementation):
        status, _, data = self.request(
            "POST", "/api/analyze", {"dataset": dataset, "implementation": implementation}
        )
        self.assertEqual(status, 200, data)
        return data

    def test_health_and_browser_assets(self):
        status, _, data = self.request("GET", "/api/health")
        self.assertEqual(status, 200)
        self.assertEqual(data["status"], "ok")
        for path, expected_type in (("/", "text/html"), ("/app.css", "text/css"), ("/app.js", "javascript")):
            with self.subTest(path=path):
                status, content_type, data = self.request("GET", path)
                self.assertEqual(status, 200)
                self.assertIn(expected_type, content_type)
                self.assertTrue(data)

    def test_sample_report_matches_existing_cli(self):
        catalog = self.catalog("sample")
        self.assertEqual(len(catalog["controls"]), 5)
        report = self.analyze("sample", catalog["implementation"])
        self.assertEqual(report["summary"], {"total_controls": 5, "implemented": 2, "gaps": 3})
        self.assertEqual(set(report["gaps"]), {"A.6.1", "A.8.1", "A.9.1"})
        self.assertIn("2/5", report["markdown"])
        self.assertEqual(len(report["results"]), 5)

    def test_2022_template_has_93_unimplemented_controls(self):
        catalog = self.catalog("iso2022")
        self.assertEqual(len(catalog["controls"]), 93)
        report = self.analyze("iso2022", catalog["implementation"])
        self.assertEqual(report["summary"], {"total_controls": 93, "implemented": 0, "gaps": 93})
        self.assertEqual(len(report["gaps"]), 93)

    def test_changing_control_updates_summary_and_report(self):
        implementation = self.catalog("sample")["implementation"]
        implementation["A.6.1"] = True
        report = self.analyze("sample", implementation)
        self.assertEqual(report["summary"], {"total_controls": 5, "implemented": 3, "gaps": 2})
        self.assertNotIn("A.6.1", report["gaps"])
        row = next(row for row in report["results"] if row["id"] == "A.6.1")
        self.assertIs(row["implemented"], True)
        self.assertIn("3/5", report["markdown"])

    def test_empty_implementation_is_valid(self):
        for implementation in ({}, [], {"controls": []}):
            with self.subTest(implementation=implementation):
                report = self.analyze("sample", implementation)
                self.assertEqual(report["summary"]["implemented"], 0)
                self.assertEqual(report["summary"]["gaps"], 5)

    def test_list_implementation_forms(self):
        for implementation in (["A.5.1", "A.7.1"], {"controls": ["A.5.1", "A.7.1"]}):
            with self.subTest(implementation=implementation):
                report = self.analyze("sample", implementation)
                self.assertEqual(report["summary"]["implemented"], 2)

    def test_unknown_ids_warn_without_changing_required_count(self):
        report = self.analyze("sample", {"A.5.1": True, "UNKNOWN": True})
        self.assertEqual(report["summary"], {"total_controls": 5, "implemented": 1, "gaps": 4})
        self.assertTrue(report["warnings"])
        self.assertIn("UNKNOWN", " ".join(report["warnings"]))

    def test_malformed_input_returns_errors_and_server_stays_healthy(self):
        invalid_bodies = (
            b"{",
            b"[]",
            b'{"dataset":"sample","implementation":"yes"}',
            b'{"dataset":"sample","implementation":{"A.5.1":"yes"}}',
            b'{"dataset":"missing","implementation":{}}',
        )
        for raw in invalid_bodies:
            with self.subTest(raw=raw):
                status, _, data = self.request("POST", "/api/analyze", raw=raw)
                self.assertEqual(status, 400, data)
                self.assertTrue(data["error"])
        status, _, data = self.request("GET", "/api/health")
        self.assertEqual(status, 200)
        self.assertEqual(data["status"], "ok")

    def test_repository_files_are_not_served(self):
        for path in ("/.git/config", "/gap_analyzer.py", "/../gap_analyzer.py", "/web/../gap_analyzer.py"):
            with self.subTest(path=path):
                status, _, _ = self.request("GET", path)
                self.assertEqual(status, 404)

    def test_foreign_host_and_origin_are_rejected(self):
        for headers in ({"Host": "example.com"}, {"Origin": "https://example.com"}):
            with self.subTest(headers=headers):
                status, _, data = self.request("GET", "/api/health", extra_headers=headers)
                self.assertEqual(status, 403)
                self.assertTrue(data["error"])

    def test_non_json_and_oversize_requests_are_rejected(self):
        status, _, data = self.request(
            "POST", "/api/analyze", raw=b"{}", extra_headers={"Content-Type": "text/plain"}
        )
        self.assertEqual(status, 415)
        self.assertTrue(data["error"])
        status, _, data = self.request(
            "POST", "/api/analyze", raw=b"{}", extra_headers={"Content-Length": str(1024 * 1024 + 1)}
        )
        self.assertEqual(status, 413)
        self.assertTrue(data["error"])


if __name__ == "__main__":
    unittest.main()
