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
$info.EnvironmentVariables['VK_DRIVER_FILES']=$swiftShaderManifest
$info.EnvironmentVariables['VK_ICD_FILENAMES']=$swiftShaderManifest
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
