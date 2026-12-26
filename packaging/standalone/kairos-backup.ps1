<#
Copy the Kairos quick package, or restore a copy next to it. For Windows PowerShell; on Linux and macOS use kairos-backup.sh. It needs only Docker.

  powershell -ExecutionPolicy Bypass -File kairos-backup.ps1 copy [-Project kairos] [-Compose FILE] [FOLDER]
  powershell -ExecutionPolicy Bypass -File kairos-backup.ps1 restore [-Project kairos2] FOLDER

Guide: https://github.com/daycry/kairos/blob/main/docs/operations-backup.md#copy-the-quick-package
#>
param([Parameter(Position = 0)][string]$Action, [Parameter(Position = 1)][string]$Folder, [string]$Project, [string]$Compose)
$ErrorActionPreference = 'Stop'
$volumes = 'memory-postgres-data', 'db-password', 'api-dsn', 'settings', 'provider', 'identity'

# These five jobs run in a container without a network, from the API image that the installation already has. kairos-backup.sh holds the same text:
# neither quotes nor backslashes, because Windows PowerShell 5.1 does not pass them whole to a program.
# The hash of each volume is read from the volume, and the file is checked against it. Blocks of 1 MB: with those of tar, 10 kB, Docker Desktop writes to the disk of Windows fourteen times slower.
$seeJob = @'
set -eu
[ -f /copy/INVALID.txt ] && touch /copy/seen || exit 9
'@
$spaceJob = @'
set -eu
need=$(du -sk --apparent-size $1 | cut -f1)
need=$((need + need / 10 + 65536))
free=$(df -k --output=avail $2 | tail -1)
[ $free -ge $need ] || { echo Not enough space: $((need / 1024)) MB needed, $((free / 1024)) MB free; exit 1; }
'@
$copyJob = @'
set -eu
umask 077
cd /copy
for v in $V; do
  tar -C /volumes/$v --numeric-owner -b 2048 -cpf $v.tar .
  tar -C /volumes/$v --numeric-owner -b 2048 -cpf - . | sha256sum | sed s/-$/$v.tar/ >> SHA256SUMS
  echo Copied: $v
done
sha256sum compose.yaml .env kairos-copy.txt >> SHA256SUMS
sha256sum -c --strict --quiet SHA256SUMS
echo Every file is identical to its volume.
chown --reference=. .env * || true
'@
$verifyJob = @'
set -eu
cd /copy
[ -f SHA256SUMS ] || { echo Docker does not see the files of this copy; exit 1; }
cat SHA256SUMS >/dev/null || { echo Cannot read: SHA256SUMS; exit 1; }
bad=0 unread=0
for f in compose.yaml .env kairos-copy.txt $(for v in $V; do echo $v.tar; done); do
  [ -e $f ] || { echo Missing: $f; bad=1; continue; }
  h=$(sha256sum < $f) || { echo Cannot read: $f; unread=1; continue; }
  cut -c1-64,67- SHA256SUMS | grep -qxF ${h%% *}$f || { echo Not the one of SHA256SUMS: $f; bad=1; }
done
[ $bad = 0 ] || exit 9
[ $unread = 0 ]
'@
$restoreJob = @'
set -eu
for v in $V; do [ $(ls -A /volumes/$v | wc -l) = 0 ] || { echo Not empty, left as it was: $v; exit 1; }; done
for v in $V; do
  tar -C /volumes/$v --numeric-owner -b 2048 -xpf /copy/$v.tar
  tar -C /volumes/$v --numeric-owner -b 2048 -df /copy/$v.tar
  echo Restored and compared: $v
done
'@

$script:env = ''; $script:image = ''; $script:helper = ''; $script:running = @(); $script:warning = ''; $script:privacy = ' Only your user can open its folder.'; $script:result = 0
$unchecked = 'The copy was not checked: do not delete it. Nothing was restored.'
$code = 0; $interrupted = $true

