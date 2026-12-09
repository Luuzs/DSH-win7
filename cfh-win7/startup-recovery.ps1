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
