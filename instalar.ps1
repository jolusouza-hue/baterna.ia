# Instala o baterna.ia no Windows 10/11: Python, FFmpeg, Git, as bibliotecas, os sons, os cenários e o atalho.
# Uso (PowerShell, na pasta do projeto):
#   powershell -ExecutionPolicy Bypass -File .\instalar.ps1
#   powershell -ExecutionPolicy Bypass -File .\instalar.ps1 -Firmware -Porta COM5   # também grava o Arduino
#   powershell -ExecutionPolicy Bypass -File .\instalar.ps1 -Catalogo               # também prepara as 15 músicas grátis (demora)
param([switch]$Firmware, [string]$Porta = "", [switch]$Catalogo, [switch]$SemAtalho)
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

function Passo($t) { Write-Host ""; Write-Host "==> $t" -ForegroundColor Yellow }
function Tem($cmd) { [bool](Get-Command $cmd -ErrorAction SilentlyContinue) }
function Atualiza-Path {
  $env:Path = [Environment]::GetEnvironmentVariable("Path", "Machine") + ";" + [Environment]::GetEnvironmentVariable("Path", "User")
}
function Winget($id) {
  if (-not (Tem winget)) { throw "Não achei o winget. Instale o 'App Installer' pela Microsoft Store e rode de novo." }
  winget install -e --id $id --accept-package-agreements --accept-source-agreements --silent
  Atualiza-Path
}

Passo "Programas: Python 3.12, Git e FFmpeg"
$py = $null
if (Tem py) { try { & py -3.12 -c "print(1)" *> $null; if ($LASTEXITCODE -eq 0) { $py = "py312" } } catch {} }
if (-not $py) { Winget "Python.Python.3.12"; $py = "py312" }
if (-not (Tem git)) { Winget "Git.Git" }
if (-not (Tem ffmpeg)) { Winget "Gyan.FFmpeg" }

Passo "Ambiente Python do projeto (.venv)"
if (-not (Test-Path ".venv\Scripts\python.exe")) {
  if (Tem py) { & py -3.12 -m venv .venv } else { & python -m venv .venv }
}
$vpy = Join-Path $PSScriptRoot ".venv\Scripts\python.exe"
& $vpy -m pip install --upgrade pip
& $vpy -m pip install torch==2.5.1 torchaudio==2.5.1 --index-url https://download.pytorch.org/whl/cpu
& $vpy -m pip install -r requirements.txt
if ($LASTEXITCODE -ne 0) { throw "a instalação das bibliotecas falhou (veja a mensagem acima)" }

Passo "Kits de bateria (MuseScore General, 40 MB)"
& $vpy tools\baixar_kits.py
& $vpy tools\kit_sertanejo.py

Passo "Instrumentos da banda dos Clássicos (23 MB)"
& $vpy tools\baixar_sons.py

Passo "Cenários 360° e texturas (Poly Haven, 200 MB)"
& $vpy tools\baixar_cenarios.py

if ($Catalogo) {
  Passo "Músicas grátis do catálogo (Kevin MacLeod, CC BY): separa a bateria de cada uma, uns 30 min"
  & $vpy tools\catalogo.py
}

if ($Firmware) {
  Passo "Firmware do Arduino Leonardo"
  if (-not (Tem arduino-cli)) { Winget "ArduinoSA.CLI" }
  arduino-cli core update-index
  arduino-cli core install arduino:avr
  arduino-cli lib install MIDIUSB
  if (-not $Porta) {
    arduino-cli board list
    $Porta = Read-Host "Qual a porta do Leonardo (ex.: COM5)"
  }
  arduino-cli compile --fqbn arduino:avr:leonardo firmware\detector
  arduino-cli upload -p $Porta --fqbn arduino:avr:leonardo firmware\detector
}

if (-not $SemAtalho) {
  Passo "Atalho 'baterna.ia' na área de trabalho"
  $sh = New-Object -ComObject WScript.Shell
  $lnk = $sh.CreateShortcut((Join-Path ([Environment]::GetFolderPath("Desktop")) "baterna.ia.lnk"))
  $lnk.TargetPath = "$env:WINDIR\System32\wscript.exe"
  $lnk.Arguments = '"' + (Join-Path $PSScriptRoot "tools\abrir_baterna.vbs") + '"'
  $lnk.WorkingDirectory = $PSScriptRoot
  $lnk.IconLocation = (Join-Path $PSScriptRoot "painel\logo\baterna.ico")
  $lnk.Save()
}

Write-Host ""
Write-Host "Pronto! Abra pelo atalho 'baterna.ia' ou rode:  .venv\Scripts\python.exe painel\server.py" -ForegroundColor Green
Write-Host "e entre em http://localhost:8765"
