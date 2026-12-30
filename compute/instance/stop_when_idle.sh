#!/usr/bin/env bash
# Stops the compute instance after 30 minutes without a task. A timer runs this every 5 minutes.
set -euo pipefail

LIMIT=$((30 * 60))
STAMP=/run/sptcloud-last-task   # /run is empty after each start

# "sptcloud-job-..." marks the programs that the backend starts, see backend/workflow/jobs.py.
if [ ! -e "$STAMP" ] || pgrep -f 'sptcloud-job-' > /dev/null \
  || systemctl is-active --quiet sptcloud-workspace.service; then
  touch "$STAMP"
elif [ $(($(date +%s) - $(stat -c %Y "$STAMP"))) -ge "$LIMIT" ]; then
  echo "No task for 30 minutes: stopping the instance."
  shutdown -h now
fi
