"""Install the official patient release and open a local CT exam."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import urllib.request
import uuid
import zipfile
from urllib.parse import urlsplit

TAG = "v3.2-beta.2"
ASSETS = "https://github.com/hainganngo842-spec/ct-image-compare-download/releases/download/" + TAG
HASHES = {
    ("Windows", "x64"): ("windows-x64", "56c46855c0d108caee1affda0b73325ea35826044d0fbd7f4f10ce12a51cc317"),
    ("Darwin", "x64"): ("macos-x64", "58d9b9ce69c58afa772d658995f6d8c1878dd5783ced7ccfdead7f3bfab0b9f8"),
    ("Darwin", "arm64"): ("macos-arm64", "a300464157cfe58caf856602533799da1e395f637d0ff1e60b1315e45f1183c1"),
}


def install(root):
    arch = platform.machine().lower()
    if arch in ("amd64", "x86_64"):
        arch = "x64"
    target = HASHES.get((platform.system(), arch))
    if not target or sys.implementation.name != "cpython" or sys.version_info[:2] != (3, 13) or struct.calcsize("P") != 8:
        raise ValueError("请使用支持平台的 64 位 CPython 3.13。")
    name, digest = target
    dest = root / (TAG + "-" + name)
    if (dest / "open_ct.py").is_file():
        return dest
    with tempfile.TemporaryDirectory(dir=root) as temp:
        temp = Path(temp)
        bundle = temp / "patient.zip"
        with urllib.request.urlopen(f"{ASSETS}/ct-image-compare-{name}.zip", timeout=60) as src, bundle.open("wb") as dst:
            shutil.copyfileobj(src, dst)
        with bundle.open("rb") as stream:
            if hashlib.file_digest(stream, "sha256").hexdigest() != digest:
                raise ValueError("下载的患者包校验失败，请重试。")
        stage = temp / "program"
        with zipfile.ZipFile(bundle) as z:
            z.extractall(stage)
        try:
            stage.rename(dest)
        except OSError:
            if not (dest / "open_ct.py").is_file():
                raise
    return dest


def run(args):
    if args.install_dir is not None:
        root = args.install_dir.expanduser().resolve()
    else:
        home = Path.home()
        candidates = [home / "CT影像对照患者版", home / "Documents" / "CT影像对照患者版"]
        root = next((path for path in candidates if (path / "CT影像对照资料").is_dir()), candidates[0])
    source = args.source.expanduser().resolve()
    # A stable entry per input avoids accumulating a new file on every visit.
    key = hashlib.sha256(os.fsencode(str(source))).hexdigest()[:20]
    receipt = root / ("打开影像-" + key + ".json")
    library = root / "CT影像对照资料"
    if args.shortcut:
        if not receipt.is_file():
            raise ValueError("请先打开这组影像，再创建快捷方式。")
        case_id = json.loads(receipt.read_text(encoding="utf8"))["caseId"]
        if not isinstance(case_id, str) or not re.fullmatch(r"[0-9a-f]{64}", case_id):
            raise ValueError("此病例的启动记录无效，请重新打开原片。")
        program = install(root)
        subprocess.run([sys.executable, "-X", "utf8", str(program / "open_ct.py"),
                        "--library", str(library), "--case-id", case_id, "--shortcut"], check=True)
        return
    if not source.exists():
        raise ValueError("找不到指定的原片，请核对路径或重新连接原片所在的盘。")
    if source.is_dir() and root.is_relative_to(source):
        raise ValueError("请选择原片目录之外的安装位置。")
    root.mkdir(parents=True, exist_ok=True)
    program = install(root)
    cmd = [sys.executable, "-X", "utf8", str(program / "open_ct.py"), "--library", str(library), "--no-browser", str(source)]
    response = subprocess.run(cmd, stdout=subprocess.PIPE, check=True, encoding="utf8")
    result = json.loads(response.stdout)
    url = result["url"]
    parsed = urlsplit(url)
    if parsed.scheme != "http" or parsed.hostname != "127.0.0.1" or not parsed.port:
        raise ValueError("启动器返回的本机地址无效。")
    loop = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with loop.open(url.rstrip("/") + "/health", timeout=10) as reply:
        health = json.load(reply)
    case = library / "cases" / result["caseId"]
    if health.get("status") != "ready" or health.get("appId") != "ct-image-compare" or Path(health["caseRoot"]).resolve() != case.resolve():
        raise ValueError("当前地址与本次病例不一致。")
    with loop.open(url.rstrip("/") + "/api/manifest", timeout=10) as reply:
        count = len(json.load(reply)["studies"])
    if not count or count != result["studyCount"]:
        raise ValueError("本次检查清单尚未完整。")
    temp = receipt.with_suffix("." + uuid.uuid4().hex + ".tmp")
    temp.write_text(json.dumps({"caseId": result["caseId"]}), encoding="utf8")
    temp.replace(receipt)
    print(f"装好了，点击[在你的浏览器打开]({url})。需要我在桌面建一个双击即开的快捷方式吗？", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("source", type=Path)
    parser.add_argument("--install-dir", type=Path)
    parser.add_argument("--shortcut", action="store_true", help="为已打开的这组影像创建桌面快捷方式")
    try:
        run(parser.parse_args())
    except (OSError, ValueError, KeyError, subprocess.SubprocessError) as exc:
        sys.exit(str(exc))
