"""Run from the download repository: python -m unittest discover -s tests."""
import io
import json
from argparse import Namespace
from contextlib import redirect_stdout
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import Mock, patch

import start_ct


class PatientEntryTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        directory = Path(temp.name)
        self.source = directory / "CT 原片 [一次检查]"
        self.source.mkdir()
        self.root = directory / "installed"
        self.program = directory / "v3.2-beta.2-windows-x64"
        self.viewer = self.program / "skill" / "viewer"
        self.dist = self.viewer / "dist"
        (self.dist / "assets").mkdir(parents=True)
        (self.dist / "index.html").write_bytes(b"current page")
        self.args = Namespace(source=self.source, install_dir=self.root, shortcut=False)
        self.case_id = "a" * 64
        self.url = "http://127.0.0.1:30000/"
        self.chat_url = self.url + "open#" + "c" * 64
        self.case = self.root / "CT影像对照资料" / "cases" / self.case_id
        self.health = {"appId": "ct-image-compare", "status": "ready", "caseRoot": str(self.case),
                       "applicationRoot": str(self.viewer)}
        self.manifest = {"studies": [{}, {}]}
        self.mock_install = self.enterContext(patch.object(start_ct, "install", return_value=self.program))
        self.child = self.enterContext(patch.object(start_ct.subprocess, "run"))
        self.child.return_value = subprocess.CompletedProcess([], 0, stdout=json.dumps({
            "caseId": self.case_id, "url": self.url, "chatUrl": self.chat_url, "studyCount": 2,
        }))
        opener = self.enterContext(patch.object(start_ct.urllib.request, "build_opener")).return_value
        opener.open.side_effect = lambda url, timeout: io.BytesIO(b"current page" if url == self.url else json.dumps({
            self.url + "health": self.health, self.url + "api/manifest": self.manifest,
        }[url]).encode())
        self.enterContext(patch("webbrowser.open", side_effect=AssertionError("unexpected browser launch")))
        self.startfile = self.enterContext(patch.object(start_ct.os, "startfile", create=True))
        self.stdout = self.enterContext(redirect_stdout(io.StringIO()))

    def test_returns_one_link_without_launching_browser_or_creating_shortcut(self):
        start_ct.run(self.args)
        cmd = self.child.call_args.args[0]
        self.assertIn("--no-browser", cmd)
        self.assertNotIn("--shortcut", cmd)
        self.assertEqual(cmd[-1], str(self.source))
        self.startfile.assert_not_called()
        self.assertEqual(self.stdout.getvalue().splitlines(), [
            f"装好了，点击[在系统默认浏览器打开 CT]({self.chat_url})。需要我在桌面建一个双击即开的快捷方式吗？"
        ])

    def test_a_regular_viewer_url_cannot_be_delivered_as_a_system_browser_link(self):
        result = json.loads(self.child.return_value.stdout)
        result["chatUrl"] = self.url
        self.child.return_value.stdout = json.dumps(result)
        with self.assertRaises(ValueError):
            start_ct.run(self.args)
        self.assertEqual(self.stdout.getvalue(), "")

    def test_unknown_server_or_stale_page_cannot_be_delivered(self):
        for served_root in (self.viewer, self.program.parent / "foreign"):
            with self.subTest(served_root=served_root), self.assertRaises(ValueError):
                http = Mock()
                http.open.return_value = io.BytesIO(b"wrong page")
                start_ct.verify_served_viewer(self.program, {"applicationRoot": str(served_root)}, http, self.url)

    def test_missing_source_does_not_start_installation(self):
        self.source.rmdir()
        with self.assertRaises(ValueError):
            start_ct.run(self.args)
        self.mock_install.assert_not_called()
        self.assertFalse(self.root.exists())
        self.assertEqual(self.stdout.getvalue(), "")

    def test_wrong_case_or_incomplete_import_cannot_emit_a_success_link(self):
        for case, studies in [(self.root / "another-case", [{}, {}]), (self.case, [{}])]:
            with self.subTest(case=case, count=len(studies)):
                self.health["caseRoot"] = str(case)
                self.manifest["studies"] = studies
                with self.assertRaises(ValueError):
                    start_ct.run(self.args)
                self.assertEqual(self.stdout.getvalue(), "")
                self.assertFalse(any(self.root.glob("*.json")))

    def test_opt_in_shortcut_uses_saved_case_after_removing_source(self):
        start_ct.run(self.args)
        self.source.rmdir()
        self.child.reset_mock()
        self.args.shortcut = True
        start_ct.run(self.args)
        self.child.assert_called_once()
        cmd = self.child.call_args.args[0]
        self.assertEqual(cmd[-3:], ["--case-id", self.case_id, "--shortcut"])
        self.assertNotIn(str(self.source), cmd)
