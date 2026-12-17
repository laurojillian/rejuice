param([string]$ReleasePath = (Join-Path $PSScriptRoot '../Release'))
$ErrorActionPreference = 'Stop'
$version = (Get-Content (Join-Path $PSScriptRoot '../package.json') -Raw | ConvertFrom-Json).version
$setup = Get-Item -LiteralPath (Join-Path $ReleasePath "Rejuice-$version-Setup-Win64.exe")
$type = [Reflection.Assembly]::LoadFile($setup.FullName).GetType('RejuiceSetup',$true)
$flags = [Reflection.BindingFlags]'Static,NonPublic'
$default = $type.GetField('Location',$flags).GetValue($null)
if ($default -ne (Join-Path $env:ProgramFiles 'Rejuice')) { throw 'Wrong default program folder' }
$protected = $type.GetMethod('IsProgramFolder',$flags)
if (!$protected.Invoke($null,@($default)) -or $protected.Invoke($null,@('C:\Program Files Other\Rejuice'))) {
    throw 'Wrong elevation route'
}
$base = [IO.Path]::GetFullPath([IO.Path]::GetTempPath())
$leaf = 'rejuice-check-' + [Guid]::NewGuid().ToString('N')
$work = [IO.Directory]::CreateDirectory((Join-Path $base $leaf)).FullName
try {
    $dir = [IO.Directory]::CreateDirectory((Join-Path $work 'Custom install')).FullName
    $exe = [IO.Path]::Combine($dir,'Rejuice.exe')
    $payload = Join-Path $ReleasePath "Rejuice-$version-Portable-Win64.zip"
    $zip = [IO.Compression.ZipFile]::OpenRead((Get-Item -LiteralPath $payload).FullName)
    try {
        foreach ($name in 'Rejuice.exe','_rejuice/bin/RejuiceReader.dll') {
            $file = [IO.Path]::Combine($dir,$name)
            [void][IO.Directory]::CreateDirectory([IO.Path]::GetDirectoryName($file))
            [IO.Compression.ZipFileExtensions]::ExtractToFile($zip.GetEntry($name), $file)
        }
    } finally { $zip.Dispose() }
    $identify = $type.GetMethod('InstalledVersion',$flags)
    if ($identify.Invoke($null,@($dir))) { throw 'Portable misidentified' }
    $marker = [IO.Path]::Combine($dir,'installed.flag')
    [IO.File]::WriteAllText($marker,'wrong marker')
    if ($identify.Invoke($null,@($dir))) { throw 'Invalid marker accepted' }
    [IO.File]::WriteAllText($marker,'Use the per-user workspace.')
    if ($identify.Invoke($null,@($dir)).ToString() -ne $version) { throw 'Version detection failed' }
    if ($type.GetMethod('Discover',$flags).Invoke($null,@($dir)) -ne $dir) { throw 'Wrong app-supplied location' }
    $shell = New-Object -ComObject WScript.Shell
    foreach ($role in 'Desktop','Start Menu') {
        $folder = [IO.Directory]::CreateDirectory([IO.Path]::Combine($work,$role)).FullName
        $old = [IO.Path]::Combine($folder,'Rejuice 0.9.1.lnk')
        $link = $shell.CreateShortcut($old)
        $link.TargetPath = $exe
        $link.Save()
        $candidates = $type.GetMethod('Shortcuts',$flags).Invoke($null,@($folder,$null))
        if ($candidates -notcontains $dir) { throw 'Shortcut did not resolve' }
        $write = $type.GetMethod('WriteShortcut',$flags)
        $write.Invoke($null,@($dir,$folder))
        $write.Invoke($null,@($dir,$folder))
        $current = [IO.Path]::Combine($folder,'Rejuice.lnk')
        $link = $shell.CreateShortcut($current)
        if ([IO.File]::Exists($old) -or $link.TargetPath -ne $exe -or $link.WorkingDirectory -ne $dir -or
            $link.IconLocation -notlike '*Rejuice.exe,0') { throw 'Shortcut refresh failed' }
        $link.TargetPath = [IO.Path]::Combine($work,'Other.exe')
        $link.Save()
        $blocked = $false
        try { $write.Invoke($null,@($dir,$folder)) } catch { $blocked = $true }
        if (!$blocked -or $shell.CreateShortcut($current).TargetPath -eq $exe) { throw 'Unrelated shortcut overwritten' }
    }
    'Installed edition, version, custom path, elevation and shortcut migration verified'
} finally {
    $resolved = (Resolve-Path -LiteralPath $work).Path
    if ($resolved -ne [IO.Path]::Combine($base,$leaf) -or (Get-Item -LiteralPath $resolved).LinkType) {
        throw 'Unexpected test folder'
    }
    Remove-Item -LiteralPath $resolved -Recurse -Force
}
