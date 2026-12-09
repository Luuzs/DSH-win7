param([int]$Refresh=0,[string]$SiteKey='legacy',[string]$Address='当前配置的 Gitea 站点')
$ErrorActionPreference='Stop'
trap {exit 1}
$folder=Join-Path $env:CFH_PORTABLE_DATA 'credentials'
if($SiteKey -ne 'legacy'){if($SiteKey -notmatch '^[a-f0-9]{64}$'){throw 'Invalid site'};$folder=Join-Path $folder $SiteKey}
[IO.Directory]::CreateDirectory($folder) | Out-Null
$legacy=Join-Path $folder 'reader.xml'
$path=Join-Path $folder 'reader.dat'
$cred=$null
function Save-Reader($value){
    $tmp=$path+'.'+[Guid]::NewGuid().ToString('N')+'.tmp'
    $backup=$tmp+'.previous'
    try {
        $lines=[string[]]@($value.UserName,(ConvertFrom-SecureString $value.Password))
        [IO.File]::WriteAllLines($tmp,$lines)
        if([IO.File]::Exists($path)){[IO.File]::Replace($tmp,$path,$backup)}else{[IO.File]::Move($tmp,$path)}
    }finally{foreach($fpath in @($tmp,$backup)){if([IO.File]::Exists($fpath)){[IO.File]::Delete($fpath)}}}
}
if($Refresh -eq 0){
    try{
        if([IO.File]::Exists($path)){
            $lines=[IO.File]::ReadAllLines($path)
            if($lines.Length -eq 2){$secure=ConvertTo-SecureString $lines[1];$cred=New-Object System.Management.Automation.PSCredential -ArgumentList $lines[0],$secure}
        }elseif([IO.File]::Exists($legacy)){
            $old=Import-Clixml -Path $legacy
            $cred=New-Object System.Management.Automation.PSCredential -ArgumentList $old.UserName,$old.Password
            Save-Reader $cred
        }
    }catch{$cred=$null}
}
if(!$cred){
    Add-Type -AssemblyName System.Windows.Forms
    $f=New-Object Windows.Forms.Form;$f.Text='CFH · 内网组件下载';$f.Width=446;$f.Height=283;$f.StartPosition='CenterScreen';$f.TopMost=$true
    $note=New-Object Windows.Forms.Label;$note.Text="使用个人仓库账号或只读令牌连接 $Address";$note.SetBounds(16,12,395,45);$f.Controls.Add($note)
    $label=New-Object Windows.Forms.Label;$label.Text='仓库账号';$label.SetBounds(16,66,82,25);$f.Controls.Add($label)
    $user=New-Object Windows.Forms.TextBox;$user.SetBounds(106,62,291,26);$f.Controls.Add($user)
    $label=New-Object Windows.Forms.Label;$label.Text='密码或令牌';$label.SetBounds(16,104,90,25);$f.Controls.Add($label)
    $pass=New-Object Windows.Forms.TextBox;$pass.UseSystemPasswordChar=$true;$pass.SetBounds(106,100,291,26);$f.Controls.Add($pass)
    $remember=New-Object Windows.Forms.CheckBox;$remember.Text='为当前 Windows 用户加密记住此登录';$remember.Checked=$true;$remember.SetBounds(16,143,370,28);$f.Controls.Add($remember)
    $ok=New-Object Windows.Forms.Button;$ok.Text='下载';$ok.DialogResult='OK';$ok.SetBounds(210,184,88,30)
    $cancel=New-Object Windows.Forms.Button;$cancel.Text='取消';$cancel.DialogResult='Cancel';$cancel.SetBounds(308,184,88,30)
    $f.Controls.Add($ok);$f.Controls.Add($cancel);$f.AcceptButton=$ok;$f.CancelButton=$cancel
    if($f.ShowDialog() -ne 'OK' -or !$user.Text.Trim() -or !$pass.Text){exit 1}
    $secure=ConvertTo-SecureString $pass.Text -AsPlainText -Force
    $cred=New-Object System.Management.Automation.PSCredential -ArgumentList $user.Text.Trim(),$secure
    if($remember.Checked){Save-Reader $cred}
    else{foreach($fpath in @($legacy,$path)){if([IO.File]::Exists($fpath)){[IO.File]::Delete($fpath)}}}
    $pass.Clear();$f.Dispose()
}
$data=$cred.UserName+':'+$cred.GetNetworkCredential().Password
[Console]::WriteLine([Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes($data)))
