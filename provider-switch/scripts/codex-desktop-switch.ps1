[CmdletBinding()]
param(
    [Parameter(Mandatory = $true, Position = 0)]
    [ValidateSet('duck', 'openai')]
    [string]$Mode,

    [switch]$DryRun
)

$ErrorActionPreference = 'Stop'
$codexHome = if ($env:CODEX_HOME) { $env:CODEX_HOME } else { Join-Path $HOME '.codex' }
$runtimeDir = Join-Path $codexHome 'provider-switch\windows'
$configPath = Join-Path $codexHome 'config.toml'
$sharedPath = Join-Path $codexHome 'shared.config.toml'
$mergerPath = Join-Path $runtimeDir 'codex_config_merge.py'
$secretPath = Join-Path $runtimeDir 'duckcoding-key.dpapi.xml'
$waitSeconds = 25
$gracefulCloseSeconds = 4

if ($Mode -eq 'duck') {
    $providerPath = Join-Path $codexHome 'duckcoding.provider.toml'
    $expectedProvider = 'duckcoding'
    $label = 'DuckCoding'
} else {
    $providerPath = Join-Path $codexHome 'openai.provider.toml'
    $expectedProvider = 'openai'
    $label = 'OpenAI Codex Subscription'
}

foreach ($required in @($mergerPath, $providerPath, $sharedPath)) {
    if (-not (Test-Path -LiteralPath $required -PathType Leaf)) {
        throw "Missing provider-switch file: $required"
    }
}

$python = Get-Command python.exe -ErrorAction Stop
& $python.Source --version *> $null
if ($LASTEXITCODE -ne 0) { throw 'Python is unavailable.' }

$package = Get-AppxPackage -Name 'OpenAI.Codex' | Sort-Object Version -Descending | Select-Object -First 1
if (-not $package) { throw 'OpenAI.Codex Windows package was not found.' }
$desktopExe = Join-Path $package.InstallLocation 'app\ChatGPT.exe'
if (-not (Test-Path -LiteralPath $desktopExe -PathType Leaf)) {
    throw "Codex desktop executable was not found: $desktopExe"
}

function Get-ProcessSnapshot {
    @(Get-CimInstance Win32_Process)
}

function Get-DesktopProcesses {
    @(Get-CimInstance Win32_Process -Filter "Name='ChatGPT.exe'" |
        Where-Object { $_.ExecutablePath -eq $desktopExe })
}

function Get-AppServers {
    @(Get-CimInstance Win32_Process -Filter "Name='codex.exe'" |
        Where-Object { $_.CommandLine -match '\sapp-server(?:\s|$)' })
}

function Get-DescendantProcessIds {
    param(
        [Parameter(Mandatory = $true)][int]$RootId,
        [Parameter(Mandatory = $true)][object[]]$Snapshot
    )

    $known = [Collections.Generic.HashSet[int]]::new()
    [void]$known.Add($RootId)
    do {
        $added = $false
        foreach ($process in $Snapshot) {
            $processId = [int]$process.ProcessId
            $parentId = [int]$process.ParentProcessId
            if ($known.Contains($parentId) -and $known.Add($processId)) {
                $added = $true
            }
        }
    } while ($added)

    @($known | Where-Object { $_ -ne $RootId })
}

function Get-LiveProcessIds {
    param([Parameter(Mandatory = $true)][int[]]$ProcessIds)

    @($ProcessIds | Where-Object {
        $null -ne (Get-Process -Id $_ -ErrorAction SilentlyContinue)
    })
}

function Test-RunningInsideCodex {
    param([Parameter(Mandatory = $true)][int[]]$DesktopTreeIds)

    $current = Get-CimInstance Win32_Process -Filter "ProcessId=$PID"
    for ($depth = 0; $current -and $depth -lt 32; $depth++) {
        if ($DesktopTreeIds -contains [int]$current.ProcessId) { return $true }
        if (-not $current.ParentProcessId) { break }
        $parentId = $current.ParentProcessId
        $current = Get-CimInstance Win32_Process -Filter "ProcessId=$parentId" -ErrorAction SilentlyContinue
    }
    return $false
}

