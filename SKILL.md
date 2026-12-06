---
name: ct-image-compare-patient
description: 在 Windows 或 macOS 安装 CT影像对照患者版，导入指定的本机 DICOM 文件夹或 ZIP，将本机阅片链接交给用户。
---

# 打开患者影像

用户给出本技能链接和原片路径，就按下列流程在本机准备病例，并把可点击的阅片链接发回聊天。即使用户只说“帮我打开 CT”，也执行完整流程，无需用户补充操作要求。

## 执行边界

1. 唯一输入是用户给出的影像目录或 ZIP 路径。如果用户原样保留了示例占位符，只问原片的完整路径；已经给出路径就直接使用。保留空格、中文和方括号，把路径直接传给启动器。选包、校验、检查识别、导入和服务自检均由启动器完成。
2. 只用终端启动一次。运行中只等待或读取同一进程的输出。始终不要为此任务调用“操作电脑”、请求桌面控制、查看屏幕、截图、打开或切换浏览器，也不要用终端命令间接执行这些动作。
3. **启动器正常退出并输出阅片链接就是完成。下一步只能发送最终回复。** 把最后一行原样发给用户，然后结束本次任务。不再调用工具，不再检查端口、窗口、浏览器标题、画面或检查数量。浏览器有没有运行、用户有没有点开，都不影响交付。
4. 启动失败时，只依据退出码和终端错误排查。终端权限不可用时说明原因；不要改为申请接管桌面。只有用户发来明确同意创建快捷方式的新消息，才执行快捷方式步骤。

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