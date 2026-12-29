# Runs ACO in the background on this computer: .\aco.ps1 start|stop|restart|status|log
# If Windows does not allow scripts: powershell -ExecutionPolicy Bypass -File aco.ps1 start
# Options after start or restart go to `aco serve`, such as --port 8081.
# Settings of this computer come from %APPDATA%\aco\aco.env (or the file in ACO_ENV): ACO_VENV, the Python environment
# (default .venv in this folder), and the ACO_LLM_ variables, see docs/llm.md.
# Only ASCII here, and no syntax newer than Windows PowerShell 5.1.
$ErrorActionPreference = 'Stop'

$data = Join-Path $PSScriptRoot 'data'
$pidFile = Join-Path $data 'serve.pid'
$log = Join-Path $data 'serve.log'
if ($env:ACO_ENV) { $envFile = $env:ACO_ENV }
elseif ($env:ACO_HOME) { $envFile = Join-Path $env:ACO_HOME 'aco.env' }
else { $envFile = Join-Path (Join-Path $env:APPDATA 'aco') 'aco.env' }

function Fail($text) {
    [Console]::Error.WriteLine($text)
    exit 1
}

# The number of the running process, or nothing; a number that another program has taken since does not count.
function Get-Running {
    if (-not (Test-Path -LiteralPath $pidFile)) { return }
    $number = "$(Get-Content -LiteralPath $pidFile -TotalCount 1)".Trim()
    if ($number -notmatch '^[0-9]+$') { return }
    $found = Get-CimInstance Win32_Process -Filter "ProcessId = $number"
    if ($found -and $found.CommandLine -like '*-m aco serve*') { [int]$number }
}

# A process and all that it started: cmd, Python, and the server of --watch.
function Get-Tree($number) {
    $number
    foreach ($child in Get-CimInstance Win32_Process -Filter "ParentProcessId = $number") { Get-Tree $child.ProcessId }
}

# The variables in the settings file: lines NAME=value, the value in quotes or not.
function Read-Settings {
    $found = @{}
    if (Test-Path -LiteralPath $envFile) {
        foreach ($line in Get-Content -LiteralPath $envFile -Encoding UTF8) {
            if ($line -match '^\s*(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*)=(.*)$') {
                $name = $Matches[1]
                $value = $Matches[2].Trim()
                if ($value -match '^"(.*)"$' -or $value -match "^'(.*)'$") { $value = $Matches[1] }
                $found[$name] = $value
            }
        }
    }
    $found
}

function Get-Python($settings) {
    $place = $settings['ACO_VENV']
    if (-not $place) { $place = $env:ACO_VENV }
    if (-not $place) { $place = Join-Path $PSScriptRoot '.venv' }
    $place = [Environment]::ExpandEnvironmentVariables($place) -replace '^~(?=[\\/]|$)', $HOME.Replace('$', '$$')
    Join-Path (Join-Path $place 'Scripts') 'python.exe'
}

