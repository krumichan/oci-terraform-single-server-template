#!/usr/bin/env bash
set -euo pipefail

readonly root=/opt/translacat/production
readonly project=translacat-production
readonly compatible_releases="$root/compatible-core-releases"
export PATH=/usr/sbin:/usr/bin:/sbin:/bin

operation=${1:-}
case "$operation" in
  status|rollback) [[ $# -eq 1 ]] || exit 64 ;;
  prepare|deploy) [[ $# -eq 2 && "$2" =~ ^[0-9a-f]{40}$ ]] || exit 64 ;;
  *) exit 64 ;;
esac

read_ref() {
  local value
  if [[ -f "$1" ]]; then
    value=$(<"$1")
    [[ "$value" =~ ^[0-9a-f]{40}$ ]] || return 65
    printf '%s\n' "$value"
  fi
}

# The workflow can request a root-owned release by SHA. It cannot upload runtime configuration.
compose() {
  local release=$1
  shift
  docker compose --project-name "$project" --project-directory "$root" \
    --env-file "$root/runtime.env" -f "$root/releases/$release/compose.yaml" "$@"
}

check_release() {
  local release=$1 images image
  [[ -s "$root/runtime.env" ]] || { echo 'Missing production runtime.env' >&2; return 66; }
  [[ -s "$root/releases/$release/compose.yaml" ]] || { echo 'Missing release Compose bundle' >&2; return 66; }

  compose "$release" config --quiet
  images=$(compose "$release" config --images)
  [[ -n "$images" ]] || { echo 'No release images' >&2; return 65; }
  while IFS= read -r image; do
    [[ "$image" =~ @sha256:[0-9a-f]{64}$ ]] || { echo 'Every release image must use a digest' >&2; return 65; }
  done <<< "$images"
}

# 分離済みデータへアクセスできる Core の SHA だけを許可する。
# 一覧がない初回構築では既存のデプロイ手順を維持する。
check_activation_allowed() {
  local release=$1
  if [[ ! -e "$compatible_releases" && ! -L "$compatible_releases" ]]; then
    return 0
  fi

  if [[ ! -f "$compatible_releases" ]] || ! grep -Fxq -- "$release" "$compatible_releases"; then
    echo 'Core release is not approved for the active split services' >&2
    return 65
  fi
}

activate() {
  local release=$1
  # 復旧で戻すリリースにも同じ条件を適用し、互換性のない Core に書き込ませない。
  check_activation_allowed "$release" || return

  # Check container health first, then verify service and session responses through the actual ingress.
  compose "$release" up -d --remove-orphans --no-build --pull never --wait --wait-timeout 150 || return
  "$root/verify-ingress" "$release"
}

write_ref() {
  local file=$1 value=$2 temp
  temp=$(mktemp "$root/.release-ref.XXXXXX")
  printf '%s\n' "$value" > "$temp"
  mv -f -- "$temp" "$root/$file"
}

if [[ "$operation" == status ]]; then
  printf 'architecture=%s\n' "$(uname -m)"
  awk '/MemTotal:/ {print "memory_kib=" $2}' /proc/meminfo
  df -Pk "$root" | awk 'NR == 2 {print "disk_available_kib=" $4}'
  docker info --format 'docker_version={{.ServerVersion}}'
  docker compose version
  for file in runtime.env verify-ingress; do
    if [[ -s "$root/$file" ]]; then
      printf '%s=present\n' "$file"
    else
      printf '%s=missing\n' "$file"
    fi
  done
  current=$(read_ref "$root/current")
  printf 'active_release=%s\n' "${current:-none}"
  if [[ -e "$compatible_releases" || -L "$compatible_releases" ]]; then
    echo 'split_release_guard=enabled'
  fi
  if [[ -x "$root/verify-split-ingress" ]]; then
    "$root/verify-split-ingress"
  fi
  exit 0
fi

# Serialize operations against the same Compose project and active-release record.
exec 9>"$root/release.lock"
flock -x 9
current=$(read_ref "$root/current")

if [[ "$operation" == prepare ]]; then
  check_release "$2"
  compose "$2" pull
  printf '%s\n' "$2" > "$root/releases/$2/prepared"
  exit 0
fi

[[ -x "$root/verify-ingress" ]] || { echo 'Missing executable production ingress probe' >&2; exit 66; }
if [[ "$operation" == rollback ]]; then
  release=$(read_ref "$root/previous")
  [[ -n "$release" ]] || { echo 'No previous Tokyo release' >&2; exit 66; }
else
  release=$2
fi
check_activation_allowed "$release"
check_release "$release"
[[ -s "$root/releases/$release/prepared" ]] || { echo 'Release images were not prepared' >&2; exit 66; }
if [[ -z "$current" ]]; then
  # The first Tokyo deployment has an external writer and ingress until the migration takes ownership.
  [[ -x "$root/verify-writer-handoff" ]] || { echo 'Missing migration writer handoff verification' >&2; exit 66; }
  "$root/verify-writer-handoff" "$release"
fi

if ! activate "$release"; then
  if [[ -n "$current" ]]; then
    activate "$current" || { echo 'Previous Tokyo release failed health checks' >&2; exit 70; }
  else
    compose "$release" stop || { echo 'Unable to stop failed first release' >&2; exit 70; }
  fi
  echo 'Requested release failed health checks' >&2
  exit 69
fi

if [[ -n "$current" && "$current" != "$release" ]]; then
  write_ref previous "$current"
fi
write_ref current "$release"
printf 'active_release=%s\n' "$release"
