#!/usr/bin/env bash
set -euo pipefail

# The deploy key may invoke only one of these release operations.
case "${SSH_ORIGINAL_COMMAND:-}" in
  status|rollback)
    exec sudo -n /usr/local/sbin/translacat-tokyo-release "$SSH_ORIGINAL_COMMAND"
    ;;
  prepare\ *|deploy\ *)
    read -r operation release extra <<< "$SSH_ORIGINAL_COMMAND"
    if [[ ! "$release" =~ ^[0-9a-f]{40}$ || -n "$extra" ]]; then
      exit 64
    fi
    exec sudo -n /usr/local/sbin/translacat-tokyo-release "$operation" "$release"
    ;;
  *)
    exit 64
    ;;
esac
