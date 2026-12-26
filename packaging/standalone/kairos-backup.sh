#!/bin/sh
# Copy the Kairos quick package, or restore a copy next to it. For Linux and macOS; on Windows use kairos-backup.ps1. It needs only Docker.
#
#   sh kairos-backup.sh copy [--project kairos] [--compose FILE] [FOLDER]
#   sh kairos-backup.sh restore [--project kairos2] FOLDER
#
# Guide: https://github.com/daycry/kairos/blob/main/docs/operations-backup.md#copy-the-quick-package
set -eu
umask 077
unset CDPATH  # with it, `cd` can go to another folder and write its name
volumes='memory-postgres-data db-password api-dsn settings provider identity'

# These five jobs run in a container without a network, from the API image that the installation already has. kairos-backup.ps1 holds the same text:
# neither quotes nor backslashes, because Windows PowerShell 5.1 does not pass them whole to a program.
# The hash of each volume is read from the volume, and the file is checked against it. Blocks of 1 MB: with those of tar, 10 kB, Docker Desktop writes to the disk of Windows fourteen times slower.
see_job='set -eu
[ -f /copy/INVALID.txt ] && touch /copy/seen || exit 9'
space_job='set -eu
need=$(du -sk --apparent-size $1 | cut -f1)
need=$((need + need / 10 + 65536))
free=$(df -k --output=avail $2 | tail -1)
[ $free -ge $need ] || { echo Not enough space: $((need / 1024)) MB needed, $((free / 1024)) MB free; exit 1; }'
copy_job='set -eu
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
chown --reference=. .env * || true'
verify_job='set -eu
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
[ $unread = 0 ]'
restore_job='set -eu
for v in $V; do [ $(ls -A /volumes/$v | wc -l) = 0 ] || { echo Not empty, left as it was: $v; exit 1; }; done
for v in $V; do
  tar -C /volumes/$v --numeric-owner -b 2048 -xpf /copy/$v.tar
  tar -C /volumes/$v --numeric-owner -b 2048 -df /copy/$v.tar
  echo Restored and compared: $v
done'

project='' compose='' env='' folder='' image='' helper='' running='' warning='' privacy=' Only your user can open its folder.'
unchecked='The copy was not checked: do not delete it. Nothing was restored.'

say() { printf '%s\n' "$*"; }  # not echo: that of some shells reads the backslashes of a path
die() { say "ERROR: $*" >&2; exit 1; }
usage() { sed -n '4,5s/^# *//p' "$0" >&2; exit 2; }

# Whatever happens, also Ctrl-C: no container of this script stays, and what was running starts again.
finish() {
  code=$?
  trap - EXIT
  trap '' INT TERM HUP
  [ -z "$helper" ] || docker rm -f "$helper" >/dev/null 2>&1 || :
  if [ -n "$running" ]; then
    # More than once: another Ctrl-C can still end the program `docker`.
    started=''
    for attempt in 1 2 3 4 5; do
      if docker start $running >/dev/null; then started=1; break; fi
      sleep 1
    done
    if [ -n "$started" ]; then
      say "$project is starting again. The portal can take one or two minutes."
    else
      code=1
      say "ERROR: $project did not start again. Run: docker compose -p $project start" >&2
    fi
  fi
  [ -z "$warning" ] || say "$warning" >&2
  exit "$code"
}
trap finish EXIT
trap 'exit 130' INT
trap 'exit 143' TERM HUP

valid_name() { case $1 in '' | [!a-z0-9]* | *[!a-z0-9_-]*) die "'$1' is not a project name: use lower-case letters, digits, - and _." ;; esac; }
has_line() { printf '%s\n' "$1" | grep -qxF -- "$2"; }
label() { docker inspect --format "{{index .Config.Labels \`com.docker.compose.project.$1\`}}" "$2"; }
of_project() { docker ps -q "$@" --filter "label=com.docker.compose.project=$project" --filter label=com.docker.compose.oneoff=False; }

