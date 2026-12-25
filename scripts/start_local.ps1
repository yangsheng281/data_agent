# Local (mode=local) launcher. ASCII-only on purpose: Windows PowerShell 5.1
# decodes BOM-less UTF-8 files as ANSI, which corrupts non-ASCII comments.
#
# Usage: run from the project root. Secrets come from the process environment
# or from the git-ignored .local/local.env (KEY=VALUE); nothing is written back.

$ErrorActionPreference = "Stop"
$root = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
Set-Location $root

$python = Join-Path $root ".venv\Scripts\python.exe"
if (-not (Test-Path $python)) {
    throw "venv python not found: $python (create .venv from environment.yml first)"
}
$env:PATH = (Join-Path $root ".venv\Scripts") + ";" + $env:PATH

function Import-EnvLines {
    param([string[]] $Lines)
    foreach ($line in $Lines) {
        $trimmed = $line.Trim()
        if (-not $trimmed -or $trimmed.StartsWith("#") -or -not $trimmed.Contains("=")) { continue }
        $name, $value = $trimmed.Split("=", 2)
        if ([string]::IsNullOrWhiteSpace([Environment]::GetEnvironmentVariable($name, "Process"))) {
            Set-Item -Path "env:$name" -Value $value
        }
    }
}

# Process environment is inherited from whoever launched us; values recently
# written with setx only live in the User/Machine scope. Fill the gap here.
function Import-ScopeEnv {
    param([string[]] $Names)
    foreach ($name in $Names) {
        if (-not [string]::IsNullOrWhiteSpace([Environment]::GetEnvironmentVariable($name, "Process"))) { continue }
        foreach ($scope in @("User", "Machine")) {
            $value = [Environment]::GetEnvironmentVariable($name, $scope)
            if (-not [string]::IsNullOrWhiteSpace($value)) {
                Set-Item -Path "env:$name" -Value $value
                break
            }
        }
    }
}

# run.env from .acip/config.yaml (non-secret defaults, same source the skill uses);
# existing process variables win.
$configPath = Join-Path $root ".acip\config.yaml"
$script = "import yaml;cfg=yaml.safe_load(open(r'" + $configPath + "',encoding='utf-8'));" +
          "print(chr(10).join(f'{k}={v}' for k,v in (cfg.get('run') or {}).get('env',{}).items()))"
$configEnv = & $python -c $script
Import-EnvLines -Lines $configEnv

# Machine-local overrides (git-ignored): .local/local.env
$localEnv = Join-Path $root ".local\local.env"
if (Test-Path $localEnv) {
    Import-EnvLines -Lines (Get-Content $localEnv -Encoding UTF8)
}

$required = @(
    "OB_ENDPOINTS", "OB_USERNAME", "OB_PASSWORD", "OB_DATABASE",
    "LLM_BASE_URL", "QDRANT_ENDPOINTS", "EMBEDDING_BASE_URL"
)
Import-ScopeEnv -Names ($required + @("LLM_API_KEY", "QDRANT_API_KEY", "EMBEDDING_API_KEY"))
$missing = @()
foreach ($name in $required) {
    $value = [Environment]::GetEnvironmentVariable($name, "Process")
    if ([string]::IsNullOrWhiteSpace($value)) { $missing += $name }
}
if ($missing.Count -gt 0) {
    throw ("missing env vars: " + ($missing -join ", "))
}

# Keys are secrets: warn but do not block boot (LLM/qdrant features degrade).
foreach ($name in @("LLM_API_KEY", "QDRANT_API_KEY")) {
    if ([string]::IsNullOrWhiteSpace([Environment]::GetEnvironmentVariable($name, "Process"))) {
        Write-Warning "$name is not set; calls that need it will fail"
    }
}

$port = [Environment]::GetEnvironmentVariable("PORT", "Process")
Write-Host "START_LOCAL python=$python port=$port"
& $python (Join-Path $root "scripts\run_server.py")
