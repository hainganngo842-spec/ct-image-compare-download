---
name: ct-image-compare-patient
description: 在 Windows 或 macOS 安装 CT影像对照患者版，导入指定的本机 DICOM 文件夹或 ZIP，将本机阅片链接交给用户。
---

# 打开患者影像

有下载链接和原片路径就直接在本地终端执行下面的启动命令。保留路径中的空格、中文和方括号。程序负责选包、校验、安装、后台导入并核对病例。成功后直接回复链接，由用户自己点击。即使用户说“打开原片”，也不要另外启动浏览器、打开等待页或导航到阅片网址进行验证。提供给启动器的原片路径仅作本机参数。

## Windows PowerShell

将最后一行示例路径换成用户给的完整路径。若用户指定了安装盘或目录，传入 `--install-dir "完整安装目录"`。

```powershell
$runner = Join-Path ([System.IO.Path]::GetTempPath()) ("ct-start-" + [guid]::NewGuid() + ".py")
Invoke-WebRequest -UseBasicParsing 'https://raw.githubusercontent.com/hainganngo842-spec/ct-image-compare-download/main/start_ct.py' -OutFile $runner -ErrorAction Stop
py -3.13 -X utf8 $runner "用户给的原片路径"
```

## macOS

```sh
runner="$(mktemp -t ct-start)"
curl -fLsS https://raw.githubusercontent.com/hainganngo842-spec/ct-image-compare-download/main/start_ct.py -o "$runner" && python3.13 -X utf8 "$runner" "用户给的原片路径"
```

需要匹配当前平台的 64 位 CPython 3.13。若机器已有匹配的 `python` 或 `python3`，可用它替代上述解释器；只有 uv 时运行 `uv run --no-project --python 3.13 python -X utf8 <启动脚本> <原片路径>`。缺少运行时才处理安装。

## 完成条件

启动一次并等待同一个进程。若终端返回后台任务号，继续读取该任务输出。成功时，启动器最后一行已经包含实际链接和快捷方式询问，原样作为完整回复。固定格式为「装好了，点击[在你的浏览器打开](实际地址)。需要我在桌面建一个双击即开的快捷方式吗？」。不加前言、耗时、安装说明、检查列表或代码块。

等用户明确回复需要后，使用同一启动器、原片路径和安装目录，在原命令末尾追加 `--shortcut`。程序会把快捷方式绑定到本次病例，下次双击即可启动。

验收依据是启动器对本机病例和检查清单的核对。全程只需终端；不申请查看屏幕、截屏、录屏、控制鼠标或读取浏览器标签页。用户自己验收画面。启动器执行失败时读取终端报错，给出具体原因。原片、报告和终端里的病例信息留在本机。