dc() {
  if [ -f "$env" ]; then docker compose -p "$project" --env-file "$env" -f "$compose" "$@"; else docker compose -p "$project" -f "$compose" "$@"; fi
}

# The running containers, of this project or not, that have one of the six volumes.
users() {
  set --
  for v in $volumes; do set -- "$@" --filter "volume=${project}_$v"; done
  docker ps -q "$@"
}

# job <ro or rw volumes, or none> <ro or rw folder> <script> [argument...]
job() {
  mode=$1 access=$2 script=$3
  shift 3
  mounts=''
  if [ "$mode" != none ]; then for v in $volumes; do mounts="$mounts -v ${project}_$v:/volumes/$v:$mode"; done; fi
  docker run --rm --init --name "$helper" --network none --user 0 --security-opt label=disable --entrypoint sh -e "V=$volumes" $mounts \
    -v "$folder:/copy:$access" "$image" -c "$script" sh "$@"
}

# A path between single quotes, for a command that is pasted: the shell changes nothing inside.
quote() { printf "'%s'" "$(printf '%s\n' "$1" | sed "s/'/'\\\\''/g")"; }

# The full path. Never an empty one: with a folder that was deleted, `pwd` of some shells writes nothing and ends well, and the files would go to the root.
full() {
  path=$(cd -- "$1" && pwd -P) || path=''
  [ -n "$path" ] || die "the folder '$1' is no longer there. Go into another folder, and repeat."
  printf '%s\n' "$path"
}

private_folder() {
  mkdir -m 700 "$1" || die "cannot create $1. It must be a new folder, inside one that exists."
  case $(ls -ld "$1") in drwx------*) ;; *) privacy=''; say "WARNING: this disk has no permissions: whoever can read it can read the passwords in $1." >&2 ;; esac
}

# The names of the projects of this machine that are a Kairos, running or not.
installed() { docker ps -a --filter label=com.docker.compose.service=memory-api --filter label=com.docker.compose.oneoff=False --format '{{.Label `com.docker.compose.project`}}' | sort -u; }
is_running() { [ -n "$(docker ps -q --filter "label=com.docker.compose.project=$1")" ]; }

