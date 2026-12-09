"""Build a startup-fixed CFH ZIP from the exact published 2026.12.04.2 release."""
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
from zipfile import ZipFile

here = Path(__file__).resolve().parent
from release_helpers import digest, once, patch_member, verify

base_hash = "9633a84e069596f0265b968a8a40bc3e65f340840f2f7bcaf396a93bf5b0c3ee"
base_version = "2026.12.04.2"
version = "2026.12.08.9"
seven = Path(os.environ["ProgramFiles"]) / "7-Zip/7z.exe"


def patch_window(js):
    helpers = (here / "startup-window.js").read_text(encoding="utf8")
    js = once(js, "async function openWelcomeWindow(locale, operations) {",
              helpers + "\nasync function openWelcomeWindow(locale, operations) {")
    js = once(js, "const window = new BrowserWindow(welcomeWindowOptions(process.platform, locale));",
              "const window = new BrowserWindow(welcomeWindowOptions(process.platform, locale));\n\tcfhSetRelaunch(window);")
    js = once(js, "const window = createWindow(appPreload, false, true);",
              "const window = createWindow(appPreload, false, true);\n\t\tcfhSetRelaunch(window);")
    js = once(js, "function reportFatal(error, source) {",
              "function reportFatal(error, source) {\n\tcfhRecordStartupFailure(source, error);")
    js = once(js, "const finishQuit = () => {",
              "const finishQuit = () => {\n\t\tcfhMarkQuitRequested();")
    js = once(js, "if (activate) window.show();\n\t\telse window.showInactive();",
              "if (activate) window.show();\n\t\telse window.showInactive();\n\t\tcfhWindowReady(window);")
    return once(js, 'window.show();\n\t\toperations.analytics?.("auth_page_view", {});',
                'window.show();\n\t\tcfhWindowReady(window);\n\t\toperations.analytics?.("auth_page_view", {});')


