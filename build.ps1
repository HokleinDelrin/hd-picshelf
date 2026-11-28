# Build PicShelf (onedir) -> copy the whole folder to -Dest
# Usage: powershell -ExecutionPolicy Bypass -File build.ps1
#        powershell -ExecutionPolicy Bypass -File build.ps1 -Dest "D:\Apps\PicShelf"
# NOTE: keep this file ASCII-only; Windows PowerShell 5.1 mis-parses UTF-8 without BOM.
param([string]$Dest = (Join-Path $env:USERPROFILE 'PicShelf'))
$ErrorActionPreference = 'Stop'
$root = $PSScriptRoot
Set-Location $root

Write-Host '[1/3] generating icon'
python tools\gen_icon.py
if ($LASTEXITCODE -ne 0) { throw "gen_icon failed: $LASTEXITCODE" }

Write-Host '[2/3] PyInstaller onedir'
Remove-Item "$root\build", "$root\dist" -Recurse -Force -ErrorAction SilentlyContinue
python -m PyInstaller --noconfirm --clean --windowed --onedir --name PicShelf `
  --icon "assets\app.ico" `
  --add-data "picshelf\assets\index.html;picshelf\assets" `
  --add-data "assets\app.ico;assets" `
  --hidden-import webview.platforms.edgechromium `
  --hidden-import webview.platforms.winforms `
  --exclude-module tkinter `
  --exclude-module PyQt5 --exclude-module PyQt6 --exclude-module PySide6 `
  --exclude-module PySide2 --exclude-module gi `
  main.py
if ($LASTEXITCODE -ne 0) { throw "PyInstaller failed: $LASTEXITCODE" }

Write-Host "[3/3] copy to $Dest"
New-Item -ItemType Directory -Path $Dest -Force | Out-Null
# onedir: move the whole folder (exe + _internal), never the exe alone
robocopy "$root\dist\PicShelf" $Dest /MIR /NFL /NDL /NJH /NJS /NC /NS | Out-Null
if ($LASTEXITCODE -ge 8) { throw "robocopy failed: $LASTEXITCODE" }

$exe = Join-Path $Dest 'PicShelf.exe'
if (-not (Test-Path $exe)) { throw "missing $exe" }
$size = [math]::Round((Get-Item $exe).Length / 1MB, 2)
Write-Host "done: $exe ($size MB)"
Write-Host "integrity: $((icacls $Dest | Select-String 'Mandatory Label') -join '')"