# <option> <value of a label>: the option for each file of the value, which has commas between them. A comma can also be part of the name of the last one.
options() {
  rest=$2
  while [ -n "$rest" ]; do
    if [ -f "$rest" ]; then path=$rest; else path=${rest%%,*}; fi
    rest=${rest#"$path"}
    rest=${rest#,}
    files="$files $1 $(quote "$path")"
    [ -f "$path" ] || missing="$missing $(quote "$path")"
  done
}

copy() {
  if [ -z "$project" ]; then
    project=kairos
    # After a restore, the volumes of the earlier one are still there: a copy of them would be valid, and of old data.
    is_running kairos || for other in $(installed); do
      ! is_running "$other" || die "kairos is not running, and $other is running. Say which one to copy, with --project $other or --project kairos."
    done
  fi
  valid_name "$project"
  existing=$(docker volume ls -q) || die 'Docker does not answer.'
  for v in $volumes; do
    has_line "$existing" "${project}_$v" || die "the volume ${project}_$v does not exist. Give the name of your project with --project."
  done

  # The Compose file and the .env that the installation runs with, not the ones of this folder: they can be of another version.
  api=$(of_project -a --filter label=com.docker.compose.service=memory-api | head -1)
  if [ -n "$compose" ]; then
    env=$(dirname "$compose")/.env
  elif [ -n "$api" ]; then
    compose=$(label config_files "$api")
    env=$(label environment_file "$api")
    [ -z "$env" ] || [ -f "$env" ] || die "the .env of the installation is no longer in $env. Put it next to your Compose file, and give that one with --compose."
    [ -n "$env" ] || env=$(dirname "$compose")/.env
  else
    die "$project has no containers: give its Compose file with --compose."
  fi
  [ -f "$compose" ] || die "there is no Compose file in $compose. Give the one of the installation with --compose."
  images=$(dc config --images) || die "Compose cannot read $compose."
  if [ -n "$api" ]; then
    image=$(docker inspect --format '{{.Config.Image}}' "$api")
    has_line "$images" "$image" || die "$compose is of another version: the installation uses $image. Give its own Compose file with --compose."
  else
    image=$(printf '%s\n' "$images" | grep -E '[/-]api([:@]|$)' | head -1)
    [ -n "$image" ] || die "$compose is not a Compose file of Kairos."
  fi

  before=''
  for c in $(of_project); do before="$c $before"; done
  for c in $(users); do
    case " $before" in *" $c "*) ;; *) die "another container uses these volumes: $(docker inspect --format '{{.Name}}' "$c"). Wait until it ends, or stop it." ;; esac
  done

  folder=${folder:-kairos-copy-$(date +%Y%m%d-%H%M%S)}
  private_folder "$folder"
  folder=$(full "$folder")
  say 'This copy was not finished. Do not restore it.' > "$folder/INVALID.txt"
  warning="The copy in $folder is NOT valid: it holds INVALID.txt. Delete it and repeat."
  helper=kairos-backup-$$
  # Before anything stops and before any secret is written: Docker can be on another machine, or not be allowed to write in this folder.
  reason=''
  code=0
  job none rw "$see_job" || code=$?
  if [ $code = 9 ] || { [ $code = 0 ] && [ ! -f "$folder/seen" ]; }; then
    reason="Docker does not see $folder, or cannot write in it. Use a folder on a disk of the machine where Docker runs. "
  elif [ $code = 0 ]; then
    job ro rw "$space_job" /volumes /copy || code=1
  fi
  rm -f "$folder/seen"
  if [ $code != 0 ] || [ -n "$reason" ]; then
    rm "$folder/INVALID.txt"
    rmdir "$folder"
    warning=''
    die "${reason}Nothing was stopped and nothing was copied."
  fi

  cp "$compose" "$folder/compose.yaml"
  if [ -f "$env" ]; then cp "$env" "$folder/.env"; else : > "$folder/.env"; say "There is no .env next to $compose: the copy has an empty one, with the default port and network."; fi
  version=$(printf '%s\n' "$image" | sed 's/@.*//; s/.*:\([0-9][0-9.]*[0-9]\).*/\1/')
  printf 'project=%s\nversion=%s\nimage=%s\ndate=%s\n' "$project" "$version" "$image" "$(date -u +%Y-%m-%dT%H:%M:%SZ)" > "$folder/kairos-copy.txt"

  if [ -n "$before" ]; then
    say "Stopping $project. If this window closes before the end, start it with: docker compose -p $project start"
    running=$before
    dc --progress quiet stop || die "$project could not be stopped."
  fi
  left=$(users) || die 'Docker does not answer.'
  [ -z "$left" ] || die 'a container still uses the volumes.'
  job ro rw "$copy_job" || die 'the volumes could not be copied.'
  left=$(users) || die 'Docker does not answer.'
  [ -z "$left" ] || die 'a container started during the copy.'
  rm "$folder/INVALID.txt"
  warning=''
  say "The copy is valid: Kairos $version, in $folder"
  say "It holds passwords and keys.$privacy Store it encrypted, on another machine, and never in a folder that syncs with the cloud."
  [ -n "$running" ] || say "$project was already stopped, and stays so."
}

