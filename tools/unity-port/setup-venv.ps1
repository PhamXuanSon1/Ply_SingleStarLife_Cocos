# Tạo .venv cạnh file này và cài requirements.txt (Windows PowerShell 5.1 trở lên).
#   powershell -ExecutionPolicy Bypass -File tools/unity-port/setup-venv.ps1
# Ưu tiên Python 3.12 (py -3.12), không có thì dùng python trên PATH.
# Sau khi tạo, u2c.py tự chạy lại bằng python của .venv.
$ErrorActionPreference = 'Continue'
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$venv = Join-Path $here '.venv'
$req = Join-Path $here 'requirements.txt'

function Fail($msg) {
    Write-Host "Lỗi: $msg"
    exit 1
}

$base = $null
if (Get-Command py -ErrorAction SilentlyContinue) {
    try {
        $out = & py -3.12 -c "import sys; print(sys.version)" 2>&1
        if ($LASTEXITCODE -eq 0) { $base = @('py', '-3.12') }
    } catch { }
}
if (-not $base) {
    if (Get-Command python -ErrorAction SilentlyContinue) {
        $base = @('python')
        Write-Host 'Không thấy Python 3.12 (py -3.12); dùng python trên PATH:'
        & python --version
    } else {
        Fail 'không tìm thấy Python. Cài Python 3.12 rồi chạy lại.'
    }
}

$py = Join-Path $venv 'Scripts\python.exe'
if (-not (Test-Path $py)) {
    Write-Host "Tạo venv: $venv"
    if ($base.Length -gt 1) { & $base[0] $base[1] -m venv $venv } else { & $base[0] -m venv $venv }
    if ($LASTEXITCODE -ne 0) { Fail 'tạo venv thất bại.' }
}

& $py -m pip install --upgrade pip
if ($LASTEXITCODE -ne 0) { Fail 'nâng cấp pip thất bại.' }
& $py -m pip install -r $req
if ($LASTEXITCODE -ne 0) { Fail 'cài requirements.txt thất bại.' }
Write-Host 'Xong. Kiểm tra: python -B -P tools/unity-port/u2c.py test'
