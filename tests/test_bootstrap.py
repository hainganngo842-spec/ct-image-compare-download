"""Exercise the Windows entry command without network or a shared Python install."""
from base64 import b64encode
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from threading import Thread
import unittest


ROOT = Path(__file__).resolve().parents[1]
POWERSHELL = shutil.which("powershell")


@unittest.skipUnless(sys.platform == "win32" and POWERSHELL, "Windows PowerShell required")
class BootstrapTests(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.directory = Path(scratch.name)
        self.env = dict(os.environ, TEMP=scratch.name, TMP=scratch.name, LOCALAPPDATA=scratch.name)
        self.env["Path"] = scratch.name
        code = (ROOT / "bootstrap.ps1").read_text(encoding="utf8")
        self.run_file = self.directory / "entry.ps1"
        self.run_file.write_text(code, encoding="utf-8-sig")
        # Use ScriptBlock like SKILL.md, so execution policy and file association are untouched.
        entry = str(self.run_file).replace("'", "''")
        command = f"& ([scriptblock]::Create([IO.File]::ReadAllText('{entry}'))) 'CT 测试 (A)'"
        self.command = [POWERSHELL, "-NoProfile", "-NonInteractive", "-EncodedCommand",
                        b64encode(command.encode("utf-16-le")).decode("ascii")]

    def run_entry(self):
        return subprocess.run(self.command, env=self.env, capture_output=True, timeout=35)

    def test_no_python_enters_portable_preparation(self):
        # Isolated PATH has no Python, uv or curl, so no program is downloaded.
        result = self.run_entry()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("正在下载便携运行工具。", result.stderr.decode("utf8", errors="replace"))
        self.assertTrue((self.directory / "ct-image-compare" / "uv").is_dir())
        self.assertEqual(list(self.directory.glob("ct-bootstrap-*")), [])

    @unittest.skipUnless(sys.version_info[:2] == (3, 13), "CPython 3.13 required")
    def test_compatible_python_reused_and_argument_preserved(self):
        class Entry(BaseHTTPRequestHandler):
            def do_GET(self):
                self.send_response(200)
                self.end_headers()
                self.wfile.write(b"import json,sys;print(json.dumps(sys.argv[1:]))\n")

            def log_message(self, *_):
                pass

        with ThreadingHTTPServer(("127.0.0.1", 0), Entry) as server:
            worker = Thread(target=server.serve_forever, daemon=True)
            worker.start()
            try:
                code = self.run_file.read_text("utf-8-sig")
                code = code.replace("https://raw.githubusercontent.com/hainganngo842-spec/"
                                    "ct-image-compare-download/main/start_ct.py",
                                    f"http://127.0.0.1:{server.server_port}/start_ct.py")
                self.run_file.write_text(code, encoding="utf-8-sig")
                self.env["Path"] = str(Path(sys.executable).parent)
                result = self.run_entry()
            finally:
                server.shutdown()
                worker.join()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), b'["CT \\u6d4b\\u8bd5 (A)"]')
        self.assertFalse((self.directory / "ct-image-compare").exists())
