$ErrorActionPreference='Stop'
Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing
$doc=New-Object Xml.XmlDocument
$doc.XmlResolver=$null
$doc.Load($env:CFH_PORTABLE_SITE)
$form=New-Object Windows.Forms.Form
$form.Text='CFH 便携版 · 个人站点设置'
$form.ClientSize=New-Object Drawing.Size(565,515)
$form.StartPosition='CenterScreen'
function Field($title,$value,$y,$height){
    $label=New-Object Windows.Forms.Label
    $label.Text=$title
    $label.SetBounds(15,$y,530,20);$form.Controls.Add($label)
    $box=New-Object Windows.Forms.TextBox
    $box.Multiline=($height -gt 30);$box.SetBounds(15,($y+21),530,$height)
    $box.Text=$value;$form.Controls.Add($box);return $box
}
$model=Field '模型 HTTP API 地址' ([string]$doc.Site.ModelURL) 12 24
$id=Field '模型 ID' ([string]$doc.Site.ModelID) 66 24
$gitea=Field 'Gitea HTTP 地址（IPv4 和端口）' ([string]$doc.Site.Address) 120 24
$repos=Field 'Gitea 组件 API 路径' ([string]$doc.Site.Repository) 174 24
$nexus=Field 'Nexus 地址，每个入口一行' (($doc.SelectNodes('/Site/Nexus/URL') | ForEach-Object {$_.InnerText}) -join "`r`n") 228 100
$usage=New-Object Windows.Forms.CheckBox
$usage.Text='请求服务端返回精确 token 用量（接口支持时勾选）'
$usage.SetBounds(15,342,530,26)
$usage.Checked=([string]$doc.Site.StreamUsage -eq 'true')
$initialUsage=$usage.Checked
$form.Controls.Add($usage)
$current=$doc.SelectSingleNode('/Site/ContextWindow')
$value='150000'
if($current){$value=$current.InnerText}
$windowLabel=New-Object Windows.Forms.Label
$windowLabel.Text='模型上下文窗口（token，可从列表选，也可直接填写整数）'
$windowLabel.SetBounds(15,373,535,21)
$form.Controls.Add($windowLabel)
$windowBox=New-Object Windows.Forms.ComboBox
$windowBox.SetBounds(15,395,530,26)
[void]$windowBox.Items.AddRange([object[]]@('4096','50000','150000','500000','1000000'))
$windowBox.Text=$value
$form.Controls.Add($windowBox)
$hint=New-Object Windows.Forms.Label
$hint.SetBounds(15,426,535,36)
$form.Controls.Add($hint)
$refresh={
    [long]$n=0
    if([long]::TryParse($windowBox.Text.Trim(),[ref]$n) -and $n -ge 2048 -and $n -le 2147483647){
        $out=[math]::Min(4096,[math]::Floor($n/8))
        $reserve=[math]::Min(8192,[math]::Floor($n/8))
        $ratio=0.75
        if($n -le 8192){$ratio=0.60}
        $limit=[math]::Floor([math]::Min($n*$ratio,$n-$out-$reserve))
        $hint.Text="预计自动压缩阈值：$limit token；单次输出上限：$out token。"
    }else{$hint.Text='请输入实际 token 数；例如 4K 测试填 4096。'}
}
$windowBox.Add_TextChanged($refresh)
& $refresh

$save=New-Object Windows.Forms.Button
$save.Text='保存';$save.SetBounds(450,467,95,32);$form.Controls.Add($save)
$save.Add_Click({
    try {
        [long]$capacity=0
        if(![long]::TryParse($windowBox.Text.Trim(),[ref]$capacity) -or $capacity -lt 2048 -or $capacity -gt 2147483647){throw '上下文窗口须填写 2048 至 2147483647 的整数。'}
        $node=$doc.SelectSingleNode('/Site/ContextWindow')
        if(!$node){$node=$doc.CreateElement('ContextWindow');[void]$doc.DocumentElement.AppendChild($node)}
        $node.InnerText=[string]$capacity
        $doc.Site.ModelURL=$model.Text.Trim();$doc.Site.ModelID=$id.Text.Trim()
        $doc.Site.Address=$gitea.Text.Trim();$doc.Site.IP=([uri]$doc.Site.Address).Host
        $doc.Site.Repository=$repos.Text.Trim()
        $list=$doc.SelectSingleNode('/Site/Nexus');$list.RemoveAll()
        foreach($line in $nexus.Lines){if($line.Trim()){ $el=$doc.CreateElement('URL');$el.InnerText=$line.Trim();[void]$list.AppendChild($el)}}
        if($usage.Checked -ne $initialUsage){
            $node=$doc.SelectSingleNode('/Site/StreamUsage')
            if(!$node){$node=$doc.CreateElement('StreamUsage');[void]$doc.DocumentElement.AppendChild($node)}
            $node.InnerText=$usage.Checked.ToString().ToLowerInvariant()
        }
        $info=New-Object Diagnostics.ProcessStartInfo
        $info.FileName=Join-Path $env:CFH_PORTABLE_KIT 'DSH-Gitea.exe'
        $info.Arguments='--save-site'
        $info.UseShellExecute=$false
        $info.CreateNoWindow=$true
        $info.RedirectStandardInput=$true
        $worker=[Diagnostics.Process]::Start($info)
        try {
            $xmlBytes=[Text.Encoding]::UTF8.GetBytes($doc.OuterXml)
            $stream=$worker.StandardInput.BaseStream
            $stream.Write($xmlBytes,0,$xmlBytes.Length)
            $stream.Close()
            $worker.WaitForExit()
            if($worker.ExitCode -ne 0){throw ('站点设置保存失败，退出码 '+$worker.ExitCode)}
        } finally {$worker.Dispose()}
        [Windows.Forms.MessageBox]::Show('已保存。完全退出 CFH 后重新打开即可生效。') | Out-Null
        $form.Close()
    } catch {[Windows.Forms.MessageBox]::Show($_.Exception.Message) | Out-Null}
})
[void]$form.ShowDialog()
