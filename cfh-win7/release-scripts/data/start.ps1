$ErrorActionPreference='Stop'
$kit=$env:CFH_PORTABLE_KIT
$data=$env:CFH_PORTABLE_DATA
$expected='664ca49157525f86f5e02c9bcb8b9d6233fc308e016526e276a96713dbededd9'
$rtDir=Join-Path $data 'ready-cfh-664ca4915752'
$marker=Join-Path $rtDir '.complete'
$log=Join-Path $data 'last-start.log'
$lock=$null
$window=$null
$stage='取得启动锁'
function Record($text) {
    [IO.File]::AppendAllText($log,([DateTime]::Now.ToString('s')+' '+$text+[Environment]::NewLine),[Text.Encoding]::UTF8)
}
function HashFile($path) {
    $file=[IO.File]::OpenRead($path)
    $sha=[Security.Cryptography.SHA256]::Create()
    try {return [BitConverter]::ToString($sha.ComputeHash($file)).Replace('-','').ToLowerInvariant()}
    finally {$file.Close();$sha.Clear()}
}
function Stop-CfhChild($process) {
    if($process.HasExited){return}
    # Target only the process created by this launch and its children.
    $info=New-Object Diagnostics.ProcessStartInfo
    $info.FileName=Join-Path $env:SystemRoot 'System32\taskkill.exe'
    $info.Arguments='/PID '+$process.Id+' /T /F'
    $info.UseShellExecute=$false
    $info.CreateNoWindow=$true
    try {
        $killer=[Diagnostics.Process]::Start($info)
        try {if(!$killer.WaitForExit(3000)){$killer.Kill()}}
        finally {$killer.Dispose()}
    } catch {Record ('进程树清理不可用：'+$_.Exception.Message)}
    if(!$process.HasExited){
        try {$process.Kill()} catch {if(!$process.HasExited){throw}}
    }
    if(!$process.WaitForExit(3000)){throw '无法结束本次启动卡住的进程。'}
}

function Invoke-CfhStage($file,$arguments,$seconds) {
    $info=New-Object Diagnostics.ProcessStartInfo
    $info.FileName=$file
    $info.Arguments=$arguments
    $info.UseShellExecute=$false
    $info.CreateNoWindow=$true
    $child=[Diagnostics.Process]::Start($info)
    try {
        $elapsed=[Diagnostics.Stopwatch]::StartNew()
        while(!$child.WaitForExit(125)){
            [Windows.Forms.Application]::DoEvents()
            if($elapsed.Elapsed.TotalSeconds -ge $seconds){
                Stop-CfhChild $child
                throw (New-Object -TypeName System.TimeoutException -ArgumentList @($stage+'超时（'+$seconds+' 秒）。'))
            }
        }
        return $child.ExitCode
    } finally {$child.Dispose()}
}

function Set-CfhTaskbarEntry {
    $pinDir=Join-Path $data 'Launch'
    [void][IO.Directory]::CreateDirectory($pinDir)
    $pin=Join-Path $pinDir 'CFH-Launcher.exe'
    $source=Join-Path $kit 'CFH-Launcher.exe'
    if(![IO.File]::Exists($pin) -or (HashFile $pin) -ne (HashFile $source)){
        $next=$pin+'.tmp'
        [IO.File]::Copy($source,$next,$true)
        if([IO.File]::Exists($pin)){[IO.File]::Replace($next,$pin,$pin+'.previous')}
        else {[IO.File]::Move($next,$pin)}
    }
    $destination=Join-Path $pinDir 'package-path.txt'
    $next=$destination+'.tmp'
    [IO.File]::WriteAllText($next,(Join-Path (Split-Path $kit -Parent) 'CFH.exe'),[Text.Encoding]::UTF8)
    if([IO.File]::Exists($destination)){[IO.File]::Replace($next,$destination,$destination+'.previous')}
    else {[IO.File]::Move($next,$destination)}
    return $pin
}