$desktopProcesses = @(Get-DesktopProcesses)
$rootCandidates = @($desktopProcesses | Where-Object {
    $desktopProcesses.ProcessId -notcontains $_.ParentProcessId
})
if ($rootCandidates.Count -gt 1) {
    throw 'Multiple Codex desktop roots were found; close them manually before switching.'
}

$snapshot = @(Get-ProcessSnapshot)
$desktopTreeIds = @()
$treeAppServers = @()
if ($rootCandidates.Count -eq 1) {
    $rootId = [int]$rootCandidates[0].ProcessId
    $desktopTreeIds = @($rootId) + @(Get-DescendantProcessIds -RootId $rootId -Snapshot $snapshot)
    $treeAppServers = @(Get-AppServers | Where-Object { $desktopTreeIds -contains [int]$_.ProcessId })
} else {
    $orphanedAppServers = @(Get-AppServers)
    if ($orphanedAppServers.Count -gt 0) {
        throw 'A Codex app-server is running without a verified desktop root; close it normally before switching.'
    }
}

if ($Mode -eq 'duck' -and -not $env:DUCKCODING_API_KEY -and
    -not (Test-Path -LiteralPath $secretPath -PathType Leaf)) {
    throw "DuckCoding credential is unavailable. Run 'codexduckkey' first."
}

Write-Output "Target provider: $label"
Write-Output "Shared CODEX_HOME: $codexHome"
Write-Output "Desktop root PID: $(if ($rootCandidates) { $rootCandidates[0].ProcessId } else { 'not running' })"
Write-Output "Verified desktop tree PIDs: $(if ($desktopTreeIds) { $desktopTreeIds -join ', ' } else { 'none' })"
Write-Output "Tree app-server PIDs: $(if ($treeAppServers) { $treeAppServers.ProcessId -join ', ' } else { 'none' })"
Write-Output 'Shared memories: enabled and verified on every switch'
Write-Output "Desktop launcher: $desktopExe"

if ($DryRun) {
    Write-Output 'Dry run complete; no process or configuration was changed.'
    exit 0
}

if ($desktopTreeIds.Count -gt 0 -and (Test-RunningInsideCodex -DesktopTreeIds $desktopTreeIds)) {
    throw 'Run this command from Windows Terminal or PowerShell outside the Codex app.'
}

if ($rootCandidates.Count -eq 1) {
    $rootId = [int]$rootCandidates[0].ProcessId
    $rootProcess = Get-Process -Id $rootId -ErrorAction Stop
    Write-Output 'Closing Codex desktop cleanly...'
    [void]$rootProcess.CloseMainWindow()

    $deadline = [DateTime]::UtcNow.AddSeconds($gracefulCloseSeconds)
    do {
        Start-Sleep -Milliseconds 200
        $liveTreeIds = @(Get-LiveProcessIds -ProcessIds $desktopTreeIds)
        if ($liveTreeIds.Count -eq 0) { break }
    } while ([DateTime]::UtcNow -lt $deadline)

    if ($liveTreeIds.Count -gt 0) {
        Write-Output 'Codex remained in the tray; stopping only the verified desktop process tree...'
        $freshSnapshot = @(Get-ProcessSnapshot)
        if (Get-Process -Id $rootId -ErrorAction SilentlyContinue) {
            $freshTreeIds = @($rootId) + @(Get-DescendantProcessIds -RootId $rootId -Snapshot $freshSnapshot)
            $desktopTreeIds = @($desktopTreeIds + $freshTreeIds | Sort-Object -Unique)
        }
        $descendantIds = @($desktopTreeIds | Where-Object { $_ -ne $rootId })
        if ($descendantIds.Count -gt 0) {
            Stop-Process -Id $descendantIds -Force -ErrorAction SilentlyContinue
        }
        Stop-Process -Id $rootId -Force -ErrorAction SilentlyContinue
    }

    $deadline = [DateTime]::UtcNow.AddSeconds(10)
    do {
        Start-Sleep -Milliseconds 200
        $liveTreeIds = @(Get-LiveProcessIds -ProcessIds $desktopTreeIds)
        if ($liveTreeIds.Count -eq 0) { break }
    } while ([DateTime]::UtcNow -lt $deadline)
    if ($liveTreeIds.Count -gt 0) {
        throw "Verified Codex desktop processes did not exit: $($liveTreeIds -join ', '); provider was not changed."
    }
}

