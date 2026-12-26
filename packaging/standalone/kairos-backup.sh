#!/bin/sh
# Copy the Kairos quick package, or restore a copy next to it. For Linux and macOS; on Windows use kairos-backup.ps1. It needs only Docker.
#
#   sh kairos-backup.sh copy [--project kairos] [--compose FILE] [FOLDER]
#   sh kairos-backup.sh restore [--project kairos2] FOLDER
#
# Guide: https://github.com/daycry/kairos/blob/main/docs/operations-backup.md#copy-the-quick-package
set -eu
umask 077
volumes='memory-postgres-data db-password api-dsn settings provider identity'

# These four jobs run in a container without a network, from the API image that the installation already has. kairos-backup.ps1 holds the same text:
# neither quotes nor backslashes, because Windows PowerShell 5.1 does not pass them whole to a program.
# The hash of each volume is read from the volume, and the file is checked against it. Blocks of 1 MB: with those of tar, 10 kB, Docker Desktop writes to the disk of Windows fourteen times slower.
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
names() { echo compose.yaml .env kairos-copy.txt; for v in $V; do echo $v.tar; done; }
for f in $(names); do cut -c67- SHA256SUMS | grep -qxF $f || { echo SHA256SUMS does not list $f; exit 1; }; done
sha256sum -c --strict --quiet SHA256SUMS'
restore_job='set -eu
for v in $V; do [ $(ls -A /volumes/$v | wc -l) = 0 ] || { echo Not empty, left as it was: $v; exit 1; }; done
for v in $V; do
  tar -C /volumes/$v --numeric-owner -b 2048 -xpf /copy/$v.tar
  tar -C /volumes/$v --numeric-owner -b 2048 -df /copy/$v.tar
  echo Restored and compared: $v
done'

project='' compose='' env='' folder='' image='' helper='' running='' warning='' privacy=' Only your user can open its folder.'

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

private_folder() {
  mkdir -m 700 "$1" || die "cannot create $1. It must be a new folder, inside one that exists."
  case $(ls -ld "$1") in drwx------*) ;; *) privacy=''; say "WARNING: this disk has no permissions: whoever can read it can read the passwords in $1." >&2 ;; esac
}

copy() {
  project=${project:-kairos}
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
  folder=$(cd "$folder" && pwd -P)
  helper=kairos-backup-$$
  job ro rw "$space_job" /volumes /copy || { rmdir "$folder"; die 'nothing was stopped and nothing was copied.'; }

  say 'This copy was not finished. Do not restore it.' > "$folder/INVALID.txt"
  warning="The copy in $folder is NOT valid: it holds INVALID.txt. Delete it and repeat."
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
  folder=$(cd "$folder" && pwd -P)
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
  case $image in
    kairos-local/*) [ -n "$(docker image ls -q "$image")" ] || die "the image $image is missing. In the folder of that version of the ZIP, run: docker image load -i images.tar" ;;
  esac
  target=$(pwd -P)/$project
  [ ! -e "$target" ] || die "$target already exists. Run the command from another folder, or choose another name with --project."

  helper=kairos-backup-$$
  say 'Checking the copy...'
  job none ro "$verify_job" || die 'the copy is damaged. Nothing was restored.'
  job none ro "$space_job" /copy / || die 'nothing was restored.'
  private_folder "$target"
  warning="The restore did not end. Do not use the volumes ${project}_* nor $target: repeat with another --project."
  job rw ro "$restore_job" || die 'the volumes could not be restored.'
  cp "$folder/compose.yaml" "$folder/.env" "$target/"
  warning=''

  say ''
  say "Restored next to what you had, as the project $project. It has not started. Its Compose file and its .env are in $target"
  installed=''
  api=$(docker ps -a -q --filter "label=com.docker.compose.project=$old" --filter label=com.docker.compose.service=memory-api | head -1)
  if [ -n "$api" ]; then
    installed=$(label config_files "$api")
    if [ -f "$installed" ]; then installed=" -f \"$installed\""; else installed=''; fi
    say "$old is still installed, with the same port and network. Remove its containers first. Never add -v, which deletes the data:"
    say "  docker compose -p $old$installed down"
  fi
  say 'To start what was restored (Compose warns that it did not create the volumes: it is expected):'
  say "  docker compose -p $project -f \"$target/compose.yaml\" up -d"
  if [ "$old" != "$project" ]; then
    say "To go back to $old:"
    say "  docker compose -p $project -f \"$target/compose.yaml\" down"
    say "  docker compose -p $old${installed:- -f <its Compose file>} up -d"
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
