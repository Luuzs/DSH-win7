# CFH Win7 便携版 2026.12.08.9

此目录记录员工完整版 ZIP 的便携版实现。启动流程先把桌面文件展开到临时目录，校验通过后才启用。任务栏通过用户目录中的启动器找回 CFH，桌面启动提前退出时最多自动重试一次。

| 内容 | 入口 |
| --- | --- |
| 从锁定的基础包构建 `.9` | [build_startup_release.py](build_startup_release.py) |
| 启动、校验和任务栏 | [startup-install.ps1](startup-install.ps1)、[startup-monitor.ps1](startup-monitor.ps1)、[startup-recovery.ps1](startup-recovery.ps1)、[startup-window.js](startup-window.js)、[taskbar-launcher.go](taskbar-launcher.go) |
| Office、站点设置及组件脚本 | [release-scripts/data](release-scripts/data) |
| Office 元数据、会话速度和上下文改动 | [patches](patches) |

`release-scripts` 是从员工包整理出的审阅副本。现场地址使用文档保留地址替换，站点配置和二进制介质由部署方管理。打包程序使用基础包内的原始脚本。

## 重建员工 ZIP

在 Windows 构建机准备 Python 3.11 或更新版本、Node.js、7-Zip 和 Go 1.20.14。把 `node` 和 `go` 加到 PATH，也可以用 `CFH_GO_EXE` 指向 `go.exe`。7-Zip 使用 `%ProgramFiles%` 下的安装位置。

```powershell
python cfh-win7/build_startup_release.py D:/input/CFH-Win7-x64-2026.12.04.2.zip D:/output/CFH-Win7-x64-2026.12.08.9.zip
```

| 文件 | SHA-256 |
| --- | --- |
| 已发布基础包 `2026.12.04.2` | `9633a84e069596f0265b968a8a40bc3e65f340840f2f7bcaf396a93bf5b0c3ee` |
| 内网已发布包 `2026.12.08.9` | `b5aa35cca5e22449bae6013fb92c6053855b789e0135d0e9c76183bd50a76ea9` |

打包脚本验证基础包摘要、更新 Electron ASAR 完整性索引，并检查输出 ZIP 的 CRC。GitHub 目录中的装配入口从上述基础包开始，底层依赖的源码与获取方式见仓库根目录。发布摘要用于识别已发布的 ZIP。不同构建目录和压缩工具可能产生不同的归档字节。

Win7 普通用户验收中，系统重启后从任务栏启动，桌面在一次自动重试后显示。首页、插件页和工作区选择器可操作，观察约五分钟。该次验收涵盖桌面启动及交互。
