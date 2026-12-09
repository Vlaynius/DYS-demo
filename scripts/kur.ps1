# DYS - Windows kurulum betiği
# Kullanım:  kur.bat            (veya)  powershell -ExecutionPolicy Bypass -File scripts\kur.ps1 [-Demo] [-Port 8000]
param(
    [switch]$Demo,
    [int]$Port = 8000
)

$ErrorActionPreference = "Stop"
$Root = Split-Path $PSScriptRoot -Parent
Set-Location $Root
$env:PYTHONUTF8 = "1"
$env:PYTHONIOENCODING = "utf-8"

function Write-Step($text) { Write-Host ""; Write-Host ">> $text" -ForegroundColor Cyan }
function Assert-Success($what) {
    if ($LASTEXITCODE -ne 0) { Write-Host "HATA: $what başarısız oldu (çıkış kodu $LASTEXITCODE)." -ForegroundColor Red; exit 1 }
}

# 1) Python ---------------------------------------------------------------------
Write-Step "Python kontrol ediliyor"
$Launcher = $null
if (Get-Command py -ErrorAction SilentlyContinue) { $Launcher = @("py", "-3") }
elseif (Get-Command python -ErrorAction SilentlyContinue) { $Launcher = @("python") }
if (-not $Launcher) {
    Write-Host "Python bulunamadı. https://www.python.org/downloads/ adresinden Python 3.12 veya üstünü kurun" -ForegroundColor Red
    Write-Host "(kurulumda 'Add python.exe to PATH' kutusunu işaretleyin) ve bu betiği yeniden çalıştırın." -ForegroundColor Red
    exit 1
}
$PyExe = $Launcher[0]
$PyArgs = @($Launcher | Select-Object -Skip 1)
$version = & $PyExe @PyArgs -c "import sys; print('%d.%d' % sys.version_info[:2])"
Assert-Success "Python sürüm kontrolü"
if ([version]$version -lt [version]"3.12") { Write-Host "Python $version bulundu; en az 3.12 gerekli." -ForegroundColor Red; exit 1 }
Write-Host "   Python $version bulundu."

# 2) Sanal ortam ve paketler ------------------------------------------------------
$VenvPy = Join-Path $Root ".venv\Scripts\python.exe"
if (-not (Test-Path $VenvPy)) {
    Write-Step "Sanal ortam (.venv) oluşturuluyor"
    & $PyExe @PyArgs -m venv .venv
    Assert-Success "Sanal ortam oluşturma"
}
Write-Step "Gerekli paketler kuruluyor (internet bağlantısı gerekir)"
& $VenvPy -m pip install --upgrade pip --quiet --disable-pip-version-check
& $VenvPy -m pip install -r requirements.txt --quiet --disable-pip-version-check
Assert-Success "Paket kurulumu"

# 3) .env ayar dosyası -----------------------------------------------------------
$EnvFile = Join-Path $Root ".env"
if (-not (Test-Path $EnvFile)) {
    Write-Step "Ayar dosyası (.env) oluşturuluyor"
    $secret = & $VenvPy -c "import secrets; print(secrets.token_urlsafe(50))"
    $hostList = @("localhost", "127.0.0.1", $env:COMPUTERNAME)
    try {
        $ips = Get-NetIPAddress -AddressFamily IPv4 -ErrorAction Stop |
            Where-Object { $_.IPAddress -notlike "127.*" -and $_.IPAddress -notlike "169.254.*" } |
            Select-Object -ExpandProperty IPAddress
        $hostList += $ips
    } catch { }
    $hostList = $hostList | Where-Object { $_ } | Select-Object -Unique
    $origins = ($hostList | ForEach-Object { "http://${_}:$Port" }) -join ","
    $content = @"
# DYS ayarları (kur.ps1 tarafından oluşturuldu). Değişiklikten sonra sunucuyu yeniden başlatın.
DJANGO_SECRET_KEY=$secret
DJANGO_DEBUG=0
DJANGO_ALLOWED_HOSTS=$($hostList -join ",")
DJANGO_CSRF_TRUSTED_ORIGINS=$origins
DJANGO_SECURE_COOKIES=0
DYS_PORT=$Port
DYS_MAX_UPLOAD_MB=25
DYS_LOCKOUT_THRESHOLD=5
DYS_LOCKOUT_MINUTES=15
DYS_DEMO_PASSWORD=Demo.Sifre.2026
"@
    Set-Content -Path $EnvFile -Value $content -Encoding UTF8
    Write-Host "   Erişim adresleri: $origins"
} else {
    Write-Host "   .env zaten var, korunuyor."
}

# 4) Veritabanı ve statik dosyalar --------------------------------------------------
Write-Step "Veritabanı hazırlanıyor (data\dys.sqlite3)"
& $VenvPy manage.py migrate --noinput
Assert-Success "Veritabanı kurulumu (migrate)"
Write-Step "Statik dosyalar toplanıyor"
& $VenvPy manage.py collectstatic --noinput --verbosity 0
Assert-Success "collectstatic"

# 5) Yönetici hesabı --------------------------------------------------------------
$hasAdmin = (& $VenvPy manage.py shell -c "from accounts.models import User; print('ADMIN_VAR' if User.objects.filter(is_superuser=True).exists() else 'ADMIN_YOK')") -join " "
if ($hasAdmin -notmatch "ADMIN_VAR") {
    if ($env:DJANGO_SUPERUSER_USERNAME -and $env:DJANGO_SUPERUSER_PASSWORD) {
        Write-Step "Sistem yöneticisi hesabı ortam değişkenlerinden oluşturuluyor"
        & $VenvPy manage.py createsuperuser --noinput --email "$($env:DJANGO_SUPERUSER_EMAIL)"
    } else {
        Write-Step "Sistem yöneticisi hesabı oluşturuluyor (kullanıcı adı ve şifre sorulacak)"
        & $VenvPy manage.py createsuperuser
    }
    Assert-Success "Yönetici hesabı oluşturma"
} else {
    Write-Host "   Yönetici hesabı zaten mevcut."
}

# 6) Demo verisi ----------------------------------------------------------------
if ($Demo) {
    Write-Step "Demo verileri yükleniyor"
    & $VenvPy manage.py seed_demo --with-documents
    Assert-Success "Demo verisi"
    Write-Host "   Demo kullanıcılar: yonetici, ik.mudur, ik.personel, muhasebe.mudur, muhasebe.personel, okuyucu"
    Write-Host "   Ortak şifre: .env dosyasındaki DYS_DEMO_PASSWORD değeri"
}

Write-Host ""
Write-Host "Kurulum tamamlandı. Sunucuyu başlatmak için: calistir.bat" -ForegroundColor Green
