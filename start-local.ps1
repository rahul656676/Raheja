$ErrorActionPreference='Stop'
Set-Location -LiteralPath $PSScriptRoot
if(-not (Test-Path -LiteralPath 'backend/.venv/Scripts/python.exe')) {
    python -m venv backend/.venv
    & backend/.venv/Scripts/python.exe -m pip install -r backend/requirements.txt
    if($LASTEXITCODE -ne 0){throw 'Backend dependency installation failed.'}
}
npm ci
if($LASTEXITCODE -ne 0){throw 'Frontend dependency installation failed.'}
npm run build
if($LASTEXITCODE -ne 0){throw 'Frontend build failed.'}
Write-Host 'TOPFORCE local dashboard: http://127.0.0.1:9030'
Write-Host 'API documentation: http://127.0.0.1:9030/docs'
& backend/.venv/Scripts/python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 9030
