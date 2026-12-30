#!/usr/bin/env bash
# Makes a machine image (AMI) of the finished compute instance, with MATLAB, PyTorch and SPTnet.
# Put its ID into COMPUTE_AMI_ID in config.env, and new instances are ready within minutes.
#   scripts/aws/create_ami.sh
#
# A license belongs to one machine and must not be in an image. So this removes a license file that
# "set_license.sh compute" has installed. Install it again afterwards.
. "$(dirname "$0")/common.sh"

INSTANCE=$(output "$STACK_NAME" ComputeInstanceId)
run_on "$INSTANCE" 120 "test -e /opt/sptcloud/ready && ! pgrep -f sptcloud-job- && \
rm -f /opt/sptcloud/license.lic" ||
  fail "The compute instance must be running and ready, without a task. See scripts/aws/check.sh"
IMAGE=$(aws ec2 create-image --instance-id "$INSTANCE" \
  --name "$STACK_NAME-compute-$(date -u +%Y%m%d-%H%M%S)" \
  --tag-specifications "ResourceType=image,Tags=[{Key=Project,Value=$STACK_NAME}]" \
  --query ImageId --output text)
echo "Creating $IMAGE. This takes about 20 minutes, and the compute instance restarts once."
