"""Compatibility entry for clients which still invoke start_ct.py."""
import base64
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import urllib.request

ROOT = "https://raw.githubusercontent.com/hainganngo842-spec/ct-image-compare-download/main/"
API = "https://api.github.com/repos/hainganngo842-spec/ct-image-compare-download/contents/"


def download(name):
    fresh = time.time_ns()
    for url in (ROOT + name + f"?fresh={fresh}", API + name + f"?ref=main&fresh={fresh}"):
        try:
            req = urllib.request.Request(url, headers={"Accept": "application/vnd.github.raw+json", "Cache-Control": "no-cache"})
            with urllib.request.urlopen(req, timeout=6) as response:
                data = response.read(65537)
            if 0 < len(data) <= 65536:
                return data.decode("utf8")
        except (OSError, UnicodeError):
            continue
    raise ValueError("无法下载患者入口，请检查网络后重试。")


def main(argv):
    if sys.platform == "win32":
        def literal(value):
            return "'" + value.replace("'", "''") + "'"

        entry = download("bootstrap.ps1")
        command = "& ([scriptblock]::Create(" + literal(entry) + ")) " + " ".join(map(literal, argv))
        encoded = base64.b64encode(command.encode("utf-16-le")).decode("ascii")
        return subprocess.call(["powershell.exe", "-NoProfile", "-NonInteractive", "-EncodedCommand", encoded])
    if sys.platform == "darwin":
        entry = download("bootstrap.sh")
        with tempfile.TemporaryDirectory(prefix="ct-entry-", ignore_cleanup_errors=True) as directory:
            path = Path(directory) / "bootstrap.sh"
            path.write_text(entry, encoding="utf8")
            return subprocess.call(["/bin/sh", str(path), *argv])
    raise ValueError("患者入口支持 Windows 和 macOS。")


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except (OSError, ValueError) as error:
        sys.exit("打开失败。" + str(error).splitlines()[0])
