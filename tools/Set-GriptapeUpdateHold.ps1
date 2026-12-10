[CmdletBinding(SupportsShouldProcess)]
param()

$ErrorActionPreference = 'Stop'
$processes = Get-CimInstance Win32_Process | Where-Object {
    $_.Name -eq 'griptape-nodes-desktop.exe' -or
    $_.ExecutablePath -like '*griptape*engine-bundle*'
}
if ($processes) { throw 'Save work and close Griptape Desktop before applying the update hold.' }

$principal = [Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()
if (-not $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
    throw 'The computer policy must be deployed by an administrator.'
}
$directory = Join-Path $env:ProgramData 'GriptapeNodes'
$policy = Join-Path $directory 'policy.json'
$existing = $null
$alreadySet = $false
$backup = $null
$setting = $null
if (Test-Path -LiteralPath $directory) {
    if ((Get-Item -LiteralPath $directory).Attributes -band [IO.FileAttributes]::ReparsePoint) {
        throw 'The policy directory must not be a reparse point.'
    }
}
if (Test-Path -LiteralPath $policy) {
    if ((Get-Item -LiteralPath $policy).Attributes -band [IO.FileAttributes]::ReparsePoint) {
        throw 'The policy file must not be a reparse point.'
    }
    $existing = [IO.File]::ReadAllBytes($policy)
    $raw = [Text.UTF8Encoding]::new($false, $true).GetString($existing)
    $settings = $raw.TrimStart([char]0xFEFF) | ConvertFrom-Json
    if ($settings -isnot [pscustomobject]) { throw 'The existing policy must be a JSON object.' }
    $setting = $settings.PSObject.Properties['disableUpdates']
    $alreadySet = $setting.Name -ceq 'disableUpdates' -and $setting.Value -is [bool] -and $setting.Value -and
        -not $raw.StartsWith([string][char]0xFEFF, [StringComparison]::Ordinal)
} else {
    $settings = [pscustomobject]@{}
}
if (-not $PSCmdlet.ShouldProcess($policy, 'Hold Team Desktop update notifications and preserve cached pending packages')) {
    return
}
if (-not $alreadySet) {
    New-Item -ItemType Directory -Path $directory -Force | Out-Null
    if ($setting) { $settings.PSObject.Properties.Remove($setting.Name) }
    $settings | Add-Member -NotePropertyName disableUpdates -NotePropertyValue $true
    $suffix = [Guid]::NewGuid().ToString('N')
    $pending = Join-Path $directory "policy-$suffix.tmp"
    $backup = if ($null -ne $existing) { Join-Path $directory "policy-$suffix.bak" } else { $null }
    try {
        [IO.File]::WriteAllText($pending, ($settings | ConvertTo-Json -Depth 100), [Text.UTF8Encoding]::new($false))
        if ($null -ne $existing) {
            if ([Convert]::ToBase64String([IO.File]::ReadAllBytes($policy)) -cne [Convert]::ToBase64String($existing)) {
                throw 'The policy changed while preparing the update hold.'
            }
            [IO.File]::Replace($pending, $policy, $backup)
        } else {
            [IO.File]::Move($pending, $policy)
        }
        $verified = Get-Content -LiteralPath $policy -Raw | ConvertFrom-Json
        if ($verified.disableUpdates -isnot [bool] -or -not $verified.disableUpdates) {
            throw 'The Desktop update setting could not be verified.'
        }
    } finally {
        if (Test-Path -LiteralPath $pending) { Remove-Item -LiteralPath $pending }
    }
}

$desktopRoot = Join-Path $env:LOCALAPPDATA 'ai.griptape.nodes.desktop/current'
$desktopPython = Join-Path $desktopRoot 'resources/engine-bundle/python/python.exe'
$managedUpdate = Join-Path $PSScriptRoot 'hmb_team_managed_update.py'
if (-not (Test-Path -LiteralPath $desktopPython -PathType Leaf)) {
    $packages = Join-Path (Split-Path -Parent $desktopRoot) 'packages'
    if (-not (Test-Path -LiteralPath $desktopRoot) -and -not (Test-Path -LiteralPath $packages)) {
        [pscustomobject]@{ Scope = 'Computer'; Applied = $true; Path = $policy; Backup = $backup;
            AlreadySet = $alreadySet; Hold = $true; DesktopInstalled = $false }
        return
    }
    throw 'The machine hold is set. Before opening Desktop, each Team Windows user must run hmb_team_managed_update.py --quarantine-pending-desktop.'
}
$cache = & $desktopPython -B -X utf8 $managedUpdate --quarantine-pending-desktop
if ($LASTEXITCODE -ne 0) {
    throw 'The machine hold is set, but the pending cache check failed. Keep Desktop closed and run hmb_team_managed_update.py --quarantine-pending-desktop as the Team Windows user.'
}
$cacheResult = ($cache -join "`n") | ConvertFrom-Json
if ($cacheResult.status -cne 'team_desktop_hold_ready') { throw 'The Team Desktop update cache check did not complete.' }
[pscustomobject]@{ Scope = 'Computer'; Applied = $true; Path = $policy; Backup = $backup; AlreadySet = $alreadySet;
    Hold = $true; HeldPackages = $cacheResult.held_packages; PackageBackup = $cacheResult.backup }
