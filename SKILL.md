---
name: ct-image-compare-patient
description: 在 Windows 或 macOS 安装 CT影像对照患者版，导入指定的本机 DICOM 文件夹或 ZIP，将本机阅片链接交给用户。
---

# 打开患者影像

用户给出本技能链接和原片路径，就按下列流程在本机准备病例，并把可点击的阅片链接发回聊天。即使用户只说“帮我打开 CT”，也执行完整流程，无需用户补充操作要求。

## 执行边界

1. 读取本条消息给出的原片文件夹或 ZIP。把原路径作为单个字面量参数传入，保留路径内部的括号、空格和中文。只有示例占位符未替换时才询问路径。每次收到打开请求，都从下面的公开地址取启动器，用本次原片路径运行。历史链接、样例影像和旧任务输出不能用来完成新请求。
2. 在用户本机用终端运行一次，等待该进程退出。保留患者的豆包、WorkBuddy、系统默认浏览器和文件关联设置。准备阶段无需桌面控制、截图、启动浏览器或切换窗口。
3. 患者点击聊天里的一个入口，系统默认浏览器须直接在前台显示所选病例。启动器核对病例、检查数量和页面版本。聊天客户端负责响应点击。准备好病例只代表本机服务就绪。
4. 启动失败时，只依据退出码和终端错误排查。终端权限不可用时说明原因；不要改为申请接管桌面。只有用户发来明确同意创建快捷方式的新消息，才执行快捷方式步骤。

## 交付患者的阅片入口

启动器的 `localFile` 是 Windows 或 macOS 的本机网址文件。仅使用客户端支持的一键“用系统应用打开本地文件”的交付方式，回复“装好了，点击「打开 CT 影像」。需要我在桌面建一个双击即开的快捷方式吗？” 让这唯一一个可点击的入口对应本次文件。入口存放在患者版目录，浏览器由患者点击打开。

若当前客户端只支持网页预览、附件下载或打开文件夹，说明“影像已在本机准备好，当前聊天入口还不能一键打开系统默认浏览器。” 不交付会打开内置页的普通网页链接或中转页，不要求患者修改客户端设置。

## Windows PowerShell

将最后一行示例路径换成用户给的完整路径。常规请求只传原片路径，启动器自行选包和管理病例。仅当用户明确指定安装目录时才传 `--install-dir "完整安装目录"`。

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

## 成功后的下一步

同一组原片再次打开时可能返回相同地址。用户专门询问是否首次导入时，依据本次运行记录中启动前的病例状态回答。

用户随后同意创建快捷方式时，给原命令追加 `--shortcut`，沿用当时的原片路径和安装目录。如果临时启动脚本已清理，可按上面的地址重新下载。此步骤读取已导入病例的记录，即使原片盘已拔出也可以执行。快捷方式会在用户双击时打开对应病例。

原片、报告和终端里的病例信息全程留在本机。
