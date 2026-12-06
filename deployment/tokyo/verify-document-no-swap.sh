#!/usr/bin/env bash
set -euo pipefail

# 各ドキュメントコンテナの swap を無効にする。稼働中の対象だけを検査する。
for container in translacat-production-document translacat-document-public; do
  if ! pid=$(docker inspect --format '{{.State.Pid}}' "$container" 2>/dev/null); then
    continue
  fi
  if [[ $pid == 0 || ! -r /proc/$pid/cgroup ]]; then
    continue
  fi

  # systemd が割り当てた現在の cgroup を使い、Docker による再作成にも追従する。
  group=$(awk -F: '$1 == "0" {print $3}' "/proc/$pid/cgroup")
  if [[ ! $group =~ ^/system\.slice/docker-[0-9a-f]{64}\.scope$ ]]; then
    echo 'Unexpected document cgroup' >&2
    exit 65
  fi
  limit="/sys/fs/cgroup$group/memory.swap.max"
  if [[ $(<"$limit") != 0 ]]; then
    printf '0\n' > "$limit"
  fi
done