& $python.Source $mergerPath $configPath $providerPath $sharedPath
if ($LASTEXITCODE -ne 0) { throw 'Provider configuration update failed.' }

$originalDuckKey = $env:DUCKCODING_API_KEY
$loadedEncryptedKey = $false
try {
    if ($Mode -eq 'duck' -and -not $env:DUCKCODING_API_KEY) {
        $secureKey = Import-Clixml -LiteralPath $secretPath
        $pointer = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($secureKey)
        try {
            $env:DUCKCODING_API_KEY = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($pointer)
            $loadedEncryptedKey = $true
        } finally {
            [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($pointer)
        }
    }
    if ($Mode -eq 'openai') {
        Remove-Item Env:DUCKCODING_API_KEY -ErrorAction SilentlyContinue
    }
    Write-Output 'Starting Codex desktop...'
    Start-Process -FilePath $desktopExe -WorkingDirectory (Split-Path -Parent $desktopExe) | Out-Null
} finally {
    if ($null -ne $originalDuckKey) {
        $env:DUCKCODING_API_KEY = $originalDuckKey
    } else {
        Remove-Item Env:DUCKCODING_API_KEY -ErrorAction SilentlyContinue
    }
    if ($loadedEncryptedKey) { $secureKey = $null }
}

$deadline = [DateTime]::UtcNow.AddSeconds($waitSeconds)
do {
    Start-Sleep -Milliseconds 250
    $startedDesktop = @(Get-DesktopProcesses)
    if ($startedDesktop.Count -gt 0) {
        $startedRoots = @($startedDesktop | Where-Object {
            $startedDesktop.ProcessId -notcontains $_.ParentProcessId
        })
        if ($startedRoots.Count -eq 1) {
            $startedSnapshot = @(Get-ProcessSnapshot)
            $startedTreeIds = @([int]$startedRoots[0].ProcessId) + @(
                Get-DescendantProcessIds -RootId ([int]$startedRoots[0].ProcessId) -Snapshot $startedSnapshot
            )
            $startedServers = @(Get-AppServers | Where-Object {
                $startedTreeIds -contains [int]$_.ProcessId
            })
            if ($startedServers.Count -gt 0) { break }
        }
    }
} while ([DateTime]::UtcNow -lt $deadline)

if ($startedRoots.Count -ne 1 -or $startedServers.Count -eq 0) {
    throw "Provider is configured as $expectedProvider, but Codex desktop did not fully start. Start it manually."
}

$configuredProvider = & $python.Source -c "import pathlib,tomllib,sys; print(tomllib.loads(pathlib.Path(sys.argv[1]).read_text(encoding='utf-8')).get('model_provider',''))" $configPath
if ($LASTEXITCODE -ne 0 -or $configuredProvider -ne $expectedProvider) {
    throw "Provider verification failed: expected $expectedProvider, found $configuredProvider"
}

Write-Output "Ready for new tasks: $label"
Write-Output "Verified configured provider: $expectedProvider"
Write-Output "Projects, task history, worktrees, and memories still use: $codexHome"
Write-Output 'Open a new task; an existing task never changes provider in place.'
