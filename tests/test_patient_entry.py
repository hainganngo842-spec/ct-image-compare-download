"""Tests for cached AGent instructions that still invoke start_ct.py."""
from base64 import b64decode
from io import BytesIO
from pathlib import Path
import unittest
from unittest.mock import patch

import start_ct


class CompatibilityTests(unittest.TestCase):
    def test_download_uses_first_party_fallback_and_cache_buster(self):
        with patch.object(start_ct.urllib.request, "urlopen", side_effect=[OSError(), BytesIO(b"entry")]) as fetch:
            self.assertEqual(start_ct.download("bootstrap.ps1"), "entry")
        self.assertIn("/main/bootstrap.ps1?fresh=", fetch.call_args_list[0].args[0].full_url)
        self.assertIn("/contents/bootstrap.ps1?ref=main&fresh=", fetch.call_args_list[1].args[0].full_url)

    def test_oversized_and_bad_encoding_are_refused(self):
        with patch.object(start_ct.urllib.request, "urlopen", side_effect=[BytesIO(b"x" * 65537), BytesIO(b"\xff")]):
            with self.assertRaisesRegex(ValueError, "无法下载患者入口"):
                start_ct.download("bootstrap.sh")

    def test_windows_passes_arguments_as_literals(self):
        with patch.object(start_ct.sys, "platform", "win32"), patch.object(start_ct, "download", return_value="exit 0"), \
                patch.object(start_ct.subprocess, "call", return_value=19) as call:
            self.assertEqual(start_ct.main(["原片's (A).zip", "--install-dir", "另一个目录"]), 19)
        entry = call.call_args.args[0]
        self.assertEqual(entry[0], "powershell.exe")
        text = b64decode(entry[-1]).decode("utf-16-le")
        self.assertIn("'原片''s (A).zip' '--install-dir' '另一个目录'", text)

    def test_macos_runs_downloaded_entry_with_separate_arguments(self):
        def inspect(command):
            self.assertEqual(command[0], "/bin/sh")
            self.assertEqual(Path(command[1]).read_text(encoding="utf8"), "#!/bin/sh\nexit 0")
            self.assertEqual(command[2:], ["原片样例.zip"])
            return 0
        with patch.object(start_ct.sys, "platform", "darwin"), \
                patch.object(start_ct, "download", return_value="#!/bin/sh\nexit 0"), \
                patch.object(start_ct.subprocess, "call", side_effect=inspect):
            self.assertEqual(start_ct.main(["原片样例.zip"]), 0)

    def test_no_unsupported_platform_download(self):
        with patch.object(start_ct.sys, "platform", "linux"), patch.object(start_ct, "download") as download:
            with self.assertRaisesRegex(ValueError, "Windows 和 macOS"):
                start_ct.main([])
        download.assert_not_called()
