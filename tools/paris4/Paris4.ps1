param(
    [ValidateSet('plan','fetch','audit')][string]$Mode = 'plan',
    [ValidateSet('A','B','C','D','E')][string]$Group = 'A',
    [string]$Python
)
$ErrorActionPreference = 'Stop'
$Group = $Group.ToUpperInvariant()
$Mode = $Mode.ToLowerInvariant()
$scriptFile = Join-Path $PSScriptRoot 'paris4.py'
if (!$Python) {
    $env:UV_CACHE_DIR = "$env:LOCALAPPDATA\uv\cache"
    $env:UV_LINK_MODE = 'copy'
    $Python = uv python find '>=3.12'
    if ($LASTEXITCODE) { throw 'Install Python with uv python install 3.13' }
}
if ($Mode -eq 'plan') {
    & $Python -B -u $scriptFile $Mode $Group
} else {
    $volume = Get-Volume -DriveLetter D
    if ($volume.FileSystemLabel -ne 'SSD' -or $volume.HealthStatus -ne 'Healthy') {
        throw 'Check D: identity and health before proceeding.'
    }
    # Python checks for redirected directories before writing.
    & $Python -B -u $scriptFile $Mode $Group
}
exit $LASTEXITCODE