# The lines that Docker answers. A failure of Docker ends the command.
function Get-Answer([string[]]$Arguments) {
  $answer = @(docker @Arguments)
  if ($LASTEXITCODE) { throw "docker $($Arguments[0]) failed." }
  $answer
}
function Assert-Name([string]$Name) { if ($Name -cnotmatch '^[a-z0-9][a-z0-9_-]*$') { throw "'$Name' is not a project name: use lower-case letters, digits, - and _." } }
function Get-Label([string]$Name, [string]$Container) { "$(Get-Answer 'inspect', '--format', ('{{index .Config.Labels `com.docker.compose.project.' + $Name + '`}}'), $Container)" }
function Get-Container([string]$Of, [string[]]$More) { Get-Answer (@('ps', '-q', '--filter', "label=com.docker.compose.project=$Of", '--filter', 'label=com.docker.compose.oneoff=False') + $More) }
# Without a separator at the end. `-File` gives 'C:\my copies"' when somebody writes "C:\my copies\", with the quotes.
function Get-Full([string]$Path) {
  if ($env:OS -eq 'Windows_NT') { $Path = $Path.TrimEnd('"') }
  $full = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($Path)
  $short = $full.TrimEnd([IO.Path]::DirectorySeparatorChar, [IO.Path]::AltDirectorySeparatorChar)
  if ($short.Length -lt [IO.Path]::GetPathRoot($full).Length) { $full } else { $short }
}
# A path between single quotes, for a command that is pasted: PowerShell changes nothing inside.
function Get-Quoted([string]$Path) { "'" + [Management.Automation.Language.CodeGeneration]::EscapeSingleQuotedStringContent($Path) + "'" }
function Test-Image { $ErrorActionPreference = 'Continue'; docker image inspect $script:image 2>&1 | Out-Null; -not $LASTEXITCODE }
function Write-Text([string]$Path, [string]$Text) { [IO.File]::WriteAllText($Path, $Text) }  # UTF-8 without a mark, and the line ends as they are

function Get-ComposeArgument {
  $arguments = @('compose', '-p', $Project)
  if (Test-Path -LiteralPath $script:env -PathType Leaf) { $arguments += '--env-file', $script:env }
  $arguments + @('-f', $Compose)
}

# The running containers, of this project or not, that have one of the six volumes.
function Get-User {
  $arguments = @('ps', '-q')
  foreach ($v in $volumes) { $arguments += '--filter', "volume=${Project}_$v" }
  Get-Answer $arguments
}

# <ro or rw volumes, or none> <ro or rw folder> <script> [argument...]
function Invoke-Job([string]$Mode, [string]$Access, [string]$Script, [string[]]$More) {
  $arguments = @('run', '--rm', '--init', '--name', $script:helper, '--network', 'none', '--user', '0', '--security-opt', 'label=disable', '--entrypoint', 'sh', '-e', "V=$volumes")
  if ($Mode -ne 'none') { foreach ($v in $volumes) { $arguments += '-v', "${Project}_${v}:/volumes/${v}:$Mode" } }
  $arguments += '-v', "${Folder}:/copy:$Access", $script:image, '-c', $Script.Replace("`r", ''), 'sh'
  if ($More) { $arguments += $More }
  docker @arguments | Out-Host
  $script:result = $LASTEXITCODE
  if ($script:result) { throw 'the job in the container failed.' }
}

function New-PrivateFolder([string]$Path) {
  if (Test-Path -LiteralPath $Path) { throw "$Path already exists. It must be a new folder." }
  New-Item -ItemType Directory -Path $Path | Out-Null
  if ($env:OS -eq 'Windows_NT') {
    $format = ''
    try { $format = (New-Object IO.DriveInfo ([IO.Path]::GetPathRoot($Path))).DriveFormat } catch { }  # a network path has none
    if ($format -notlike '*FAT*') {
      try {
        $acl = New-Object Security.AccessControl.DirectorySecurity
        $acl.SetAccessRuleProtection($true, $false)
        $acl.AddAccessRule((New-Object Security.AccessControl.FileSystemAccessRule ([Security.Principal.WindowsIdentity]::GetCurrent().User), 'FullControl', 'ContainerInherit, ObjectInherit', 'None', 'Allow'))
        Set-Acl -LiteralPath $Path -AclObject $acl
        if (-not (Get-Acl -LiteralPath $Path).AreAccessRulesProtected) { throw 'the disk ignores the permissions' }
        return
      } catch {
        [IO.Directory]::Delete($Path)
        throw "$Path cannot be made private ($($_.Exception.Message)). Nothing was written there: choose a folder on a local disk."
      }
    }
  } else {
    chmod 700 $Path
    if (-not $LASTEXITCODE) { return }
  }
  $script:privacy = ''
  Write-Host "WARNING: this disk has no permissions: whoever can read it can read the passwords in $Path." -ForegroundColor Yellow
}

# The names of the projects of this machine that are a Kairos, running or not.
function Get-Installed {
  $names = Get-Answer 'ps', '-a', '--filter', 'label=com.docker.compose.service=memory-api', '--filter', 'label=com.docker.compose.oneoff=False', '--format', '{{.Label `com.docker.compose.project`}}'
  $names | Sort-Object -Unique
}
function Test-Running([string]$Name) { [bool]@(Get-Answer 'ps', '-q', '--filter', "label=com.docker.compose.project=$Name") }

