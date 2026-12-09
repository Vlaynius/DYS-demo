# DYS - sunucuyu başlatır (Waitress). Durdurmak için Ctrl+C.
$ErrorActionPreference = "Stop"
$Root = Split-Path $PSScriptRoot -Parent
Set-Location $Root
$env:PYTHONUTF8 = "1"
$env:PYTHONIOENCODING = "utf-8"

$VenvPy = Join-Path $Root ".venv\Scripts\python.exe"
if (-not (Test-Path $VenvPy)) { Write-Host "Önce kur.bat çalıştırılmalı." -ForegroundColor Red; exit 1 }

$Port = 8000
$EnvFile = Join-Path $Root ".env"
if (Test-Path $EnvFile) {
    $line = Get-Content $EnvFile -Encoding UTF8 | Where-Object { $_ -match "^\s*DYS_PORT\s*=" } | Select-Object -First 1
    if ($line) { $Port = [int](($line -split "=", 2)[1].Trim()) }
}

# Statik dosyalar (CSS, JS, Bootstrap) staticfiles\ klasöründen sunulur. Bu klasör depoya girmez;
# "git pull" sonrası kur.bat atlansa bile arayüzün bozulmaması için her başlatmada güncellenir
# (yalnızca değişen dosyalar kopyalanır, birkaç saniye sürer).
& $VenvPy manage.py collectstatic --noinput --verbosity 0
if ($LASTEXITCODE -ne 0) { Write-Host "Statik dosyalar hazırlanamadı (collectstatic)." -ForegroundColor Red; exit 1 }

Write-Host "DYS başlatılıyor..." -ForegroundColor Cyan
Write-Host "  Bu bilgisayardan : http://localhost:$Port"
try {
    Get-NetIPAddress -AddressFamily IPv4 -ErrorAction Stop |
        Where-Object { $_.IPAddress -notlike "127.*" -and $_.IPAddress -notlike "169.254.*" } |
        ForEach-Object { Write-Host "  Ağdan           : http://$($_.IPAddress):$Port" }
} catch { }
Write-Host "  (Ağdan erişimde Windows Güvenlik Duvarı izin isteyebilir.)"
Write-Host "Durdurmak için Ctrl+C" -ForegroundColor Yellow
Write-Host ""

& $VenvPy -m waitress --listen="0.0.0.0:$Port" --threads=8 config.wsgi:application
