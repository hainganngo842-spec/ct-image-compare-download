"""Install the official patient release and open a local CT exam."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import platform
import plistlib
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

TAG = "v3.2-beta.3"
ASSETS = "https://github.com/hainganngo842-spec/ct-image-compare-download/releases/download/" + TAG
HASHES = {
    ("Windows", "x64"): ("windows-x64", "212f075fd285127d94f8f8891909ca64fbc3f6d417708d8bc5af6e27fa878b2f"),
    ("Darwin", "x64"): ("macos-x64", "f2f03c08c8a875408eb7961aa0eb06191441ee73d01c0a85faa2d0d950d19536"),
    ("Darwin", "arm64"): ("macos-arm64", "1ac70311ced2cbed8ac723eaa219dc5ede76fa18f0e5249df3577472352c1cc3"),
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


def verify_served_viewer(program, health, loop, url):
    viewer = (program / "skill" / "viewer").resolve()
    if Path(health["applicationRoot"]).resolve() != viewer:
        raise ValueError("阅片服务与本次安装的患者版不一致。")
    with loop.open(url, timeout=10) as reply:
        if reply.read() != (viewer / "dist" / "index.html").read_bytes():
            raise ValueError("本机服务的页面与当前安装版本不一致。")


def make_viewer_file(directory, url, system):
    if system == "Windows":
        target = directory / "打开 CT 影像.url"
        contents = f"[InternetShortcut]\r\nURL={url}\r\n".encode("ascii")
    elif system == "Darwin":
        target = directory / "打开 CT 影像.webloc"
        contents = plistlib.dumps({"URL": url})
    else:
        raise ValueError("本机阅片文件支持 Windows 和 macOS。")
    directory.mkdir(parents=True, exist_ok=True)
    temporary = target.with_suffix("." + uuid.uuid4().hex + ".tmp")
    try:
        temporary.write_bytes(contents)
        temporary.replace(target)
    finally:
        temporary.unlink(missing_ok=True)
    return target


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
            raise ValueError("请先导入这组影像。")
        case_id = json.loads(receipt.read_text(encoding="utf8"))["caseId"]
        if not isinstance(case_id, str) or not re.fullmatch(r"[0-9a-f]{64}", case_id):
            raise ValueError("此病例的启动记录无效，请重新打开原片。")
        case_args = ["--case-id", case_id]
    else:
        if not source.exists():
            raise ValueError("找不到指定的原片，请核对路径或重新连接原片所在的盘。")
        if source.is_dir() and root.is_relative_to(source):
            raise ValueError("请选择原片目录之外的安装位置。")
        root.mkdir(parents=True, exist_ok=True)
        case_args = [str(source)]
    program = install(root)
    cmd = [sys.executable, "-X", "utf8", str(program / "open_ct.py"), "--library", str(library)]
    if args.shortcut:
        subprocess.run([*cmd, *case_args, "--shortcut"], check=True)
        return
    cmd.extend(["--no-browser", *case_args])
    initial_cases = {
        index.parent.parent.name
        for index in (library / "cases").glob("*/演示数据/影像索引.json")
        if index.is_file()
    }
    response = subprocess.run(cmd, stdout=subprocess.PIPE, check=True, encoding="utf8")
    result = json.loads(response.stdout)
    case_id = result["caseId"]
    if not isinstance(case_id, str) or not re.fullmatch(r"[0-9a-f]{64}", case_id):
        raise ValueError("启动器返回的病例编号无效。")
    url = result["url"]
    parsed = urlsplit(url)
    if not parsed.port or url != f"http://127.0.0.1:{parsed.port}/":
        raise ValueError("启动器返回的本机地址无效。")
    loop = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with loop.open(url.rstrip("/") + "/health", timeout=10) as reply:
        health = json.load(reply)
    case = library / "cases" / case_id
    if health.get("status") != "ready" or health.get("appId") != "ct-image-compare" or Path(health["caseRoot"]).resolve() != case.resolve():
        raise ValueError("当前地址与本次病例不一致。")
    with loop.open(url.rstrip("/") + "/api/manifest", timeout=10) as reply:
        count = len(json.load(reply)["studies"])
    if not count or count != result["studyCount"]:
        raise ValueError("本次检查清单尚未完整。")
    verify_served_viewer(program, health, loop, url)
    viewer_file = make_viewer_file(root / "阅片入口" / case_id, url, platform.system())
    temp = receipt.with_suffix("." + uuid.uuid4().hex + ".tmp")
    record = {
        "caseId": case_id,
        "casePresentAtStart": case_id in initial_cases,
        "verifiedAt": datetime.now(timezone.utc).isoformat(),
        "packageVersion": TAG,
        "studyCount": count,
        "viewerUrl": url,
    }
    temp.write_text(json.dumps(record, indent=2), encoding="utf8")
    temp.replace(receipt)
    delivery = {
        "localFile": str(viewer_file),
        "name": viewer_file.name,
        "doubaoTool": "present_files",
        "onDelivered": "装好了，点击「打开 CT 影像」即可。需要我在桌面建一个双击即开的快捷方式吗？",
        "onUnsupported": "影像已准备好，当前聊天不能一键打开系统默认浏览器。",
    }
    print(json.dumps(delivery, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("source", type=Path)
    parser.add_argument("--install-dir", type=Path)
    parser.add_argument("--shortcut", action="store_true", help="为已打开的这组影像创建桌面快捷方式")
    try:
        run(parser.parse_args())
    except (OSError, ValueError, KeyError, subprocess.SubprocessError) as exc:
        sys.exit(str(exc))