# The option for each file of the value of a label, which has commas between them. A comma can also be part of the name of the last one.
function Get-Option([string]$Option, [string]$Value) {
  $options = ''
  while ($Value) {
    $path = if (Test-Path -LiteralPath $Value -PathType Leaf) { $Value } else { $Value.Split(',')[0] }
    $Value = $Value.Substring($path.Length) -replace '^,'
    $options += " $Option $(Get-Quoted $path)"
    if (-not $path -or -not (Test-Path -LiteralPath $path -PathType Leaf)) { $script:missing += " $(Get-Quoted $path)" }
  }
  $options
}

function Copy-Kairos {
  if (-not $Project) {
    $script:Project = 'kairos'
    # After a restore, the volumes of the earlier one are still there: a copy of them would be valid, and of old data.
    if (-not (Test-Running 'kairos')) {
      foreach ($other in @(Get-Installed)) {
        if (Test-Running $other) { throw "kairos is not running, and $other is running. Say which one to copy, with -Project $other or -Project kairos." }
      }
    }
  }
  Assert-Name $Project
  $existing = @(Get-Answer 'volume', 'ls', '-q')
  foreach ($v in $volumes) {
    if ($existing -cnotcontains "${Project}_$v") { throw "the volume ${Project}_$v does not exist. Give the name of your project with -Project." }
  }

  # The Compose file and the .env that the installation runs with, not the ones of this folder: they can be of another version.
  $api = @(Get-Container $Project '-a', '--filter', 'label=com.docker.compose.service=memory-api')[0]
  if ($Compose) {
    $script:Compose = Get-Full $Compose
  } elseif ($api) {
    $script:Compose = Get-Label 'config_files' $api
    $script:env = Get-Label 'environment_file' $api
    if ($script:env -and -not (Test-Path -LiteralPath $script:env -PathType Leaf)) {
      throw "the .env of the installation is no longer in $($script:env). Put it next to your Compose file, and give that one with -Compose."
    }
  } else { throw "$Project has no containers: give its Compose file with -Compose." }
  if (-not (Test-Path -LiteralPath $Compose -PathType Leaf)) { throw "there is no Compose file in $Compose. Give the one of the installation with -Compose." }
  if (-not $script:env) { $script:env = Join-Path (Split-Path -Parent $Compose) '.env' }
  $images = @(Get-Answer ((Get-ComposeArgument) + @('config', '--images')))
  if ($api) {
    $script:image = "$(Get-Answer 'inspect', '--format', '{{.Config.Image}}', $api)"
    if ($images -cnotcontains $script:image) { throw "$Compose is of another version: the installation uses $($script:image). Give its own Compose file with -Compose." }
  } else {
    $script:image = "$($images -cmatch '[/-]api([:@]|$)' | Select-Object -First 1)"
    if (-not $script:image) { throw "$Compose is not a Compose file of Kairos." }
  }

  $before = @(Get-Container $Project)
  [array]::Reverse($before)
  foreach ($c in @(Get-User)) {
    if ($before -cnotcontains $c) { throw "another container uses these volumes: $(Get-Answer 'inspect', '--format', '{{.Name}}', $c). Wait until it ends, or stop it." }
  }

  if (-not $Folder) { $script:Folder = 'kairos-copy-' + (Get-Date -Format 'yyyyMMdd-HHmmss') }
  $script:Folder = Get-Full $Folder
  New-PrivateFolder $Folder
  $mark = Join-Path $Folder 'INVALID.txt'
  Write-Text $mark "This copy was not finished. Do not restore it.`n"
  $script:warning = "The copy in $Folder is NOT valid: it holds INVALID.txt. Delete it and repeat."
  $script:helper = "kairos-backup-$PID"
  # Before anything stops and before any secret is written: Docker can be on another machine, or not be allowed to write in this folder.
  $reason = ''; $seen = Join-Path $Folder 'seen'
  try {
    Invoke-Job none rw $seeJob
    if (-not (Test-Path -LiteralPath $seen)) { $script:result = 9; throw 'not here' }
    Invoke-Job ro rw $spaceJob '/volumes', '/copy'
  } catch {
    if ($script:result -eq 9) { $reason = "Docker does not see $Folder, or cannot write in it. Use a folder on a disk of the machine where Docker runs. " }
    foreach ($f in $seen, $mark) { [IO.File]::Delete($f) }
    [IO.Directory]::Delete($Folder)
    $script:warning = ''
    throw "${reason}Nothing was stopped and nothing was copied."
  }
  [IO.File]::Delete($seen)

  Copy-Item -LiteralPath $Compose -Destination (Join-Path $Folder 'compose.yaml')
  if (Test-Path -LiteralPath $script:env -PathType Leaf) { Copy-Item -LiteralPath $script:env -Destination (Join-Path $Folder '.env') }
  else { Write-Text (Join-Path $Folder '.env') ''; Write-Host "There is no .env next to ${Compose}: the copy has an empty one, with the default port and network." }
  $version = $script:image -creplace '@.*' -creplace '.*:([0-9][0-9.]*[0-9]).*', '$1'
  $date = [DateTime]::UtcNow.ToString("yyyy-MM-dd'T'HH:mm:ss'Z'", [Globalization.CultureInfo]::InvariantCulture)
  Write-Text (Join-Path $Folder 'kairos-copy.txt') "project=$Project`nversion=$version`nimage=$($script:image)`ndate=$date`n"

  if ($before) {
    Write-Host "Stopping $Project. If this window closes before the end, start it with: docker compose -p $Project start"
    $script:running = $before
    $arguments = (Get-ComposeArgument) + '--progress', 'quiet', 'stop'
    docker @arguments | Out-Host
    if ($LASTEXITCODE) { throw "$Project could not be stopped." }
  }
  if (@(Get-User)) { throw 'a container still uses the volumes.' }
  Invoke-Job ro rw $copyJob
  if (@(Get-User)) { throw 'a container started during the copy.' }
  Remove-Item -LiteralPath $mark
  $script:warning = ''
  Write-Host "The copy is valid: Kairos $version, in $Folder"
  Write-Host "It holds passwords and keys.$($script:privacy) Store it encrypted, on another machine, and never in a folder that syncs with the cloud."
  if (-not $before) { Write-Host "$Project was already stopped, and stays so." }
}

