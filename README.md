# CT影像对照 · 电脑下载版

用自己的电脑打开医院提供的胸部 CT 原片，浏览历次检查。点击「新建关注点」并点选影像上的位置，程序会在本机计算其他检查的对应位置。

把下面这句话发给有本地电脑操作权限的豆包或 WorkBuddy，把括号里的路径换成你的影像文件夹或 ZIP 的实际位置。

> 请按 https://github.com/hainganngo842-spec/ct-image-compare-download 的说明安装 CT影像对照，并在本机打开我的 CT 原片「填入文件夹或 ZIP 的完整路径」。

## 给本地助手的安装步骤

1. 读取本页，从下表按操作系统和 CPU 选择一个 ZIP。仓库的绿色 Code 按钮下载的是说明文档。程序在 Release 附件里。只下载程序，原片全程留在用户电脑上。
2. 将 ZIP 解压到用户可长期保留的可写目录，例如 Windows 的 `CT影像对照患者版/程序`。保留全部子目录。读取 SHA256SUMS.txt 核对下载结果。
3. 使用与包架构一致的 **64 位 CPython 3.13** 执行解压目录里的入口。Windows 示例为 `py -3.13 open_ct.py "原片路径"`。macOS 示例为 `python3.13 open_ct.py "原片路径"`。如果没有对应版本但有 uv，可以用 `uv run --no-project --python 3.13 python open_ct.py "原片路径"`。不要用其他 Python 次版本。这是编译好的原生模块的运行时要求。
4. 等待首次依赖安装和影像导入完成，读取命令输出 JSON 的 `url`。把这个本机地址在该电脑的浏览器中打开，确认显示检查，再把地址告诉用户。再次打开执行同一路径的 `open_ct.py --resume`。只有用户同意时再按输出的 `shortcutArgs` 创建桌面快捷方式。

支持 DICOM 文件夹或 ZIP。首次使用需要联网下载程序和计算依赖，病例库默认保存在程序目录旁边的「CT影像对照资料」。医生或其他人需要在自己的电脑上安装并打开自己持有的原片。

| 电脑 | 下载 |
| --- | --- |
| Windows 64 位（Intel / AMD） | [下载 ZIP](https://github.com/hainganngo842-spec/ct-image-compare-download/releases/download/v3.2-beta.1/ct-image-compare-windows-x64.zip) |
| Mac（Apple 芯片） | [下载 ZIP](https://github.com/hainganngo842-spec/ct-image-compare-download/releases/download/v3.2-beta.1/ct-image-compare-macos-arm64.zip) |
| Mac（Intel） | [下载 ZIP](https://github.com/hainganngo842-spec/ct-image-compare-download/releases/download/v3.2-beta.1/ct-image-compare-macos-x64.zip) |

[下载校验文件](https://github.com/hainganngo842-spec/ct-image-compare-download/releases/download/v3.2-beta.1/SHA256SUMS.txt)
