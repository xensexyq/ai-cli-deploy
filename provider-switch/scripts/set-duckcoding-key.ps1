[CmdletBinding()]
param()

$ErrorActionPreference = 'Stop'
$codexHome = if ($env:CODEX_HOME) { $env:CODEX_HOME } else { Join-Path $HOME '.codex' }
$runtimeDir = Join-Path $codexHome 'provider-switch\windows'
$secretPath = Join-Path $runtimeDir 'duckcoding-key.dpapi.xml'
New-Item -ItemType Directory -Path $runtimeDir -Force | Out-Null

if ($env:DUCKCODING_API_KEY) {
    $secureKey = ConvertTo-SecureString $env:DUCKCODING_API_KEY -AsPlainText -Force
} else {
    $secureKey = Read-Host 'DuckCoding API key' -AsSecureString
}
if ($secureKey.Length -eq 0) { throw 'DuckCoding API key cannot be empty.' }
$secureKey | Export-Clixml -LiteralPath $secretPath -Force
Write-Output "DuckCoding key saved with Windows DPAPI for the current user: $secretPath"
