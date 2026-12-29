# (texto sem acentos de proposito: o PowerShell 5.1 estraga acentos em scripts baixados)
# Instala o Greenbeard para Windows. Nao precisa de administrador.
# Uso (PowerShell):  irm https://raw.githubusercontent.com/jotapefernandes/greenbeard-windows/main/instalar.ps1 | iex
#
# Seguranca: so instala se o manifesto da release tiver a assinatura da chave das releases (Ed25519, a mesma
# que o app confere nas atualizacoes) e o .exe tiver o SHA-256 que o manifesto assinado diz. Quem trocar o .exe
# e o manifesto da release sem ter a chave privada nao consegue passar daqui.
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
Add-Type -AssemblyName System.Numerics

$CHAVE_RELEASES = 'AAAAC3NzaC1lZDI1NTE5AAAAIBSoxQOEpOdmLixIsXIxdTkIMB7DkOQejZXTnR2Eyf1Q'

# ---------------- Ed25519 (RFC 8032, so verificacao), igual ao assinatura.py do app ----------------
$script:BI = [System.Numerics.BigInteger]
$script:P = $BI::Subtract($BI::Pow(2, 255), 19)
$script:L = $BI::Add($BI::Pow(2, 252), $BI::Parse('27742317777372353535851937790883648493'))
function EdMod($x) { $r = $BI::Remainder($x, $script:P); if ($r.Sign -lt 0) { $r = $BI::Add($r, $script:P) }; return $r }
function EdMul($a, $b) { EdMod ($BI::Multiply($a, $b)) }
function EdAdd($a, $b) { EdMod ($BI::Add($a, $b)) }
function EdSub($a, $b) { EdMod ($BI::Subtract($a, $b)) }
function EdInv($x) { $BI::ModPow((EdMod $x), $BI::Subtract($script:P, 2), $script:P) }
function EdNum([byte[]]$b) { $c = New-Object byte[] ($b.Length + 1); [Array]::Copy($b, $c, $b.Length); return (New-Object System.Numerics.BigInteger (,[byte[]]$c)) }
$script:D = EdMod ($BI::Multiply(-121665, (EdInv ([System.Numerics.BigInteger]121666))))
$script:I2 = $BI::ModPow(2, $BI::Divide($BI::Subtract($script:P, 1), 4), $script:P)

function RecuperarX($y, $sinal) {
    if ($y.CompareTo($script:P) -ge 0) { return $null }
    $yy = EdMul $y $y
    $x2 = EdMul (EdSub $yy 1) (EdInv (EdAdd (EdMul $script:D $yy) 1))
    if ($x2.IsZero) { if ($sinal) { return $null } else { return $BI::Zero } }
    $x = $BI::ModPow($x2, $BI::Divide($BI::Add($script:P, 3), 8), $script:P)
    if (-not (EdSub (EdMul $x $x) $x2).IsZero) { $x = EdMul $x $script:I2 }
    if (-not (EdSub (EdMul $x $x) $x2).IsZero) { return $null }
    $impar = [int](-not $x.IsEven)
    if ($impar -ne $sinal) { $x = EdSub $script:P $x }
    return $x
}
function Somar($p, $q) {
    $a = EdMul (EdSub $p[1] $p[0]) (EdSub $q[1] $q[0])
    $b = EdMul (EdAdd $p[1] $p[0]) (EdAdd $q[1] $q[0])
    $c = EdMul (EdMul (EdMul 2 $p[3]) $q[3]) $script:D
    $d = EdMul (EdMul 2 $p[2]) $q[2]
    $e = EdSub $b $a; $f = EdSub $d $c; $g = EdAdd $d $c; $h = EdAdd $b $a
    return ,@((EdMul $e $f), (EdMul $g $h), (EdMul $f $g), (EdMul $e $h))
}
function Multiplicar($s, $p) {
    $q = @($BI::Zero, $BI::One, $BI::One, $BI::Zero)
    while ($s.Sign -gt 0) {
        if (-not $s.IsEven) { $q = Somar $q $p }
        $p = Somar $p $p
        $s = $BI::Divide($s, 2)
    }
    return ,$q
}
function Descomprimir([byte[]]$b) {
    if ($b.Length -ne 32) { return $null }
    $c = [byte[]]$b.Clone(); $sinal = ($c[31] -band 0x80) -shr 7; $c[31] = $c[31] -band 0x7F
    $y = EdNum $c
    $x = RecuperarX $y $sinal
    if ($null -eq $x) { return $null }
    return ,@($x, $y, $BI::One, (EdMul $x $y))
}
$script:GY = EdMul 4 (EdInv ([System.Numerics.BigInteger]5))
$script:GX = RecuperarX $script:GY 0
$script:G = @($script:GX, $script:GY, $BI::One, (EdMul $script:GX $script:GY))

