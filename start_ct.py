"""Install the official patient release and open a local CT exam."""
import argparse
import hashlib
import html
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
import webbrowser
import zipfile
from urllib.parse import urlsplit

TAG = "v3.2-beta.1"
ASSETS = "https://github.com/hainganngo842-spec/ct-image-compare-download/releases/download/" + TAG
HASHES = {
    ("Windows", "x64"): ("windows-x64", "187d37aba729a4508c89b302a65b7a9dbc791ed6037643037a3bbd0df4389729"),
    ("Darwin", "x64"): ("macos-x64", "0a9304821394e6e651ed04b538ae975ac1de2ced64fcdec6c41acdc03fa1d23b"),
    ("Darwin", "arm64"): ("macos-arm64", "05a86f6281aee2f9d544aad07725448fef1937510249d1733d77ce953975b463"),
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


def page(path, message, url=None, failed=False):
    esc = html.escape
    refresh = "" if failed else '<meta http-equiv="refresh" content="2">'
    link = ""
    if url:
        refresh = f'<meta http-equiv="refresh" content="0;url={esc(url, quote=True)}">'
        link = f'<p><a href="{esc(url, quote=True)}">打开本次 CT 影像</a></p>'
    content = ('<!doctype html><html lang="zh-CN"><meta charset="utf-8">' + refresh +
               '<title>CT影像对照</title><style>body{background:#151f28;color:#ecf2f7;'
               'font:18px system-ui;max-width:44em;margin:15vh auto;padding:1rem}a{color:#93c9ed}</style>'
               '<h1>CT影像对照</h1><p>' + esc(message) + '</p>' + link + '</html>')
    temp = path.with_suffix("." + uuid.uuid4().hex + ".tmp")
    temp.write_text(content, encoding="utf8")
    temp.replace(path)


def run(args):
    if args.install_dir is not None:
        root = args.install_dir.expanduser().resolve()
    else:
        home = Path.home()
        candidates = [home / "CT影像对照患者版", home / "Documents" / "CT影像对照患者版"]
        root = next((path for path in candidates if (path / "CT影像对照资料").is_dir()), candidates[0])
    source = args.source.expanduser().resolve()
    if not source.exists() or source.is_dir() and root.is_relative_to(source):
        raise ValueError("请指定原片文件夹或 ZIP，安装目录应在原片目录之外。")
    root.mkdir(parents=True, exist_ok=True)
    # A stable entry per input avoids accumulating a new file on every visit.
    key = hashlib.sha256(os.fsencode(str(source))).hexdigest()[:20]
    status = root / ("打开影像-" + key + ".html")
    receipt = status.with_suffix(".json")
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
    page(status, "正在准备患者版，完成后此窗口会自动显示影像。")
    print("正在打开本机阅片窗口。", flush=True)
    requested = webbrowser.open(status.as_uri(), new=1)
    try:
        program = install(root)
        page(status, "正在准备计算环境并导入原片，完成后会自动进入阅片。")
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
        page(status, "影像已就绪。", url=url)
        if not requested:
            webbrowser.open(url, new=1)
        print(f"装好了，点击[在你的浏览器打开]({url})。需要我在桌面建一个双击即开的快捷方式吗？", flush=True)
    except Exception as exc:
        page(status, f"打开失败：{exc}", failed=True)
        raise


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("source", type=Path)
    parser.add_argument("--install-dir", type=Path)
    parser.add_argument("--shortcut", action="store_true", help="为已打开的这组影像创建桌面快捷方式")
    try:
        run(parser.parse_args())
    except (OSError, ValueError, KeyError, subprocess.SubprocessError) as exc:
        sys.exit(str(exc))
