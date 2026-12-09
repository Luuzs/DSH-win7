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
    $requiredBytes=[long]@INSTALL_BYTES@ + 128MB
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
        if((HashFile (Join-Path $staging 'DeepSeek Harness.exe')) -ne '@EXE_SHA256@' -or
           (HashFile (Join-Path $staging 'resources\app.asar')) -ne '@ASAR_SHA256@'){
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