function Ed25519Confere([byte[]]$pub, [byte[]]$msg, [byte[]]$sig) {
    if ($pub.Length -ne 32 -or $sig.Length -ne 64) { return $false }
    $A = Descomprimir $pub
    $R = Descomprimir ([byte[]]$sig[0..31])
    if ($null -eq $A -or $null -eq $R) { return $false }
    $s = EdNum ([byte[]]$sig[32..63])
    if ($s.CompareTo($script:L) -ge 0) { return $false }
    $sha = [Security.Cryptography.SHA512]::Create()
    $h = $BI::Remainder((EdNum $sha.ComputeHash((Juntar @([byte[]]$sig[0..31], $pub, $msg)))), $script:L)
    $esq = Multiplicar $s $script:G
    $dir = Somar $R (Multiplicar $h $A)
    return (EdSub (EdMul $esq[0] $dir[2]) (EdMul $dir[0] $esq[2])).IsZero -and (EdSub (EdMul $esq[1] $dir[2]) (EdMul $dir[1] $esq[2])).IsZero
}

# ---------------- formato SSHSIG (ssh-keygen -Y sign) ----------------
function LerCampo([byte[]]$buf, [ref]$i) {
    if ($i.Value + 4 -gt $buf.Length) { throw 'curto' }
    $n = ([int]$buf[$i.Value] -shl 24) -bor ([int]$buf[$i.Value + 1] -shl 16) -bor ([int]$buf[$i.Value + 2] -shl 8) -bor [int]$buf[$i.Value + 3]
    $i.Value += 4
    if ($n -lt 0 -or $i.Value + $n -gt $buf.Length) { throw 'curto' }
    # sempre um byte[] de verdade (um "if" devolveria os bytes soltos, e um campo vazio viraria $null)
    $r = New-Object byte[] $n
    if ($n -gt 0) { [Array]::Copy([byte[]]$buf, $i.Value, $r, 0, $n) }
    $i.Value += $n
    return ,$r
}
function Campo([byte[]]$b) {
    if ($null -eq $b) { $b = New-Object byte[] 0 }
    $n = $b.Length; $r = New-Object byte[] ($n + 4)
    $r[0] = [byte](($n -shr 24) -band 255); $r[1] = [byte](($n -shr 16) -band 255); $r[2] = [byte](($n -shr 8) -band 255); $r[3] = [byte]($n -band 255)
    if ($n -gt 0) { [Array]::Copy($b, 0, $r, 4, $n) }
    return ,$r
}
function Juntar([object[]]$partes) {
    $total = 0; foreach ($x in $partes) { $total += $x.Length }
    $r = New-Object byte[] $total; $k = 0
    foreach ($x in $partes) { if ($x.Length -gt 0) { [Array]::Copy([byte[]]$x, 0, $r, $k, $x.Length); $k += $x.Length } }
    return ,$r
}
function Iguais([byte[]]$a, [byte[]]$b) { if ($a.Length -ne $b.Length) { return $false }; for ($k = 0; $k -lt $a.Length; $k++) { if ($a[$k] -ne $b[$k]) { return $false } }; return $true }
function ConfereSshsig([byte[]]$mensagem, [string]$texto, [string]$chaveB64 = $CHAVE_RELEASES) {
    try {
        $linhas = @($texto -split "`r?`n" | ForEach-Object { $_.Trim() } | Where-Object { $_ })
        if ($linhas.Count -lt 3 -or $linhas[0] -ne '-----BEGIN SSH SIGNATURE-----' -or $linhas[-1] -ne '-----END SSH SIGNATURE-----') { return $false }
        $blob = [Convert]::FromBase64String(($linhas[1..($linhas.Count - 2)] -join ''))
        $ascii = [Text.Encoding]::ASCII
        if ($blob.Length -lt 10 -or $ascii.GetString($blob, 0, 6) -ne 'SSHSIG' -or $blob[6] -ne 0 -or $blob[7] -ne 0 -or $blob[8] -ne 0 -or $blob[9] -ne 1) { return $false }
        $i = 10
        $chave = LerCampo $blob ([ref]$i); $ns = LerCampo $blob ([ref]$i); $res = LerCampo $blob ([ref]$i)
        $alg = LerCampo $blob ([ref]$i); $sig = LerCampo $blob ([ref]$i)
        if ($i -ne $blob.Length) { return $false }
        if (-not (Iguais $chave ([Convert]::FromBase64String($chaveB64)))) { return $false }
        if ($ascii.GetString($ns) -ne 'file' -or $ascii.GetString($alg) -ne 'sha512') { return $false }
        $j = 0; $tipo = LerCampo $chave ([ref]$j); $pub = LerCampo $chave ([ref]$j)
        if ($ascii.GetString($tipo) -ne 'ssh-ed25519' -or $j -ne $chave.Length) { return $false }
        $j = 0; $tipo = LerCampo $sig ([ref]$j); $bruta = LerCampo $sig ([ref]$j)
        if ($ascii.GetString($tipo) -ne 'ssh-ed25519' -or $j -ne $sig.Length) { return $false }
        $resumo = [Security.Cryptography.SHA512]::Create().ComputeHash($mensagem)
        $dados = Juntar @($ascii.GetBytes('SSHSIG'), (Campo $ns), (Campo $res), (Campo $alg), (Campo $resumo))
        return (Ed25519Confere $pub $dados $bruta)
    } catch {
        if ($env:GREENBEARD_DEPURAR -eq '1') { Write-Host "erro na conferencia: $_ $($_.InvocationInfo.PositionMessage)" }
        return $false
    }
}