def patch_script(ps, hashes, archive, asar, exe):
    ps = re.sub(r"\r+\n", "\n", ps)
    for old, path in zip(hashes, (archive, asar, exe)):
        ps = once(ps, old, digest(path))
    ps = once(ps, "ready-market-" + hashes[0][:12], "ready-cfh-" + digest(archive)[:12])
    begin = ps.index("        Add-Type -AssemblyName System.Windows.Forms")
    end = ps.index("        try {", begin)
    setup = "\n".join(line[4:] for line in ps[begin:end].splitlines())
    setup = once(setup, "$window.Show()", "$label.Text='正在准备 CFH，请稍候…'\n    $window.Show()\n    [Windows.Forms.Application]::DoEvents()")
    setup = once(setup, "$label.Dock='Top'", "$label.Dock='Top'\n    $label.Height=30")
    ps = ps[:begin] + ps[end:]
    ps = once(ps, "$upd=Join-Path $kit 'office-check'", "$window=$null")
    lock = "$lock=[IO.File]::Open((Join-Path $data 'prepare.lock'),'OpenOrCreate','ReadWrite','None')"
    ps = once(ps, "    " + lock, """    try {
        """ + lock + """
    } catch [IO.IOException] {
        if(([Runtime.InteropServices.Marshal]::GetHRForException($_.Exception.GetBaseException()) -band 65535) -eq 32){return}
        throw
    }""")
    anchor = "    $exe=Join-Path $rtDir 'DeepSeek Harness.exe'"
    ps = once(ps, anchor, setup + "\n" + anchor + """
    $activeRuntime=$false
    foreach($running in @(Get-Process -Name 'DeepSeek Harness' -ErrorAction SilentlyContinue)){
        try {
            if($running.Path -eq $exe){$activeRuntime=$true}
            if($running.Path -and $running.Path -ne $exe -and $running.Path.StartsWith(($data+'\\'),[StringComparison]::OrdinalIgnoreCase)){
                throw '检测到旧版 CFH 仍在运行。请从旧版的「应用 → 退出」关闭程序，再打开新版。'
            }
        } finally {$running.Dispose()}
    }""")
    ps = once(ps, "        Record '校验桌面压缩包'", "        $label.Text='正在校验桌面文件，请稍候…'\n        [Windows.Forms.Application]::DoEvents()\n        Record '校验桌面压缩包'")
    ps = once(ps, "        } finally {$window.Dispose()}", "        } finally { $label.Text='正在校验已展开的桌面…' }")
    ps = once(ps, "    $stage='加载员工配置'\n    Record $stage",
              "    $stage='加载员工配置'\n    $label.Text='正在加载个人配置，请稍候…'\n    [Windows.Forms.Application]::DoEvents()\n    Record $stage")
    office = ps.index("    if(!(Test-Path -LiteralPath $modeFile)){", ps.index("    & $py"))
    end = ps.index("\n} catch {\n    $reason=", office)
    applied = "    if(Test-Path -LiteralPath $modeFile){$env:CFH_PDF_ENGINE=[IO.File]::ReadAllText($modeFile)}\n"
    monitor = (here / "startup-monitor.ps1").read_text("utf8").replace("$info.EnvironmentVariables['VK_DRIVER_FILES']", "$env:VK_DRIVER_FILES").replace("$info.EnvironmentVariables['VK_ICD_FILENAMES']", "$env:VK_ICD_FILENAMES").splitlines()
    ps = ps[:office] + applied + "\n".join("    " + line if line else "" for line in monitor) + ps[end:]
    ps = once(ps, "    $reason=$_.Exception.Message", "    $reason=$_.Exception.Message\n    if($window){$window.Hide()}")
    ps = once(ps, "} finally {if($lock){$lock.Close()}}", "} finally {if($window){$window.Dispose()};if($lock){$lock.Close()}}")
    start = ps.index("    $complete=")
    end = ps.index("    $siteDoc=", start)
    install = (here / "startup-install.ps1").read_text("utf8")
    install = install.replace("@EXE_SHA256@", digest(exe)).replace("@ASAR_SHA256@", digest(asar))
    install = install.replace("@INSTALL_BYTES@", str(runtime_size(archive)))
    ps = ps[:start] + "\n".join("    " + line if line else "" for line in install.splitlines()) + """
    $stage='设置任务栏入口'
    $pinLauncher=Set-CfhTaskbarEntry
""" + ps[end:]
    a = ps.index("    & $py")
    b = ps.index("    $modeFile=", a)
    ps = ps[:a] + """    foreach($config in @('profile.py','extras.py')){
        $stage='加载员工配置 '+$config
        $arguments='"'+(Join-Path $kit $config)+'"'
        if($config -eq 'extras.py'){$arguments+=' configure "'+$kit+'"'}
        try {
            $code=Invoke-CfhStage $py $arguments 75
        } catch [TimeoutException] {
            Record ($_.Exception.Message+' 正在自动重试。')
            $code=Invoke-CfhStage $py $arguments 75
        }
        if(@(-1073741515,-1073741511,-1073741701) -contains $code){
            Record ('配置进程加载失败，正在从交付包修复运行库，退出码 '+$code)
            Repair-CfhRuntime
            $code=Invoke-CfhStage $py $arguments 75
        }
        if($code -ne 0){throw ('配置加载失败，退出码 '+$code)}
    }
""" + ps[b:]
    helper = (here / "startup-recovery.ps1").read_text("utf8")
    return once(ps, "try {\n    try {", helper + "\ntry {\n    try {")


def runtime_inventory(archive):
    output = subprocess.check_output([seven, "l", "-slt", "-ba", "-sccUTF-8", archive], encoding="utf8")
    entries = []
    for block in output.split("\n\n"):
        fields = dict(line.split(" = ", 1) for line in block.splitlines() if " = " in line)
        path = fields.get("Path", "")
        if not fields.get("Attributes", "").startswith("D") and (
            path.lower().endswith((".dll", ".exe", ".node", ".asar")) or path == "vk_swiftshader_icd.json"
        ):
            entries.append(fields["Size"] + "|" + path.replace("/", "\\"))
    if len(entries) < 100:
        raise ValueError("Incomplete native runtime inventory")
    return ("\r\n".join(entries) + "\r\n").encode("utf-8-sig")


def runtime_size(archive):
    listing = subprocess.check_output([seven, "l", "-slt", "-ba", "-sccUTF-8", archive], encoding="utf8")
    return sum(int(size) for size in re.findall(r"^Size = (\d+)$", listing, re.MULTILINE))


