"""Test the Windows cold-install entry and failure handling with loopback fixtures."""
from base64 import b64encode
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from io import BytesIO
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import tempfile
from threading import Thread
import time
import unittest
from zipfile import ZipFile


ROOT = Path(__file__).resolve().parents[1]
PS = shutil.which("powershell")
CURL = shutil.which("curl.exe")


def bundle(path, contents):
    raw = BytesIO()
    with ZipFile(raw, "w") as zip_file:
        zip_file.writestr(path, contents)
    return raw.getvalue()


@unittest.skipUnless(os.name == "nt" and PS and CURL, "Windows PowerShell and curl required")
class BootstrapTests(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.directory = Path(scratch.name)
        self.install = self.directory / "患者程序 (A)"
        self.source = self.directory / "CT 原片 (A)"
        self.source.mkdir()
        self.fixture = {}
        self.requests = []
        owner = self

        class Http(BaseHTTPRequestHandler):
            def do_GET(self):
                path = self.path.partition("?")[0]
                owner.requests.append(path)
                response = owner.fixture.get(path)
                if response == "reset":
                    self.connection.shutdown(socket.SHUT_RDWR)
                elif response is None:
                    self.send_error(503)
                else:
                    self.send_response(200)
                    self.send_header("Content-Length", str(len(response)))
                    self.end_headers()
                    self.wfile.write(response)

            def log_message(self, *_):
                pass

        server = ThreadingHTTPServer(("127.0.0.1", 0), Http)
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        Thread(target=server.serve_forever, daemon=True).start()
        self.base = f"http://127.0.0.1:{server.server_port}"
        # Only local test copies accept HTTP. The patient entry remains HTTPS-only.
        code = (ROOT / "bootstrap.ps1").read_text(encoding="utf8")
        imports = {
            "https://raw.githubusercontent.com/hainganngo842-spec/ct-image-compare-download/main/manifest.json?source=patient":
                self.base + "/manifest-primary?source=patient",
            "https://api.github.com/repos/hainganngo842-spec/ct-image-compare-download/contents/manifest.json?ref=main":
                self.base + "/manifest-secondary?ref=main",
            "'=https'": "'=http'", "^https://": "^http://",
        }
        for original, local in imports.items():
            code = code.replace(original, local)
        self.script = self.directory / "entry.ps1"
        self.script.write_text(code, encoding="utf8")
        self.env = dict(os.environ, PATH=str(Path(CURL).parent), TEMP=scratch.name, TMP=scratch.name,
                        LOCALAPPDATA=scratch.name, NO_PROXY="127.0.0.1")
        self.runtime = bundle("python.exe", b"runtime is not launched in failed-install tests")
        self.app = bundle("open_ct.py", b"program")
        self.manifest = {
            "version": "v3.2-beta.999", "minVersion": "v3.2-beta.999",
            "platforms": {"windows-x64": {
                "runtime": self.asset("ct-runtime-windows-x64.zip", self.runtime, "/runtime"),
                "app": self.asset("ct-image-compare-windows-x64.zip", self.app, "/app"),
            }},
        }

    def asset(self, name, contents, route):
        return {"file": name, "sha256": hashlib.sha256(contents).hexdigest(),
                "urls": [self.base + route + "/primary", self.base + route + "/mirror"]}

    def run_entry(self):
        q = lambda p: "'" + str(p).replace("'", "''") + "'"
        command = f"& ([scriptblock]::Create([IO.File]::ReadAllText({q(self.script)}))) {q(self.source)} --install-dir {q(self.install)}"
        args = [PS, "-NoProfile", "-NonInteractive", "-EncodedCommand",
                b64encode(command.encode("utf-16-le")).decode("ascii")]
        return subprocess.run(args, env=self.env, capture_output=True, encoding="utf8", timeout=35)

    def load_manifest(self):
        self.fixture["/manifest-secondary"] = json.dumps(self.manifest).encode()

    def test_reset_then_verified_mirror_and_bad_app_never_installed(self):
        self.load_manifest()
        self.fixture.update({"/runtime/primary": "reset", "/runtime/mirror": self.runtime,
                             "/app/primary": b"tampered", "/app/mirror": b"bad"})
        result = self.run_entry()
        self.assertEqual(result.returncode, 1, result)
        self.assertIn("无法下载或校验患者安装包", result.stderr)
        self.assertEqual(self.requests, ["/manifest-primary","/manifest-secondary","/runtime/primary",
                                         "/runtime/mirror","/app/primary","/app/mirror"])
        self.assertEqual(len(list(self.install.glob("runtime-*/python.exe"))), 1)
        self.assertFalse(list(self.install.glob("v3.2-*")))
        self.assertFalse(list(self.install.glob(".patient-stage-*")))
        self.assertEqual(result.stdout, "")

    def test_primary_tamper_is_rejected_and_good_mirror_is_used(self):
        self.load_manifest()
        self.fixture.update({"/runtime/primary": b"tampered", "/runtime/mirror": self.runtime})
        result = self.run_entry()
        self.assertEqual(result.returncode, 1, result)
        runtime = next(self.install.glob("runtime-*"))
        self.assertEqual((runtime / ".package-sha256").read_text(),
                         self.manifest["platforms"]["windows-x64"]["runtime"]["sha256"])
        self.assertIn("/runtime/mirror", self.requests)
        self.requests.clear()
        self.run_entry()
        self.assertNotIn("/runtime/primary", self.requests)
        self.assertNotIn("/runtime/mirror", self.requests)

    def test_all_manifest_sources_down_one_line_within_budget(self):
        start = time.monotonic()
        result = self.run_entry()
        self.assertLess(time.monotonic() - start, 30)
        self.assertEqual(result.returncode, 1, result)
        self.assertEqual(result.stdout, "")
        self.assertEqual(result.stderr.splitlines(), ["打开失败。无法读取当前患者版清单，请检查网络后重试。"])

    def test_old_payload_file_name_is_rejected(self):
        self.manifest["platforms"]["windows-x64"]["runtime"]["file"] = "old.zip"
        self.load_manifest()
        result = self.run_entry()
        self.assertIn("安装包校验信息无效", result.stderr)
        self.assertEqual(self.requests, ["/manifest-primary", "/manifest-secondary"])