restore() {
  [ -d "$folder" ] || die "there is no copy in '$folder'."
  folder=$(full "$folder")
  [ ! -e "$folder/INVALID.txt" ] || die "the copy in $folder is not valid: it was not finished."
  for f in SHA256SUMS kairos-copy.txt; do [ -f "$folder/$f" ] || die "$folder is not a copy of this command: it has no $f."; done
  old=$(sed -n 's/^project=//p' "$folder/kairos-copy.txt")
  image=$(sed -n 's/^image=//p' "$folder/kairos-copy.txt")
  valid_name "$old"
  case $image in '' | [!a-z0-9]* | *[!A-Za-z0-9./:@_-]*) die 'kairos-copy.txt is damaged.' ;; esac
  project=${project:-${old}2}
  valid_name "$project"

  existing=$(docker volume ls -q) || die 'Docker does not answer.'
  for v in $volumes; do
    ! has_line "$existing" "${project}_$v" || die "the volume ${project}_$v already exists, and this command never writes in it. Choose another name with --project."
  done
  [ -z "$(of_project -a)" ] || die "there is already a project called $project. Choose another name with --project."
  if ! docker image inspect "$image" >/dev/null 2>&1; then
    case $image in kairos-local/*) die "the image $image is missing. In the folder of that version of the ZIP, run: docker image load -i images.tar. $unchecked" ;; esac
    docker pull "$image" || die "Docker could not download the image $image. $unchecked"
  fi
  target=$(full .)
  target=$target/$project
  [ ! -e "$target" ] || die "$target already exists. Run the command from another folder, or choose another name with --project."

  helper=kairos-backup-$$
  say 'Checking the copy...'
  code=0
  job none ro "$verify_job" || code=$?
  case $code in 0) ;; 9) die 'the copy is damaged. Nothing was restored.' ;; *) die "the check could not run. $unchecked" ;; esac
  job none ro "$space_job" /copy / || die 'nothing was restored.'
  private_folder "$target"
  warning="The restore did not end. Do not use the volumes ${project}_* nor $target: repeat with another --project."
  job rw ro "$restore_job" || die 'the volumes could not be restored.'
  cp "$folder/compose.yaml" "$folder/.env" "$target/"
  warning=''

  say ''
  say "Restored next to what you had, as the project $project. It has not started. Its Compose file and its .env are in $target"
  say 'A text erased with erase-text after this copy was made is back: erase it again once it runs.'
  # Any other Kairos of this machine, whatever its name: the one that runs is the one to remove first and to go back to. One that was stopped can hold older data.
  # A `down` deletes the labels with its files, so the way back is written now.
  back='' older=''
  for other in $(installed); do
    api=$(docker ps -a -q --filter "label=com.docker.compose.project=$other" --filter label=com.docker.compose.service=memory-api | head -1)
    file=$(label config_files "$api")
    env=$(label environment_file "$api")
    files='' missing=''
    options --env-file "$env"
    options -f "$file"
    [ -n "$file" ] || files="$files -f <its Compose file>"
    down=$files
    if [ -n "$missing" ]; then say "WARNING: files of $other that are no longer here, and that it needs to start again:$missing"; fi
    if [ -n "$missing" ] || [ -z "$file" ]; then down=''; fi
    if is_running "$other"; then
      say "$other is running. If it uses the same port or network, remove its containers first. Never add -v, which deletes the data:"
      back="$back
  docker compose -p $other$files up -d"
    else
      say "$other is installed too, and stopped. If its network clashes, remove its containers. Never add -v, which deletes the data:"
      older="$older
To go back to $other, which was stopped: its data can be older than the ones you restored:
  docker compose -p $other$files up -d"
    fi
    say "  docker compose -p $other$down down"
  done
  say 'To start what was restored (Compose warns that it did not create the volumes: it is expected):'
  say "  docker compose -p $project -f $(quote "$target/compose.yaml") up -d"
  if [ -n "$back$older" ]; then
    say 'To go back, first remove the containers of what was restored:'
    say "  docker compose -p $project -f $(quote "$target/compose.yaml") down"
    [ -z "$back" ] || say "Then start what runs now:$back"
    [ -z "$older" ] || say "${older#?}"
  fi
}

[ $# -gt 0 ] || usage
action=$1
shift
while [ $# -gt 0 ]; do
  case $1 in
    --project | --compose) [ $# -gt 1 ] || usage; if [ "$1" = --project ]; then project=$2; else compose=$2; fi; shift 2 ;;
    -*) usage ;;
    *) [ -z "$folder" ] || usage; folder=$1; shift ;;
  esac
done
case $action in
  copy) copy ;;
  restore) [ -n "$folder" ] && [ -z "$compose" ] || usage; restore ;;
  *) usage ;;
esac