def build(source, target, work):
    verify(source, base_hash)
    with ZipFile(source) as old:
        archive = Path(old.extract("data/desktop.7z", work))
        desktop = work / "desktop"
        subprocess.run([seven, "x", "-bso0", "-o" + str(desktop), archive,
                        "DeepSeek Harness.exe", "resources/app.asar"], check=True)
        asar, exe = desktop / "resources/app.asar", desktop / "DeepSeek Harness.exe"
        hashes = [digest(p) for p in (archive, asar, exe)]
        js = patch_member(desktop, "lib/main.js", patch_window)
        syntax = work / "main.mjs"
        syntax.write_text(js, "utf8")
        subprocess.run(["node", "--check", syntax], check=True)
        subprocess.run([seven, "u", "-bso0", "-mx=3", "-mmt=2", archive,
                        "DeepSeek Harness.exe", "resources/app.asar"], cwd=desktop, check=True)
        subprocess.run([seven, "t", "-bso0", archive], check=True)
        ps = patch_script(old.read("data/start.ps1").decode("utf-8-sig"), hashes, archive, asar, exe)
        pin = work / "CFH-Launcher.exe"
        go = os.environ.get("CFH_GO_EXE", "go")
        subprocess.run([go, "build", "-trimpath", "-ldflags=-s -w -H windowsgui", "-o", pin, here / "taskbar-launcher.go"],
                       check=True, env=dict(os.environ, GOOS="windows", GOARCH="amd64", CGO_ENABLED="0",
                                            GOTOOLCHAIN="local", GOCACHE=str(work / "go-cache")))
        guide = old.read("先读我.txt").decode("utf-8-sig").replace("\r", "")
        guide = guide.replace("等待首次展开和 Office 自检完成。", "等待首次展开完成。").replace("以后从同一个 CFH.exe 启动。", "")
        guide = f"""CFH Win7 便携完整版 {version}

完整解压 ZIP 后双击 CFH.exe 一次，等待主窗口打开。首次启动会检查可用空间，完整校验运行库后才启用桌面。
已经固定旧版任务栏图标的员工请先取消固定。新版主窗口打开后，右键任务栏上的 CFH 图标，选择「将此程序锁定到任务栏」。以后点该图标打开即可。
移动解压目录前请从「应用 → 退出」完全关闭 CFH。移动后点原任务栏图标，按提示选新位置的 CFH.exe。也可以在新位置直接打开一次，任务栏入口会记住新位置。
Win7 桌面使用软件绘制并关闭 WebGL 和硬件视频解码，避免旧显卡驱动初始化失败时窗口闪退。
若提示启动失败，请把 %LOCALAPPDATA%\\CFH-Portable\\last-start.log 交给 IT。首次启动按需展开，Office 转换引擎在使用预览时自动选择。

""" + guide
        with ZipFile(target.with_suffix(".part"), "w") as out:
            out.write(pin, "data/CFH-Launcher.exe")
            out.writestr("data/runtime-required.txt", runtime_inventory(archive))
            for item in old.infolist():
                name = item.filename
                if name == "data/desktop.7z":
                    out.write(archive, name)
                elif name == "data/start.ps1":
                    out.writestr(item, ps.replace("\n", "\r\n").encode("utf-8-sig"))
                elif name == "先读我.txt":
                    out.writestr(item, guide.replace("\n", "\r\n").encode("utf-8-sig"))
                elif name.endswith("/diagnose.ps1"):
                    previous = "ready-market-" + hashes[0][:12]
                    diagnostic = old.read(item).decode("utf-8-sig")
                    out.writestr(item, once(diagnostic, "'" + previous + "'",
                                           "'ready-cfh-" + digest(archive)[:12] + "','" + previous + "'").encode("utf-8-sig"))
                else:
                    with old.open(item) as src, out.open(item, "w", force_zip64=True) as dst:
                        shutil.copyfileobj(src, dst, 1024**2)
        with ZipFile(target.with_suffix(".part")) as release:
            if release.testzip() is not None:
                raise ValueError("ZIP CRC check failed")
        target.with_suffix(".part").replace(target)
        print(target, target.stat().st_size, digest(target), flush=True)


if __name__ == "__main__":
    source, target = map(lambda p: Path(p).resolve(), sys.argv[1:])
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="cfh-startup-", dir=target.parent) as folder:
        build(source, target, Path(folder))
