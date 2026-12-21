# Remove o Greenbeard para Windows (programa, início automático e ajustes).
# Uso (PowerShell):  irm https://raw.githubusercontent.com/jotapefernandes/greenbeard-windows/main/desinstalar.ps1 | iex
# (Também dá para desinstalar pelo próprio app: botão direito no ícone > Desinstalar.)
$ErrorActionPreference = 'SilentlyContinue'
$programa = Join-Path $env:LOCALAPPDATA 'Programs\Greenbeard'
Get-Process -Name Greenbeard | Where-Object { $_.Path -like "$programa\*" } | Stop-Process -Force
Start-Sleep -Seconds 1
Remove-ItemProperty -Path 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Run' -Name 'Greenbeard'
foreach ($p in @($programa, (Join-Path $env:APPDATA 'Greenbeard'), (Join-Path $env:LOCALAPPDATA 'Greenbeard'))) {
    Remove-Item -LiteralPath $p -Recurse -Force
}
if (Test-Path $programa) { Write-Host 'Não consegui apagar tudo; feche o Greenbeard e rode de novo.' } else { Write-Host 'Greenbeard removido.' }
