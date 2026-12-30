#!/usr/bin/env bash
# Starts the MATLAB Network License Manager with the license file from AWS Secrets Manager.
# Runs on the license server: start.sh <secret> <region>
set -euo pipefail

FOLDER=/opt/sptcloud/licenses
IMAGE=ghcr.io/mathworks-ref-arch/container-images/network-license-manager:latest
mkdir -p "$FOLDER"
umask 077

aws secretsmanager get-secret-value --secret-id "$1" --region "$2" \
  --query SecretString --output text > "$FOLDER/original.lic"

# Fixed ports, because the security group opens only these two. "this_host" stands for the name of
# this machine, which AWS chooses. Keys and Host ID stay as they are.
tr -d '\r' < "$FOLDER/original.lic" | sed -E \
  -e 's/^SERVER[[:space:]]+[^[:space:]]+[[:space:]]+([^[:space:]]+).*/SERVER this_host \1 27000/' \
  -e 's|^(DAEMON\|VENDOR)[[:space:]]+MLM.*|DAEMON MLM /nlm/etc/glnxa64/MLM options=/opt/mlm.opt port=27001|' \
  > "$FOLDER/license.dat"
rm "$FOLDER/original.lic"
grep -q '^SERVER ' "$FOLDER/license.dat" && grep -q '^DAEMON MLM ' "$FOLDER/license.dat" || {
  echo "This is not a license file for a network license manager: it needs SERVER and DAEMON lines." >&2
  exit 1
}
chmod 755 "$FOLDER" && chmod 644 "$FOLDER/license.dat"  # the program runs as its own user

docker rm -f license-manager > /dev/null 2>&1 || true
docker run -d --name license-manager --network host --init --restart unless-stopped \
  -v "$FOLDER:/usr/local/MATLAB/licenses:ro" "$IMAGE" > /dev/null
sleep 15
docker exec license-manager /nlm/etc/glnxa64/lmutil lmstat -a -c 27000@localhost | tail -n 40
