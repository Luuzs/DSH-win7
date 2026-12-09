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