function Restore-Kairos {
  $script:Folder = Get-Full $Folder
  if (-not (Test-Path -LiteralPath $Folder -PathType Container)) { throw "there is no copy in '$Folder'." }
  if (Test-Path -LiteralPath (Join-Path $Folder 'INVALID.txt')) { throw "the copy in $Folder is not valid: it was not finished." }
  foreach ($f in 'SHA256SUMS', 'kairos-copy.txt') {
    if (-not (Test-Path -LiteralPath (Join-Path $Folder $f) -PathType Leaf)) { throw "$Folder is not a copy of this command: it has no $f." }
  }
  $about = [IO.File]::ReadAllText((Join-Path $Folder 'kairos-copy.txt'))
  $old = [regex]::Match($about, '(?m)^project=(.*)$').Groups[1].Value
  $script:image = [regex]::Match($about, '(?m)^image=(.*)$').Groups[1].Value
  Assert-Name $old
  if ($script:image -cnotmatch '^[a-z0-9][A-Za-z0-9./:@_-]*$') { throw 'kairos-copy.txt is damaged.' }
  if (-not $Project) { $script:Project = "${old}2" }
  Assert-Name $Project

  $existing = @(Get-Answer 'volume', 'ls', '-q')
  foreach ($v in $volumes) {
    if ($existing -ccontains "${Project}_$v") { throw "the volume ${Project}_$v already exists, and this command never writes in it. Choose another name with -Project." }
  }
  if (@(Get-Container $Project '-a')) { throw "there is already a project called $Project. Choose another name with -Project." }
  if (-not (Test-Image)) {
    if ($script:image.StartsWith('kairos-local/')) { throw "the image $($script:image) is missing. In the folder of that version of the ZIP, run: docker image load -i images.tar. $unchecked" }
    docker pull $script:image | Out-Host
    if ($LASTEXITCODE) { throw "Docker could not download the image $($script:image). $unchecked" }
  }
  $target = Get-Full $Project
  if (Test-Path -LiteralPath $target) { throw "$target already exists. Run the command from another folder, or choose another name with -Project." }

  $script:helper = "kairos-backup-$PID"
  Write-Host 'Checking the copy...'
  try { Invoke-Job none ro $verifyJob } catch {
    if ($script:result -eq 9) { throw 'the copy is damaged. Nothing was restored.' }
    throw "the check could not run. $unchecked"
  }
  try { Invoke-Job none ro $spaceJob '/copy', '/' } catch { throw 'nothing was restored.' }
  New-PrivateFolder $target
  $script:warning = "The restore did not end. Do not use the volumes ${Project}_* nor ${target}: repeat with another -Project."
  try { Invoke-Job rw ro $restoreJob } catch { throw 'the volumes could not be restored.' }
  foreach ($f in 'compose.yaml', '.env') { Copy-Item -LiteralPath (Join-Path $Folder $f) -Destination $target }
  $script:warning = ''

  $file = Get-Quoted (Join-Path $target 'compose.yaml')
  Write-Host ''
  Write-Host "Restored next to what you had, as the project $Project. It has not started. Its Compose file and its .env are in $target"
  Write-Host 'A text erased with erase-text after this copy was made is back: erase it again once it runs.'
  # Any other Kairos of this machine, whatever its name: the one that runs is the one to remove first and to go back to. One that was stopped can hold older data.
  # A `down` deletes the labels with its files, so the way back is written now.
  $back = @(); $older = @()
  foreach ($other in @(Get-Installed)) {
    $api = @(Get-Container $other '-a', '--filter', 'label=com.docker.compose.service=memory-api')[0]
    $itsFile = Get-Label 'config_files' $api
    $itsEnv = Get-Label 'environment_file' $api
    $script:missing = ''
    $files = (Get-Option '--env-file' $itsEnv) + (Get-Option '-f' $itsFile)
    $down = $files
    if (-not $itsFile) { $files += ' -f <its Compose file>' }
    if ($script:missing) { Write-Host "WARNING: files of $other that are no longer here, and that it needs to start again:$($script:missing)" -ForegroundColor Yellow }
    if ($script:missing -or -not $itsFile) { $down = '' }
    if (Test-Running $other) {
      Write-Host "$other is running. If it uses the same port or network, remove its containers first. Never add -v, which deletes the data:"
      $back += "  docker compose -p $other$files up -d"
    } else {
      Write-Host "$other is installed too, and stopped. If its network clashes, remove its containers. Never add -v, which deletes the data:"
      $older += "To go back to $other, which was stopped: its data can be older than the ones you restored:", "  docker compose -p $other$files up -d"
    }
    Write-Host "  docker compose -p $other$down down"
  }
  Write-Host 'To start what was restored (Compose warns that it did not create the volumes: it is expected):'
  Write-Host "  docker compose -p $Project -f $file up -d"
  if ($back -or $older) {
    Write-Host 'To go back, first remove the containers of what was restored:'
    Write-Host "  docker compose -p $Project -f $file down"
    if ($back) { Write-Host 'Then start what runs now:' }
    $back + $older | ForEach-Object { Write-Host $_ }
  }
}