function Start-Aco($options) {
    $running = Get-Running
    if ($running) { Fail "ACO is already running (process $running)" }
    if (-not (Test-Path -LiteralPath $envFile)) {
        New-Item -ItemType Directory -Force (Split-Path -Parent $envFile) | Out-Null
        Set-Content -LiteralPath $envFile -Encoding ASCII -Value @'
# Settings of ACO on this computer: remove the # of those you need.
# Python environment, if not .venv in the folder of ACO:
# ACO_VENV=~\path\to\environment
# An LLM, see docs/llm.md:
# ACO_LLM_FORMAT=claude
# ACO_LLM_BASE_URL=https://api.anthropic.com
# ACO_LLM_MODEL=claude-opus-5-5
# ACO_LLM_API_KEY=
'@
        Write-Host "Created ${envFile}: set the Python environment and the LLM there"
    }
    $settings = Read-Settings
    $python = Get-Python $settings
    if (-not (Test-Path -LiteralPath $python)) { Fail "No Python at ${python}: set ACO_VENV in $envFile to an environment with Python 3.14" }
    & $python -c 'import sqlite3, sys; sys.exit(sys.version_info < (3, 14) or sqlite3.sqlite_version_info < (3, 37))'
    if ($LASTEXITCODE) { Fail "$python is too old: ACO needs Python 3.14 with SQLite 3.37" }
    New-Item -ItemType Directory -Force $data | Out-Null
    if (Test-Path -LiteralPath $log) { Move-Item -LiteralPath $log "$log.old" -Force }

    $quoted = @($options | ForEach-Object { if ("$_" -match '[\s&|<>^()]') { "`"$_`"" } else { "$_" } }) -join ' '
    # cmd writes both outputs to one log. The hidden window is a console of its own: closing the terminal does not end ACO,
    # and stop can send Ctrl+C to it, which reaches the server that --watch starts too.
    $line = "/d /s /c `"`"$python`" -m aco serve $quoted >`"$log`" 2>&1`""
    $before = @{}
    try {  # the variables are for ACO, not for the terminal that starts it
        foreach ($name in $settings.Keys) {
            $before[$name] = [Environment]::GetEnvironmentVariable($name)
            [Environment]::SetEnvironmentVariable($name, $settings[$name])
        }
        if ($env:ACO_LLM_BASE_URL) {
            $model = if ($env:ACO_LLM_MODEL) { $env:ACO_LLM_MODEL } else { 'model from catalogue' }
            $key = if ($env:ACO_LLM_API_KEY) { '' } else { ', without a key' }
            Write-Host "LLM: $model at $env:ACO_LLM_BASE_URL$key"
        } else { Write-Host 'LLM: not set in the environment' }
        $process = Start-Process $env:ComSpec -ArgumentList $line -WorkingDirectory $PSScriptRoot -WindowStyle Hidden -PassThru
    } finally {
        foreach ($name in $before.Keys) { [Environment]::SetEnvironmentVariable($name, $before[$name]) }
    }
    Set-Content -LiteralPath $pidFile -Encoding ASCII -Value $process.Id

    for ($i = 0; $i -lt 150; $i++) {
        $ended = $process.HasExited
        $text = if (Test-Path -LiteralPath $log) { @(Get-Content -LiteralPath $log -Encoding UTF8) -join "`n" } else { '' }
        if ($ended) {
            Remove-Item -LiteralPath $pidFile -Force
            Fail "$text`nACO did not start"
        }
        if ($text -match 'https?://') {
            Write-Host $text
            return
        }
        Start-Sleep -Milliseconds 200
    }
    Fail "ACO has not answered after 30 s (process $($process.Id)): see $log"
}

function Stop-Aco {
    $running = Get-Running
    if (-not $running) {
        if (Test-Path -LiteralPath $pidFile) { Remove-Item -LiteralPath $pidFile -Force }
        Write-Host 'ACO is not running'
        return
    }
    # Ctrl+C lets ACO stop the active run and close its database; ending the process would not. Python sends it, because
    # the sender must leave its own console for that of ACO, and this terminal should keep its own.
    $processes = @(Get-Tree $running)
    $python = Get-Python (Read-Settings)
    if (-not (Test-Path -LiteralPath $python)) { Fail "No Python at ${python}: set ACO_VENV in $envFile" }
    & $python -c 'import ctypes, sys; k = ctypes.windll.kernel32; k.FreeConsole(); sys.exit(not (k.AttachConsole(int(sys.argv[1])) and k.SetConsoleCtrlHandler(None, True) and k.GenerateConsoleCtrlEvent(0, 0)))' $running
    if ($LASTEXITCODE) { Fail "ACO could not be told to stop (process $running)" }
    for ($i = 0; $i -lt 300; $i++) {
        if (-not (Get-Process -Id $processes -ErrorAction SilentlyContinue)) {
            Remove-Item -LiteralPath $pidFile -Force
            Write-Host 'ACO stopped'
            return
        }
        Start-Sleep -Milliseconds 200
    }
    Fail "ACO has not stopped after 60 s (process $running)"
}

# No param(): it would take options such as --port for its own.
$command, $options = $args
switch ($command) {
    'start' { Start-Aco $options }
    'stop' { Stop-Aco }
    'restart' { Stop-Aco; Start-Aco $options }
    'status' {
        $running = Get-Running
        if ($running) { Write-Host "ACO is running (process $running)" } else { Write-Host 'ACO is not running'; exit 3 }
    }
    'log' {
        if (-not (Test-Path -LiteralPath $log)) { Fail "No log yet at $log" }
        Get-Content -LiteralPath $log -Tail 50 -Wait -Encoding UTF8
    }
    default { Fail 'Usage: .\aco.ps1 start|stop|restart [OPTIONS OF serve] | status | log' }
}
