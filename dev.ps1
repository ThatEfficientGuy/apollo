<#
.SYNOPSIS
  Build, run and test Apollo from this folder.
.EXAMPLE
  .\dev.cmd setup | run | test [python|rust] | installer -Version 0.5.1
#>
param(
  [Parameter(Mandatory)] [ValidateSet("setup", "run", "test", "installer")] [string] $Do,
  [ValidateSet("", "python", "rust")] [string] $Part = "",
  [string] $Version = "0.5.1"
)
$ErrorActionPreference = "Stop"
$Root = $PSScriptRoot
$Python = Join-Path $Root ".venv\Scripts\python.exe"

function Invoke-Checked([scriptblock] $Command) {
  & $Command
  if ($LASTEXITCODE -ne 0) { throw "failed: $Command" }
}
function Find-Python {
  # A full Python 3.13: the bundled brain is built with the same version.
  $ErrorActionPreference = "Continue"  # "py" complains in red when it has another version only
  foreach ($Try in @(@("py", "-3.13"), @("python"))) {
    if (Get-Command $Try[0] -ErrorAction SilentlyContinue) {
      $Rest = @($Try | Select-Object -Skip 1)
      $Path = & $Try[0] @Rest -c "import sys; print(sys.executable if sys.version_info[:2] == (3, 13) else '')" 2>$null
      if ($LASTEXITCODE -eq 0 -and $Path) { return $Path }
    }
  }
  throw "Python 3.13 was not found. Get it from python.org."
}
function Assert-Setup { if (-not (Test-Path -LiteralPath $Python)) { throw "Run .\dev.cmd setup first." } }

Push-Location -LiteralPath $Root
try {
  switch ($Do) {
    "setup" {
      if (-not (Test-Path -LiteralPath $Python)) { $Host313 = Find-Python; Invoke-Checked { & $Host313 -m venv .venv } }
      Invoke-Checked { & $Python -m pip install --disable-pip-version-check --quiet -e ".[dev,local-stt]" }
      Write-Host "Ready. Next: .\dev.cmd run"
    }
    "run" {
      Assert-Setup
      Invoke-Checked { cargo build --locked --release --manifest-path clients\Cargo.toml -p freefall-windows-app }
      $env:FREEFALL_BRAIN_PYTHON = $Python
      Start-Process (Join-Path $Root "clients\target\release\freefall-app.exe")
    }
    "test" {
      if ($Part -ne "rust") { Assert-Setup; Invoke-Checked { & $Python scripts\test.py } }
      if ($Part -ne "python") { Invoke-Checked { cargo test --locked --manifest-path clients\Cargo.toml --workspace } }
    }
    "installer" {
      $Host313 = Find-Python
      Invoke-Checked { powershell.exe -NoProfile -ExecutionPolicy Bypass -File clients\windows\packaging\build-msi.ps1 -Version $Version -HostPython $Host313 }
    }
  }
} finally { Pop-Location }
