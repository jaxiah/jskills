param([string]$jskills = $PSScriptRoot)

$targetsFile = Join-Path $jskills 'install-targets.local.txt'
if (-not (Test-Path $targetsFile)) {
    Write-Error "Missing local target config: $targetsFile"
    Write-Error "Create it with one agent skills directory per line, for example: %USERPROFILE%\.codex\skills"
    exit 1
}

$targets = Get-Content $targetsFile |
    ForEach-Object { $_.Trim() } |
    Where-Object { $_ -and -not $_.StartsWith('#') } |
    ForEach-Object { [Environment]::ExpandEnvironmentVariables($_) }

if (-not $targets) {
    Write-Error "No install targets found in $targetsFile"
    exit 1
}

$dirs = Get-ChildItem $jskills -Directory |
    Where-Object { $_.Name -notlike '.*' -and (Test-Path -LiteralPath (Join-Path $_.FullName 'SKILL.md')) }

foreach ($target in $targets) {
    New-Item -ItemType Directory -Force -Path $target | Out-Null
    Write-Host "`n-> $target"
    foreach ($dir in $dirs) {
        $dest = Join-Path $target $dir.Name
        $existed = Test-Path -LiteralPath $dest
        robocopy $dir.FullName $dest /E /XD __pycache__ /XF *.pyc /NFL /NDL /NJH /NJS /NP | Out-Null
        if ($LASTEXITCODE -ge 8) {
            Write-Error "Failed to install $($dir.Name) to $dest (robocopy exit $LASTEXITCODE)"
            exit 1
        }
        if ($existed) {
            Write-Host "UPDATE  $($dir.Name)"
        } else {
            Write-Host "COPY    $($dir.Name)"
        }
    }
}

exit 0
