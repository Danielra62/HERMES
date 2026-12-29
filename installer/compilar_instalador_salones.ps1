$ErrorActionPreference = "Stop"

$raiz = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$python = (Get-Command python -ErrorAction Stop).Source
$pyinstaller = (Get-Command pyinstaller -ErrorAction Stop).Source
$isccCandidates = @(
    (Join-Path ${env:ProgramFiles(x86)} "Inno Setup 6\ISCC.exe"),
    (Join-Path $env:ProgramFiles "Inno Setup 6\ISCC.exe"),
    (Join-Path $env:LOCALAPPDATA "Programs\Inno Setup 6\ISCC.exe")
)
$iscc = $isccCandidates | Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $iscc) {
    $iscc = (Get-Command ISCC.exe -ErrorAction SilentlyContinue).Source
}
if (-not $iscc) {
    throw "No se encontró ISCC.exe de Inno Setup 6."
}

$version = "0.1.5"
$deps = Join-Path $env:TEMP "hermes-salon-build-deps-$([guid]::NewGuid().ToString('N'))"
$pythonPathOriginal = $env:PYTHONPATH
$null = New-Item -ItemType Directory -Force -Path $deps, (Join-Path $raiz "dist\salones")
Push-Location $raiz
try {
    & $python -m pip install --disable-pip-version-check --no-warn-script-location --upgrade --target $deps -r cliente\requirements.txt
    if ($LASTEXITCODE -ne 0) { throw "No se pudieron preparar las dependencias del cliente." }

    $env:PYTHONPATH = "$deps;$raiz"
    & $python -c "import PIL; assert PIL.__version__ == '11.3.0', PIL.__version__; print('Pillow de compilacion:', PIL.__version__)"
    if ($LASTEXITCODE -ne 0) { throw "No se pudo seleccionar la versión de Pillow definida por el cliente." }

    & $pyinstaller --clean --noconfirm --onedir --noconsole --name HermesCliente `
        --paths $raiz --paths $deps --distpath dist\salones `
        --workpath build\pyinstaller-cliente-salones `
        --specpath build\pyinstaller-cliente-salones `
        --exclude-module cliente.core.backup `
        cliente\main_salones.py
    if ($LASTEXITCODE -ne 0) { throw "Falló la compilación de HermesCliente para salones." }

    & $pyinstaller --clean --noconfirm --onefile --noconsole --name HermesRegistroOficina `
        --paths $raiz --distpath dist\salones `
        --workpath build\pyinstaller-registro-oficina-salones `
        --specpath build\pyinstaller-registro-oficina-salones `
        installer\registrar_oficina.py
    if ($LASTEXITCODE -ne 0) { throw "Falló la compilación de HermesRegistroOficina.exe." }

    $null = New-Item -ItemType Directory -Force -Path dist\instalador
    & $iscc "/DAppVersion=$version" installer\HermesClienteSalones.iss
    if ($LASTEXITCODE -ne 0) { throw "Falló la creación del instalador para salones." }
}
finally {
    $env:PYTHONPATH = $pythonPathOriginal
    Pop-Location
    if (Test-Path $deps) {
        Remove-Item -LiteralPath $deps -Recurse -Force
    }
}

Write-Host "Instalador creado en dist\instalador\HERMES-Cliente-Salones-Setup-$version.exe"
