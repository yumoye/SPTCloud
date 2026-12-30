#!/usr/bin/env bash
# Prepares the compute instance, which AWS Systems Manager sends its commands to.
# Runs as root at the first start, and does nothing twice, so it can be repeated after a failure:
#
#   setup.sh <bucket> <folder of this repository> <MATLAB release> <log group> <region>
#
# scripts/aws/create_ami.sh turns the finished instance into a machine image (AMI).
set -euo pipefail

BUCKET=$1 SOURCE=$2 MATLAB_RELEASE=$3 LOG_GROUP=$4 REGION=$5
BASE=/opt/sptcloud
ROOT=$BASE/workspace
CODE=$BASE/SPTnet
MATLAB=$BASE/MATLAB
LOGS=/var/log/sptnet/runs
PYTHON=/opt/pytorch/bin/python
export DEBIAN_FRONTEND=noninteractive HOME=/root
. "$SOURCE/compute/versions.env"
. "$SOURCE/sptnet.env"  # SPTNET_REPOSITORY, from deploy.sh

mkdir -p "$ROOT"/{trainingdata,testingdata,train/trainedmodel,train/videos,parameters} "$LOGS"
rm -f "$BASE/ready"

echo "== System packages"
# Ubuntu installs its own updates after the first start and holds the lock meanwhile.
apt() { apt-get -o DPkg::Lock::Timeout=900 -y "$@"; }
apt update
apt install ffmpeg git git-lfs curl wget
wget -qO /tmp/matlab-deps.txt "https://raw.githubusercontent.com/mathworks-ref-arch/container-images/main/matlab-deps/${MATLAB_RELEASE,,}/ubuntu22.04/base-dependencies.txt"
mapfile -t packages < /tmp/matlab-deps.txt
apt install --no-install-recommends "${packages[@]}"

echo "== SPTnet"
if [ ! -d "$CODE/.git" ]; then git clone "$SPTNET_REPOSITORY" "$CODE"; fi
git -C "$CODE" checkout -q "$SPTNET_REVISION"
git -C "$CODE" lfs install --local
git -C "$CODE" lfs pull
"$PYTHON" -m pip install -q "numpy<2.3" h5py matplotlib positional-encodings scipy tifffile tqdm "boto3>=1.40"

echo "== Example data and models"
# First the files that are in S3 already, so that an example never replaces one of them.
"$PYTHON" "$SOURCE/compute/workspace.py" --bucket "$BUCKET" --root "$ROOT"
bash "$SOURCE/compute/instance/copy_examples.sh" "$CODE" "$ROOT"

echo "== MATLAB $MATLAB_RELEASE"
if [ ! -x "$MATLAB/bin/matlab" ]; then
  wget -qO /tmp/mpm https://www.mathworks.com/mpm/glnxa64/mpm
  chmod +x /tmp/mpm
  /tmp/mpm install --release="$MATLAB_RELEASE" --destination="$MATLAB" \
    --products MATLAB Statistics_and_Machine_Learning_Toolbox
fi

echo "== Data exchange with S3, and automatic stop"
install -m 644 "$SOURCE/compute/workspace.py" "$BASE/workspace.py"
install -m 755 "$SOURCE/compute/instance/stop_when_idle.sh" "$BASE/stop_when_idle.sh"
cat > /etc/systemd/system/sptcloud-workspace.service <<UNIT
[Unit]
Description=SPTCloud: exchange data with Amazon S3
After=network-online.target
[Service]
Type=oneshot
ExecStart=$PYTHON $BASE/workspace.py --bucket $BUCKET --root $ROOT --logs $LOGS
UNIT
cat > /etc/systemd/system/sptcloud-workspace.timer <<UNIT
[Timer]
OnBootSec=30
OnUnitInactiveSec=60
[Install]
WantedBy=timers.target
UNIT
cat > /etc/systemd/system/sptcloud-idle.service <<UNIT
[Unit]
Description=SPTCloud: stop the instance when no task runs
[Service]
Type=oneshot
ExecStart=$BASE/stop_when_idle.sh
UNIT
cat > /etc/systemd/system/sptcloud-idle.timer <<UNIT
[Timer]
OnBootSec=300
OnUnitActiveSec=300
[Install]
WantedBy=timers.target
UNIT

echo "== Logs to Amazon CloudWatch"
AGENT=/opt/aws/amazon-cloudwatch-agent
if [ ! -x $AGENT/bin/amazon-cloudwatch-agent-ctl ]; then
  wget -qO /tmp/agent.deb "https://amazoncloudwatch-agent-$REGION.s3.$REGION.amazonaws.com/ubuntu/amd64/latest/amazon-cloudwatch-agent.deb"
  dpkg -i -E /tmp/agent.deb
fi
# The agent follows the newest file of each entry, so each kind of task has its own.
entry() {
  echo "{\"file_path\": \"$1\", \"log_group_name\": \"$LOG_GROUP\"," \
    "\"log_stream_name\": \"{instance_id}/$2\"}"
}
ENTRIES="$(entry /var/log/sptcloud-setup.log setup)"
for step in simulation preview training inference visualization; do
  ENTRIES="$ENTRIES, $(entry "$LOGS/$step-*Z.log" "$step")"
done
echo "{\"logs\": {\"logs_collected\": {\"files\": {\"collect_list\": [$ENTRIES]}}}}" \
  > $AGENT/etc/sptcloud.json
$AGENT/bin/amazon-cloudwatch-agent-ctl -a fetch-config -m ec2 -s -c file:$AGENT/etc/sptcloud.json

touch "$BASE/ready"
systemctl daemon-reload
systemctl enable --now sptcloud-workspace.timer sptcloud-idle.timer
echo "== The compute instance is ready"