if ($Action -notin 'copy', 'restore' -or ($Action -eq 'restore' -and (-not $Folder -or $Compose))) {
  Write-Host 'kairos-backup.ps1 copy [-Project kairos] [-Compose FILE] [FOLDER]'
  Write-Host 'kairos-backup.ps1 restore [-Project kairos2] FOLDER'
  exit 2
}
$encoding = [Console]::OutputEncoding
try {
  try { [Console]::OutputEncoding = New-Object Text.UTF8Encoding $false } catch { }  # Docker answers in UTF-8, also the paths with accents
  if ($Action -eq 'copy') { Copy-Kairos } else { Restore-Kairos }
  $interrupted = $false
} catch {
  $code = 1; $interrupted = $false
  Write-Host "ERROR: $($_.Exception.Message)" -ForegroundColor Red
} finally {
  # Whatever happens, also Ctrl-C: no container of this script stays, and what was running starts again.
  $ErrorActionPreference = 'Continue'
  try { [Console]::TreatControlCAsInput = $true } catch { }
  if ($script:helper -and @(docker ps -a -q --filter "name=^/$($script:helper)`$")) { docker rm -f $script:helper | Out-Null }
  if ($script:running) {
    $ids = $script:running
    foreach ($attempt in 1..5) {  # more than once: another Ctrl-C can still end the program `docker`
      docker start @ids | Out-Null
      if (-not $LASTEXITCODE) { break }
      Start-Sleep -Seconds 1
    }
    if ($LASTEXITCODE) {
      $code = 1
      Write-Host "ERROR: $Project did not start again. Run: docker compose -p $Project start" -ForegroundColor Red
    } else { Write-Host "$Project is starting again. The portal can take one or two minutes." }
  }
  if ($script:warning) { Write-Host $script:warning -ForegroundColor Red }
  try { [Console]::TreatControlCAsInput = $false } catch { }
  try { [Console]::OutputEncoding = $encoding } catch { }
  if ($interrupted) {
    # After a Ctrl-C PowerShell does not reach the last line, and `-File` would end with 0. In a session of the user, its window stays open.
    $global:LASTEXITCODE = 130
    if ([Environment]::GetCommandLineArgs() -match '^[-/]f(i|il|ile)?$') { [Environment]::Exit(130) }
  }
}
exit $code
