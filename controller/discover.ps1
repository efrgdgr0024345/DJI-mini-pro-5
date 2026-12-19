# Windows PowerShell 5.1, interactive desktop. No device writes.
[CmdletBinding()]
param(
    [string] $Device,
    [string[]] $Folder = @(),
    [string] $ExportKmz
)
$ErrorActionPreference = 'Stop'
$shell = New-Object -ComObject Shell.Application
$computer = $shell.NameSpace(17)  # ssfDRIVES (This PC)
if ($null -eq $computer) { throw 'This PC unavailable in this session' }
# Explorer exposes MTP devices as virtual folders, not drive letters.
$devices = @($computer.Items() | Where-Object { $_.IsFolder -and -not $_.IsFileSystem })
if (-not $Device) {
    if ($Folder.Count -or $ExportKmz) { throw 'Select one device first' }
    $devices | Select-Object Name, Type
    return
}
$selected = @($devices | Where-Object { $_.Name -ceq $Device })
if ($selected.Count -ne 1) { throw 'Expected one matching virtual device' }
$location = $selected[0].GetFolder
foreach ($segment in $Folder) {
    $children = @($location.Items() | Where-Object { $_.IsFolder -and $_.Name -ceq $segment })
    if ($children.Count -ne 1) { throw 'Folder missing or ambiguous' }
    $location = $children[0].GetFolder
}
if (-not $ExportKmz) {
    $location.Items() | Select-Object Name, IsFolder, Size
    return
}

# Export a single selected file to a fresh directory in the local user profile.
if ($ExportKmz -notmatch '^[^\\/:*?"<>|]+\.kmz$') { throw 'Choose an exact KMZ filename' }
$files = @($location.Items() | Where-Object { -not $_.IsFolder -and $_.Name -ceq $ExportKmz })
if ($files.Count -ne 1) { throw 'Missing or ambiguous mission' }
$expected = [long]$files[0].Size
if ($expected -le 0) { throw 'Cannot verify source length' }
$destination = Join-Path $env:LOCALAPPDATA ('BAL-export-' + [guid]::NewGuid())
$drive = [System.IO.DriveInfo]::new([System.IO.Path]::GetPathRoot($destination))
if ($drive.DriveType -ne 'Fixed') { throw 'Local fixed storage required' }
New-Item -ItemType Directory -Path $destination | Out-Null
$local = $shell.NameSpace($destination)
if ($null -eq $local -or -not $local.Self.IsFileSystem) { throw 'Invalid export folder' }
$local.CopyHere($files[0], 0)
$target = Join-Path $destination $ExportKmz
$limit = [DateTime]::UtcNow.AddMinutes(2)
do {
    Start-Sleep -Milliseconds 250
    if ([DateTime]::UtcNow -gt $limit) { throw 'Export timed out. Discard the incomplete copy' }
} until ((Test-Path -LiteralPath $target -PathType Leaf) -and
         ((Get-Item -LiteralPath $target).Length -eq $expected))
Add-Type -AssemblyName System.IO.Compression.FileSystem
$zip = [IO.Compression.ZipFile]::OpenRead($target)
try {
    if ($zip.Entries.Count -eq 0) { throw 'Empty archive' }
} finally { $zip.Dispose() }
Get-FileHash -Algorithm SHA256 -LiteralPath $target
