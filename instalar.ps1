# Instala o Greenbeard para Windows. Não precisa de administrador.
# Uso (PowerShell):  irm https://raw.githubusercontent.com/jotapefernandes/greenbeard-windows/main/instalar.ps1 | iex
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
$repo = 'jotapefernandes/greenbeard-windows'
$cab = @{ 'User-Agent' = 'greenbeard-instalador' }

$rel = Invoke-RestMethod "https://api.github.com/repos/$repo/releases/latest" -Headers $cab
$v = $rel.tag_name -replace '^v', ''
if ($v -notmatch '^\d+(\.\d+){0,2}$') { throw "Versão inesperada: $v" }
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
    $m = Get-Content "$tmp\manifesto"
    $hash = (Get-FileHash $exe -Algorithm SHA256).Hash.ToLower()
    if ($m[0] -ne 'greenbeard-windows' -or $m[1] -ne $v -or $m[2] -ne $hash) { throw 'O arquivo baixado não confere com o manifesto. Nada foi instalado.' }
    # o próprio .exe se copia para %LOCALAPPDATA%\Programs\Greenbeard, liga o início com o Windows e abre
    Start-Process -FilePath $exe -Wait
    Write-Host "Pronto! O Greenbeard $v está no ícone perto do relógio."
} finally {
    Remove-Item $tmp -Recurse -Force -ErrorAction SilentlyContinue
}