try {
    try {
        $lock=[IO.File]::Open((Join-Path $data 'prepare.lock'),'OpenOrCreate','ReadWrite','None')
    } catch [IO.IOException] {
        if(([Runtime.InteropServices.Marshal]::GetHRForException($_.Exception.GetBaseException()) -band 65535) -eq 32){return}
        throw
    }
    [IO.File]::WriteAllText($log,'',[Text.Encoding]::UTF8)
    $stage='准备便携桌面'
    Add-Type -AssemblyName System.Windows.Forms
    $window=New-Object Windows.Forms.Form
    $window.Text='CFH 首次启动'
    $window.Width=440
    $window.Height=115
    $window.StartPosition='CenterScreen'
    $window.ControlBox=$false
    $label=New-Object Windows.Forms.Label
    $label.Dock='Top'
    $label.Height=30
    $window.Controls.Add($label)
    $progress=New-Object Windows.Forms.ProgressBar
    $progress.Style='Marquee'
    $progress.Dock='Bottom'
    $window.Controls.Add($progress)
    $label.Text='正在准备 CFH，请稍候…'
    $window.Show()
    [Windows.Forms.Application]::DoEvents()
    $exe=Join-Path $rtDir 'DeepSeek Harness.exe'
    $activeRuntime=$false
    foreach($running in @(Get-Process -Name 'DeepSeek Harness' -ErrorAction SilentlyContinue)){
        try {
            if($running.Path -eq $exe){$activeRuntime=$true}
            if($running.Path -and $running.Path -ne $exe -and $running.Path.StartsWith(($data+'\'),[StringComparison]::OrdinalIgnoreCase)){
                throw '检测到旧版 CFH 仍在运行。请从旧版的「应用 → 退出」关闭程序，再打开新版。'
            }
        } finally {$running.Dispose()}
    }
    $rt=Join-Path $rtDir 'resources\runtime'
    $py=Join-Path $rt 'primary-runtime\dependencies\python\python.exe'
    $asar=Join-Path $rtDir 'resources\app.asar'
    function Find-CfhMissingRuntimeFile($root) {
        foreach($row in $runtimeInventory){
            $length,$relative=$row -split '\|',2
            $file=New-Object -TypeName IO.FileInfo -ArgumentList @((Join-Path $root $relative))
            if(!$file.Exists -or $file.Length -ne [long]$length){return $relative}
        }
    }

    function Remove-CfhTemporaryRuntime($path) {
        if(!$path -or ![IO.Directory]::Exists($path)){return}
        try {[IO.Directory]::Delete($path,$true)}
        catch {Record ('未能移除临时目录 '+$path+'：'+$_.Exception.Message)}
    }

    function Repair-CfhRuntime {
        if($activeRuntime){throw 'CFH 正在运行，请完全退出后再修复运行库。'}
        $stage='检查磁盘空间'
        $drive=New-Object -TypeName IO.DriveInfo -ArgumentList @([IO.Path]::GetPathRoot($rtDir))
        $requiredBytes=[long]1541698511 + 128MB
        if($drive.AvailableFreeSpace -lt $requiredBytes){
            $requiredGiB=[Math]::Ceiling($requiredBytes / 1GB)
            throw ('CFH 首次展开需要用户目录所在磁盘至少有 '+$requiredGiB+' GB 可用空间。请释放空间后再打开 CFH。')
        }
        $stage='校验桌面压缩包'
        $label.Text='正在校验桌面文件，请稍候…'
        [Windows.Forms.Application]::DoEvents()
        Record $stage
        $archive=Join-Path $kit 'desktop.7z'
        if((HashFile $archive) -ne $expected){throw '桌面包校验失败。请重新获取完整的交付 ZIP，将全部文件解压到新目录后再打开 CFH。'}
        $staging=$null
        $previous=$null
        $promoted=$false
        try {
            $stage='展开桌面'
            $label.Text='正在首次展开 CFH 桌面，请等待主窗口打开…'
            [Windows.Forms.Application]::DoEvents()
            for($attempt=1;$attempt -le 2;$attempt++){
                $staging=Join-Path $data ('tmp-'+[Guid]::NewGuid().ToString('N').Substring(0,12))
                [void][IO.Directory]::CreateDirectory($staging)
                Record ('展开桌面到临时目录，第 '+$attempt+' 次')
                $arguments='x -y -aoa -bso0 -bsp0 "-o\\?\'+$staging+'" "'+$archive+'"'
                try {
                    $code=Invoke-CfhStage (Join-Path $kit '7z.exe') $arguments 900
                    break
                } catch [TimeoutException] {
                    if($attempt -eq 2){throw}
                    Record ($_.Exception.Message+' 正在重新展开。')
                    Remove-CfhTemporaryRuntime $staging
                }
            }
            if($code -ne 0){throw ('桌面包展开失败，退出码 '+$code)}
            $stage='验证展开的桌面'
            $label.Text='正在验证展开的运行库，请稍候…'
            [Windows.Forms.Application]::DoEvents()
            $missing=Find-CfhMissingRuntimeFile $staging
            if($missing){throw ('展开后的运行库缺失或大小异常：'+$missing)}
            if((HashFile (Join-Path $staging 'DeepSeek Harness.exe')) -ne 'a8ff1d6cb8a5b18d51228fe5f0f6bd8cc21bd6e61a215c5ce70e23c70ee51b22' -or
               (HashFile (Join-Path $staging 'resources\app.asar')) -ne '294ee9d4bc730979c9215564bc96ad84bd324ceb39d371e82e1e18582e467373'){
                throw '展开后的桌面未通过完整性校验。'
            }
            [IO.File]::WriteAllText((Join-Path $staging '.complete'),$expected)
            $stage='启用桌面'
            if([IO.Directory]::Exists($rtDir)){
                $previous=$staging+'.previous'
                [IO.Directory]::Move($rtDir,$previous)
            }
            try {
                [IO.Directory]::Move($staging,$rtDir)
                $promoted=$true
            } catch {
                if($previous -and ![IO.Directory]::Exists($rtDir)){
                    [IO.Directory]::Move($previous,$rtDir)
                }
                throw
            }
            Record '完整校验通过，已启用桌面'
        } finally {
            Remove-CfhTemporaryRuntime $staging
            if($promoted){Remove-CfhTemporaryRuntime $previous}
        }
    }

    $runtimeInventory=[IO.File]::ReadAllLines((Join-Path $kit 'runtime-required.txt'))
    $complete=[IO.File]::Exists($marker) -and ([IO.File]::ReadAllText($marker) -eq $expected)
    if($complete -and !$activeRuntime){
        $missing=Find-CfhMissingRuntimeFile $rtDir
        if($missing){
            Record ('缓存文件缺失或大小异常：'+$missing)
            $complete=$false
        }
    }
    if(!$complete -or ![IO.File]::Exists($exe) -or ![IO.File]::Exists($py) -or ![IO.File]::Exists($asar)){
        Repair-CfhRuntime
    }
    $stage='设置任务栏入口'
    $pinLauncher=Set-CfhTaskbarEntry
    $siteDoc=New-Object Xml.XmlDocument
    $siteDoc.XmlResolver=$null
    $siteDoc.Load($env:CFH_PORTABLE_SITE)
    $env:CFH_PLUGIN_INDEX_URL=$siteDoc.DocumentElement.Address.TrimEnd('/')+'/api/packages/toolset-deps/generic/cfh-official-plugins/2026.12.04.2/index.json'
    $env:CFH_CONTEXT_WINDOW='150000'
    $windowNode=$siteDoc.SelectSingleNode('/Site/ContextWindow')
    if($windowNode){$env:CFH_CONTEXT_WINDOW=$windowNode.InnerText}
    $stage='加载员工配置'
    $label.Text='正在加载个人配置，请稍候…'
    [Windows.Forms.Application]::DoEvents()
    Record $stage
    $env:DSH_HOME=Join-Path $data 'profile'
    $env:CFH_DESKTOP=$rtDir
    $env:CFH_OFFICE=Join-Path $env:USERPROFILE 'Documents\CFH-Office'
    $env:DSH_TELEMETRY_DISABLED='1'
    $env:POWERSHELL_TELEMETRY_OPTOUT='1'
    $env:POWERSHELL_UPDATECHECK='Off'
    $env:DOTNET_CLI_TELEMETRY_OPTOUT='1'
    $env:PYTHONUSERBASE=Join-Path $data 'python-user'
    $env:PIP_DISABLE_PIP_VERSION_CHECK='1'
    $env:PIP_NO_INDEX='1'
    $env:NPM_CONFIG_OFFLINE='true'
    $env:NPM_CONFIG_UPDATE_NOTIFIER='false'
    $env:NO_PROXY='localhost,127.0.0.1,'+$env:CFH_MODEL_HOST
    if(!$env:INTRANET_LLM_API_KEY){$env:INTRANET_LLM_API_KEY='intranet-local'}
    $env:PATH="$rt\pwsh;$rt\primary-runtime\dependencies\python;$rt\primary-runtime\dependencies\node\bin;$kit\crt;"+$env:PATH
    foreach($config in @('profile.py','extras.py')){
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
    $modeFile=Join-Path $rtDir '.pdf-engine'
    if(Test-Path -LiteralPath $modeFile){$env:CFH_PDF_ENGINE=[IO.File]::ReadAllText($modeFile)}
    # This file is incorporated into the release startup script.
    $readyFile=Join-Path $rtDir '.window-ready'
    $quitFile=$readyFile+'.quit'
    $env:CFH_STARTUP_READY=$readyFile
    $env:CFH_STARTUP_LAUNCHER=$pinLauncher
    $info=New-Object Diagnostics.ProcessStartInfo
    $info.FileName=$exe
    $nativeLog=Join-Path $data 'last-native-start.log'
    # Keep the bundled CPU renderer available on drivers that cannot initialize DXGI.
    $graphics='--disable-gpu --disable-gpu-compositing --use-gl=angle --use-angle=swiftshader --disable-gpu-process-for-dx12-info-collection --disable-webgl --disable-accelerated-video-decode'
    $swiftShaderManifest=Join-Path $rtDir 'vk_swiftshader_icd.json'
    # The Win7 Vulkan loader cannot discover this app-local manifest through the OS.
    $env:VK_DRIVER_FILES=$swiftShaderManifest
    $env:VK_ICD_FILENAMES=$swiftShaderManifest
    $info.WorkingDirectory=$env:CFH_OFFICE
    $info.UseShellExecute=$false

    function Get-ReadyOwner {
        try {
            $ownerId=[int][IO.File]::ReadAllText($readyFile)
            $owner=Get-Process -Id $ownerId -ErrorAction Stop
            try {
                if($owner.Path -eq $exe -and $owner.StartTime.ToUniversalTime() -le [IO.File]::GetLastWriteTimeUtc($readyFile)){
                    return $owner.Id
                }
            } finally {$owner.Dispose()}
        } catch {}
    }

    $stage='等待 CFH 窗口'
    $label.Text='正在打开 CFH，请稍候…'
    Record $stage
    $readyHoldMs=15000
    for($attempt=1;$attempt -le 2;$attempt++){
        $attemptLog=if($attempt -eq 1){$nativeLog}else{Join-Path $data 'last-native-retry.log'}
        $info.Arguments=('"--user-data-dir={0}" --lang=zh-CN {1} --enable-logging=file --log-level=2 "--log-file={2}"' -f (Join-Path $data 'browser'),$graphics,$attemptLog)
        $previousOwner=Get-ReadyOwner
        if(!$previousOwner -and [IO.File]::Exists($quitFile)){[IO.File]::Delete($quitFile)}
        $desktop=[Diagnostics.Process]::Start($info)
        try {
            $elapsed=[Diagnostics.Stopwatch]::StartNew()
            $readyAt=$null
            $opened=$false
            $exited=$false
            while($elapsed.Elapsed.TotalSeconds -lt 180 -or $null -ne $readyAt){
                [Windows.Forms.Application]::DoEvents()
                $owner=Get-ReadyOwner
                if($desktop.WaitForExit(200)){
                    $exited=$true
                    if($desktop.ExitCode -eq 0 -and [IO.File]::Exists($quitFile) -and [IO.File]::ReadAllText($quitFile) -eq [string]$desktop.Id){
                        Record ('已按用户请求退出；PID '+$desktop.Id)
                        $opened=$true
                        break
                    }
                    if($desktop.ExitCode -eq 0 -and $previousOwner -and $owner -eq $previousOwner){
                        Record ('已激活现有窗口；PID '+$owner)
                        $opened=$true
                        break
                    }
                    $code='{0} (0x{0:X8})' -f $desktop.ExitCode
                    Record ('启动阶段桌面进程退出：'+$code)
                    if(Test-Path -LiteralPath $attemptLog){
                        Record ('原生启动日志：'+$attemptLog)
                        Get-Content -LiteralPath $attemptLog -Encoding UTF8 -ErrorAction SilentlyContinue |
                            Where-Object {$_ -match ':(ERROR|FATAL):'} | Select-Object -Last 16 | ForEach-Object {Record $_}
                    }
                    # These codes describe loader/initialization faults. Retrying cannot repair missing binaries.
                    if($attempt -eq 2){
                        throw ('桌面启动阶段连续退出，退出码 '+$code+'。')
                    }
                    if(@(-1073741515,-1073741511,-1073741701) -contains $desktop.ExitCode){
                        Repair-CfhRuntime
                    }
                    $label.Text='CFH 提前退出，正在自动重试…'
                    $window.Show()
                    [Windows.Forms.Application]::DoEvents()
                    Start-Sleep -Seconds 2
                    break
                }
                if($owner -eq $desktop.Id -and $null -eq $readyAt){
                    $readyAt=$elapsed.ElapsedMilliseconds
                    $window.Hide()
                    Record ('主窗口已显示，正在确认进程稳定；PID '+$owner)
                }
                if($null -ne $readyAt -and $elapsed.ElapsedMilliseconds-$readyAt -ge $readyHoldMs){
                    Record ('主窗口已就绪；PID '+$desktop.Id)
                    $opened=$true
                    break
                }
            }
            if($opened){break}
            if(!$exited){
                Record ('桌面启动超时，正在结束本次启动的进程；PID '+$desktop.Id)
                Stop-CfhChild $desktop
                if($attempt -eq 2){throw '重试后桌面仍未在 3 分钟内打开窗口。'}
                $label.Text='CFH 启动超时，正在自动重试…'
            }
        } finally {$desktop.Dispose()}
    }
} catch {
    $reason=$_.Exception.Message
    if($window){$window.Hide()}
    if($lock){Record ($stage+'失败 '+$reason)}
    Add-Type -AssemblyName System.Windows.Forms
    [void][Windows.Forms.MessageBox]::Show(($stage+'失败。'+$reason+[Environment]::NewLine+'启动记录：'+$log),'CFH 便携版')
    exit 1
} finally {if($window){$window.Dispose()};if($lock){$lock.Close()}}
