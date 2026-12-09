param([string]$mode)
$ErrorActionPreference='Stop'
Add-Type -AssemblyName System.Windows.Forms
try {
 $base=Split-Path -Parent $MyInvocation.MyCommand.Path
 $data=Join-Path $env:LOCALAPPDATA 'CFH-Portable'
 $rt=Get-ChildItem -LiteralPath $data | Where-Object {$_.PSIsContainer -and $_.Name -like 'desktop*' -and (Test-Path -LiteralPath (Join-Path $_.FullName 'resources\runtime\primary-runtime\dependencies\python\python.exe'))} | Sort-Object LastWriteTime -Descending | Select-Object -First 1
 if(!$rt){throw '请先用当前账号打开一次 CFH，再双击这里。'}
 $py=Join-Path $rt.FullName 'resources\runtime\primary-runtime\dependencies\python\python.exe'
 $target=Join-Path $data 'office-plus-20261202.1'
 if(!(Test-Path -LiteralPath $target)){
   $stage=$target+'.'+[guid]::NewGuid().ToString('N')
   [IO.Directory]::CreateDirectory($stage) | Out-Null
   foreach($f in @('data','office_plus.py','catalog.json')){Copy-Item -LiteralPath (Join-Path $base $f) -Destination $stage -Recurse}
   try{[IO.Directory]::Move($stage,$target)}catch{if(!(Test-Path -LiteralPath $target)){throw}}
 }
 $env:CFH_DESKTOP=$rt.FullName
 $result=& $py (Join-Path $target 'office_plus.py') $mode 2>&1
 if($LASTEXITCODE -ne 0){throw ($result -join [Environment]::NewLine)}
 if($mode -eq 'setup'){$message='办公补件已启用。完全退出并重新打开 CFH，附上扫描件后可说“请把这份扫描件转成可搜索的 PDF”。'}
 else{$message=($result -join [Environment]::NewLine)}
 [Windows.Forms.MessageBox]::Show($message,'CFH 办公补件') | Out-Null
} catch {[Windows.Forms.MessageBox]::Show($_.Exception.Message,'CFH 办公补件') | Out-Null;exit 1}
