[CmdletBinding(SupportsShouldProcess)]
param(
    [switch]$CurrentUser,
    [switch]$AllowReviewedUpgrade,
    [string]$TeamLibrary = (Join-Path ([Environment]::GetFolderPath('MyDocuments')) 'GriptapeNodes/libraries/HMB_GP_Production')
)

$ErrorActionPreference = 'Stop'
$processes = Get-CimInstance Win32_Process | Where-Object {
    $_.Name -eq 'griptape-nodes-desktop.exe' -or
    $_.ExecutablePath -like '*griptape*engine-bundle*'
}
if ($processes) { throw 'Save work and close Griptape Desktop before applying the update hold.' }

if ($AllowReviewedUpgrade) {
    $TeamLibrary = (Resolve-Path -LiteralPath $TeamLibrary).Path
    $version = '1.0.59'
    $metadata = Get-Content -LiteralPath (Join-Path $TeamLibrary 'griptape-nodes-library.json') -Raw | ConvertFrom-Json
    $head = git -C $TeamLibrary rev-parse HEAD
    if ($LASTEXITCODE -ne 0 -or $head -cnotmatch '^[a-f0-9]{40}$' -or $metadata.metadata.library_version -cne $version) {
        throw "Update the Team library to v$version first."
    }
    $changes = git -C $TeamLibrary status --porcelain --untracked-files=no
    if ($LASTEXITCODE -ne 0 -or $changes) { throw 'The Team library must match its installed release.' }
    $remote = 'https://github.com/Honggooni/HMB_GP_Production.git'
    $published = git ls-remote --exit-code --heads $remote 'refs/heads/main'
    if ($LASTEXITCODE -ne 0 -or $head -cne (($published -split '\s+')[0])) {
        throw 'Update the Team library from the published main branch first.'
    }
    $desktopRoot = Join-Path $env:LOCALAPPDATA 'ai.griptape.nodes.desktop/current'
    $desktop = (Get-Item -LiteralPath (Join-Path $desktopRoot 'griptape-nodes-desktop.exe')).VersionInfo.ProductVersion
    if ($desktop -eq '0.33.0') { Write-Output 'Griptape Desktop 0.33.0 is already installed.'; return }
    if ($desktop -ne '0.32.0') { throw 'This Team update is for Desktop 0.32.0.' }
    $auditUri = 'https://api.github.com/repos/Honggooni/HMB_GP_Production/actions/workflows/release-audit.yml/runs'
    $runs = Invoke-RestMethod -Uri "$($auditUri)?branch=main&event=push&head_sha=$head&status=success&per_page=1" -TimeoutSec 20
    $passedAudit = $runs.workflow_runs | Where-Object { $_.head_sha -ceq $head -and $_.conclusion -eq 'success' } | Select-Object -First 1
    if (-not $passedAudit) { throw 'The installed Team commit has not completed its release audit.' }
    $feed = Invoke-RestMethod -Uri 'https://downloads.griptapenodes.com/stable/releases.win-x64-stable.json' -TimeoutSec 20
    $latest = $feed.Assets | Where-Object { $_.PackageId -eq 'ai.griptape.nodes.desktop' -and $_.Type -eq 'Full' -and $_.Version -match '^\d+\.\d+\.\d+$' } |
        Sort-Object { [version]$_.Version } -Descending | Select-Object -First 1
    if ($latest.Version -ne '0.33.0' -or $latest.SHA256 -ine 'e81db7559046b59d32738cd9a7fa30381fdb17dbd5e7183233feea95064b28c6') {
        throw 'The official Stable feed no longer offers the reviewed 0.33.0 as its newest update. Use the approved Team installer for the exact version.'
    }
}

if ($CurrentUser) {
    $name = 'GTN_DESKTOP_DISABLE_UPDATES'
    $previous = [Environment]::GetEnvironmentVariable($name, 'User')
    $desired = if ($AllowReviewedUpgrade) { $null } else { '1' }
    if ($PSCmdlet.ShouldProcess($name, 'Set Desktop update availability for this Windows user')) {
        [Environment]::SetEnvironmentVariable($name, $desired, 'User')
        [Environment]::SetEnvironmentVariable($name, $desired, 'Process')
        if ([Environment]::GetEnvironmentVariable($name, 'User') -ne $desired) {
            throw 'The user update setting could not be verified.'
        }
        [pscustomobject]@{ Scope = 'CurrentUser'; Applied = $true; PreviousValue = $previous; Hold = -not $AllowReviewedUpgrade }
    }
    return
}

$principal = [Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()
if (-not $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
    throw 'The computer policy must be deployed by an administrator.'
}
$directory = Join-Path $env:ProgramData 'GriptapeNodes'
$policy = Join-Path $directory 'policy.json'
$existing = $null
$hold = -not $AllowReviewedUpgrade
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
    $settings = [Text.Encoding]::UTF8.GetString($existing).TrimStart([char]0xFEFF) | ConvertFrom-Json
    if ($settings -isnot [pscustomobject]) { throw 'The existing policy must be a JSON object.' }
    if ($settings.disableUpdates -is [bool] -and $settings.disableUpdates -eq $hold) {
        [pscustomobject]@{ Scope = 'Computer'; Applied = $true; Path = $policy; AlreadySet = $true; Hold = $hold }
        return
    }
} else {
    $settings = [pscustomobject]@{}
}
if ($PSCmdlet.ShouldProcess($policy, 'Set Desktop update availability on this computer')) {
    New-Item -ItemType Directory -Path $directory -Force | Out-Null
    $settings | Add-Member -NotePropertyName disableUpdates -NotePropertyValue $hold -Force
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
        if ($verified.disableUpdates -isnot [bool] -or $verified.disableUpdates -ne $hold) {
            throw 'The Desktop update setting could not be verified.'
        }
        [pscustomobject]@{ Scope = 'Computer'; Applied = $true; Path = $policy; Backup = $backup; Hold = $hold }
    } finally {
        if (Test-Path -LiteralPath $pending) { Remove-Item -LiteralPath $pending }
    }
}
