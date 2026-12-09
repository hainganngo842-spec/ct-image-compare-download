#!/bin/sh
set -eu
fail() { printf '打开失败。%s\n' "$1" >&2; exit 1; }
[ "$#" -gt 0 ] || fail '请提供原片文件夹或 ZIP 的完整路径。'
case "$(uname -m)" in
arm64) platform=macos-arm64 ;;
x86_64) platform=macos-x64 ;;
*) fail '请在 Apple 芯片或 Intel 芯片的 Mac 上打开。' ;;
esac
root="$HOME/CT影像对照患者版"
if [ ! -d "$root/CT影像对照资料" ] && [ -d "$HOME/Documents/CT影像对照患者版/CT影像对照资料" ]; then
    root="$HOME/Documents/CT影像对照患者版"
fi
need_dir=0
for arg do
    if [ "$need_dir" -eq 1 ]; then root=$arg; need_dir=0
    elif [ "$arg" = '--install-dir' ]; then need_dir=1
    fi
done
[ "$need_dir" -eq 0 ] || fail '请提供完整的安装目录。'
physical() {
    if [ -d "$1" ]; then (cd -P -- "$1" && pwd -P)
    else printf '%s/%s\n' "$(physical "$(dirname -- "$1")")" "$(basename -- "$1")"
    fi
}
root=$(physical "$root")
if [ -d "$1" ]; then
    source=$(physical "$1")
    case "$root/" in "$source/"*) fail '请选择原片目录之外的安装位置。' ;; esac
fi
mkdir -p "$root" || fail '无法创建患者安装目录。'
temp=$(mktemp -d "$root/.patient-stage.XXXXXX") || fail '无法准备安装目录。'
lock="$root/.patient-install.lock"
lock_held=0
cleanup() {
    [ "$lock_held" -eq 0 ] || rmdir "$lock" 2>/dev/null || true
    rm -rf "$temp" 2>/dev/null || true
}
trap cleanup EXIT
trap 'exit 1' HUP INT TERM
read_value() { /usr/bin/plutil -extract "$1" raw -o - "$temp/manifest.json" 2>/dev/null; }
valid_version() { printf '%s\n' "$1" | grep -Eq '^v[0-9]+\.[0-9]+-beta\.[0-9]+$'; }
stamp="$(date +%s)-$$"
version=''
for manifest in \
    'https://raw.githubusercontent.com/hainganngo842-spec/ct-image-compare-download/main/manifest.json?source=patient' \
    'https://api.github.com/repos/hainganngo842-spec/ct-image-compare-download/contents/manifest.json?ref=main'
do
    if curl -q -fLs --proto '=https' --proto-redir '=https' --connect-timeout 4 --max-time 7 --max-filesize 65536 \
        -H 'Cache-Control: no-cache' -H 'Accept: application/vnd.github.raw+json' -o "$temp/manifest.json" "$manifest&fresh=$stamp"
    then
        candidate=$(read_value version || true)
        minimum=$(read_value minVersion || true)
        if valid_version "$candidate" && valid_version "$minimum" &&
            [ "$(printf '%s\n%s\n' "$minimum" "$candidate" | sort -t . -k1.2n,1 -k2n,2 -k3n,3 | tail -n1)" = "$candidate" ]
        then version=$candidate; break
        fi
    fi
done
[ -n "$version" ] || fail '无法读取当前患者版清单，请检查网络后重试。'
waited=0
until mkdir "$lock" 2>/dev/null; do
    waited=$((waited+1))
    [ "$waited" -lt 14 ] || fail '另一份患者版正在准备，请稍后重试。'
    sleep 1
done
lock_held=1
install_archive() {
    kind=$1; name=$2; dest=$3; probe=$4
    base="platforms.$platform.$kind"
    digest=$(read_value "$base.sha256") || fail '患者版清单中的校验信息无效。'
    [ "$(read_value "$base.file")" = "$name" ] &&
        printf '%s\n' "$digest" | grep -Eq '^[a-f0-9]{64}$' || fail '患者版清单中的安装包校验信息无效。'
    if [ -f "$dest/$probe" ] && [ -f "$dest/.package-sha256" ] &&
        [ "$(cat "$dest/.package-sha256")" = "$digest" ]; then return 0; fi
    [ ! -e "$dest" ] || fail '发现未完成的安装，请换一个安装目录后重试。'
    valid=''
    for i in 0 1 2; do
        url=$(read_value "$base.urls.$i" || true)
        case "$url" in https://*/*) ;; *) continue ;; esac
        if curl -q -fLs --proto '=https' --proto-redir '=https' --connect-timeout 4 --speed-time 6 --speed-limit 16384 --max-time 900 -o "$temp/$name" "$url" &&
            printf '%s  %s\n' "$digest" "$temp/$name" | /usr/bin/shasum -a 256 -c - >/dev/null 2>&1
        then valid=yes; break
        fi
    done
    [ -n "$valid" ] || fail '无法下载或校验患者安装包，请检查网络后重试。'
    stage="$temp/$kind"
    mkdir "$stage"
    if [ "$kind" = 'runtime' ]; then /usr/bin/tar -xzf "$temp/$name" -C "$stage" >/dev/null 2>&1
    else /usr/bin/ditto -x -k "$temp/$name" "$stage" >/dev/null 2>&1
    fi || fail '患者安装包未能展开。'
    [ -f "$stage/$probe" ] || fail '患者安装包缺少启动文件。'
    printf '%s\n' "$digest" > "$stage/.package-sha256" || fail '未能记录安装包校验值。'
    mv "$stage" "$dest" || fail '未能完成患者版安装。'
}
digest=$(read_value "platforms.$platform.runtime.sha256") || fail '患者版运行时校验信息无效。'
printf '%s\n' "$digest" | grep -Eq '^[a-f0-9]{64}$' || fail '患者版运行时校验信息无效。'
runtime="$root/runtime-$platform-$digest"
app="$root/$version-$platform"
install_archive runtime "ct-runtime-$platform.tar.gz" "$runtime" bin/python3
install_archive app "ct-image-compare-$platform.zip" "$app" open_ct.py
rmdir "$lock"
lock_held=0
"$runtime/bin/python3" -B -X utf8 "$app/open_ct.py" --patient "$version" "$@"
