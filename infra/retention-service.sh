#!/usr/bin/env bash
# Install an independent user-level systemd timer without requiring root.
set -euo pipefail
cd "$(dirname "$0")/.."
root=$(pwd -P)
# systemd unit quoting supports normal paths including spaces. Reject control
# characters and syntax-sensitive path components rather than misconfigure it.
if [[ "$root" == *$'\n'* || "$root" == *$'\r'* || "$root" == *'"'* || "$root" == *'\'* || "$root" == *'%'* || "$root" == *'$'* ]]; then
  echo 'Use an ordinary project directory without systemd-sensitive characters.' >&2
  exit 1
fi
unitdir="${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user"
service() {
  cat <<EOF
[Unit]
Description=MozhiPin AI private data retention sweep
[Service]
Type=oneshot
WorkingDirectory="$root"
Environment="PYTHONPATH=$root/backend"
ExecStart="$root/.venv/bin/python" -m app.retention --once
UMask=0077
EOF
}
timer() {
  cat <<'EOF'
[Unit]
Description=Run MozhiPin AI retention independently of the API
[Timer]
OnCalendar=*:0/15
Persistent=true
Unit=mozhipin-retention.service
[Install]
WantedBy=timers.target
EOF
}
case "${1:-status}" in
  print) service; printf '\n--- timer ---\n'; timer ;;
  install)
    test -x .venv/bin/python || { echo 'Create .venv and migrate the database first.' >&2; exit 1; }
    mkdir -p "$unitdir"
    service > "$unitdir/mozhipin-retention.service"
    timer > "$unitdir/mozhipin-retention.timer"
    systemctl --user daemon-reload
    systemctl --user enable --now mozhipin-retention.timer
    systemctl --user start mozhipin-retention.service
    ;;
  status) systemctl --user status mozhipin-retention.timer --no-pager ;;
  remove)
    systemctl --user disable --now mozhipin-retention.timer
    systemctl --user stop mozhipin-retention.service
    rm -f "$unitdir/mozhipin-retention.timer" "$unitdir/mozhipin-retention.service"
    systemctl --user daemon-reload
    ;;
  *) echo 'Usage: bash infra/retention-service.sh {install|status|remove|print}' >&2; exit 2 ;;
esac
