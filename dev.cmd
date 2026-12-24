@rem Windows blocks script files by default: this starts dev.ps1 for this one run only.
@powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0dev.ps1" %*