# testes: GREENBEARD_SO_FUNCOES=1 so define as funcoes acima (nada e baixado nem instalado)
if ($env:GREENBEARD_SO_FUNCOES -eq '1') { return }

# ---------------- instalacao ----------------
$repo = 'jotapefernandes/greenbeard-windows'
$cab = @{ 'User-Agent' = 'greenbeard-instalador' }
$rel = Invoke-RestMethod "https://api.github.com/repos/$repo/releases/latest" -Headers $cab
$v = $rel.tag_name -replace '^v', ''
if ($v -notmatch '^\d+(\.\d+){0,2}$') { throw "Versao inesperada: $v" }
function Anexo($nome) {
    $a = $rel.assets | Where-Object { $_.name -eq $nome }
    if (-not $a -or $a.browser_download_url -notlike "https://github.com/$repo/releases/download/*") { throw "Faltou $nome na release" }
    $a.browser_download_url
}
$tmp = Join-Path ([IO.Path]::GetTempPath()) ("greenbeard-" + [guid]::NewGuid())
New-Item -ItemType Directory -Path $tmp | Out-Null
try {
    Write-Host "Baixando o Greenbeard $v..."
    $exe = Join-Path $tmp 'Greenbeard.exe'
    Invoke-WebRequest (Anexo "Greenbeard-$v.exe") -OutFile $exe -UseBasicParsing -Headers $cab
    Invoke-WebRequest (Anexo "greenbeard-$v.manifesto") -OutFile "$tmp\manifesto" -UseBasicParsing -Headers $cab
    Invoke-WebRequest (Anexo "greenbeard-$v.manifesto.sig") -OutFile "$tmp\manifesto.sig" -UseBasicParsing -Headers $cab
    $bytes = [IO.File]::ReadAllBytes("$tmp\manifesto")
    Write-Host 'Conferindo a assinatura...'
    if (-not (ConfereSshsig $bytes ([IO.File]::ReadAllText("$tmp\manifesto.sig")))) {
        throw 'A assinatura da release nao confere. Nada foi instalado.'
    }
    $m = [Text.Encoding]::UTF8.GetString($bytes).Trim() -split "`n"
    # SHA-256 pelo .NET (Get-FileHash nao existe em todo PowerShell)
    $sha = [Security.Cryptography.SHA256]::Create()
    $hash = -join ($sha.ComputeHash([IO.File]::ReadAllBytes($exe)) | ForEach-Object { $_.ToString('x2') })
    if ($m.Count -ne 3 -or $m[0] -ne 'greenbeard-windows' -or $m[1] -ne $v -or $m[2] -ne $hash) { throw 'O arquivo baixado nao confere com o manifesto assinado. Nada foi instalado.' }
    # o proprio .exe se copia para %LOCALAPPDATA%\Programs\Greenbeard, liga o inicio com o Windows e abre
    # espera so este processo (Start-Process -Wait esperaria tambem o Greenbeard que ele abre, para sempre)
    $proc = Start-Process -FilePath $exe -PassThru
    if (-not $proc.WaitForExit(120000)) { throw 'A instalacao demorou demais.' }
    Write-Host "Pronto! O Greenbeard $v esta no icone perto do relogio (assinatura conferida)."
} finally {
    Remove-Item $tmp -Recurse -Force -ErrorAction SilentlyContinue
}
