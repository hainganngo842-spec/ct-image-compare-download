#!/bin/sh
set -eu
[ "$#" -gt 0 ] || { printf '%s\n' '请传入原片文件夹或 ZIP 的完整路径。' >&2; exit 2; }
entry='https://raw.githubusercontent.com/hainganngo842-spec/ct-image-compare-download/main/start_ct.py'
uv_release='https://github.com/astral-sh/uv/releases/download/0.13.13'
proxy='https://gh-proxy.org/'
python_mirror="${proxy}https://github.com/astral-sh/python-build-standalone/releases/download"
test_python() {
    [ -n "$1" ] && "$1" -I -c 'import sys,struct; sys.exit(not (sys.implementation.name=="cpython" and sys.version_info[:2]==(3,13) and struct.calcsize("P")==8))' >/dev/null 2>&1
}
temp=$(mktemp -d "${TMPDIR:-/tmp}/ct-bootstrap.XXXXXX")
trap 'rm -rf "$temp"' EXIT
runner=''
for name in python3.13 python3; do
    candidate=$(command -v "$name" || true)
    # Apple's command-line developer-tool stub can prompt when invoked.
    case "$candidate" in /usr/bin/python3|/usr/bin/python3.13) continue ;; esac
    if test_python "$candidate"; then runner=$candidate; break; fi
done
if [ -z "$runner" ]; then
    root="$HOME/.local/share/ct-image-compare"
    uv="$root/uv/uv"
    if [ ! -x "$uv" ] && command -v uv >/dev/null 2>&1; then
        candidate=$(command -v uv)
        # A usable uv must support isolated managed installs and --no-bin.
        if "$candidate" python install --help 2>/dev/null | grep -q -- --no-bin; then uv=$candidate; fi
    fi
    if [ ! -x "$uv" ]; then
        case "$(uname -m)" in
            arm64) arch=aarch64; digest=9e859ab62a9ad9a37ad8f33bb6982fd1529f1d6cd166355b77eb30fec703a5e5 ;;
            x86_64) arch=x86_64; digest=3d03adbdd9f943190a6cc21042396d084f5389a2f2fdeea947616ed8f39d90f5 ;;
            *) printf '%s\n' '请在 Apple 芯片或 Intel 芯片的 Mac 上运行。' >&2; exit 1 ;;
        esac
        printf '%s\n' '正在下载便携运行工具。' >&2
        name="uv-$arch-apple-darwin"
        verified=''
        url="$uv_release/$name.tar.gz"
        for address in "$url" "$proxy$url"; do
            if curl --connect-timeout 8 --max-time 90 -fLsS -o "$temp/uv.tar.gz" "$address" &&
               printf '%s  %s\n' "$digest" "$temp/uv.tar.gz" | /usr/bin/shasum -a 256 -c - >/dev/null; then
                verified=yes
                break
            fi
        done
        if [ -z "$verified" ]; then
            printf '%s\n' '便携运行工具下载或校验失败。请检查网络后重新打开影像。' >&2
            exit 1
        fi
        tar -xzf "$temp/uv.tar.gz" -C "$temp" "$name/uv"
        mkdir -p "$root/uv"
        staged=$(mktemp "$root/uv/.uv.XXXXXX")
        cp "$temp/$name/uv" "$staged"
        chmod 700 "$staged"
        mv -f "$staged" "$uv"
    fi
    export UV_PYTHON_INSTALL_DIR="$root/python" UV_CACHE_DIR="$root/uv-cache" UV_HTTP_TIMEOUT=20 UV_HTTP_RETRIES=1
    runner=$("$uv" --no-config python find --managed-python 3.13 2>/dev/null || true)
    if ! test_python "$runner"; then
        "$uv" --no-config python install --managed-python --no-bin 3.13 >&2 ||
            "$uv" --no-config python install --managed-python --no-bin --mirror "$python_mirror" 3.13 >&2
        runner=$("$uv" --no-config python find --managed-python 3.13)
    fi
    if ! test_python "$runner"; then
        printf '%s\n' '找不到可用的 64 位 Python 3.13。' >&2
        exit 1
    fi
fi
curl --connect-timeout 8 --max-time 30 -fLsS -o "$temp/start_ct.py" "$entry"
"$runner" -X utf8 "$temp/start_ct.py" "$@"
