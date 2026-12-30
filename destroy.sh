#!/usr/bin/env bash
# Deletes a deployment of SPTCloud completely, with all data, models, results and user accounts.
#   ./destroy.sh
. "$(dirname "$0")/scripts/aws/common.sh"

cat <<TEXT
This deletes the deployment "$STACK_NAME" in account $ACCOUNT, region $AWS_REGION, for good:
the website, the user accounts, the database, all datasets, models and results in Amazon S3, the
container images, and the machine images of scripts/aws/create_ami.sh. Copy what you need first.
TEXT
read -r -p "Type the name of the deployment to go on: " answer
[ "$answer" = "$STACK_NAME" ] || fail "Nothing was deleted."

MAIN=$(stack_status "$STACK_NAME")
if [ -n "$MAIN" ]; then
  step "Ending the tasks of AWS Batch"
  for queue in "$STACK_NAME-cpu" "$STACK_NAME-gpu"; do
    for state in SUBMITTED PENDING RUNNABLE STARTING RUNNING; do
      for job in $(aws batch list-jobs --job-queue "$queue" --job-status $state \
        --query 'jobSummaryList[].jobId' --output text 2> /dev/null || true); do
        aws batch terminate-job --job-id "$job" --reason "The deployment is being deleted"
      done
    done
  done

  for queue in "$STACK_NAME-cpu" "$STACK_NAME-gpu"; do
    while [ -n "$(aws batch list-jobs --job-queue "$queue" --job-status RUNNING \
      --query 'jobSummaryList[].jobId' --output text 2> /dev/null || true)" ]; do sleep 10; done
  done
  # A running instance would copy its files into the bucket again.
  compute=$(output "$STACK_NAME" ComputeInstanceId)
  if [ -n "$compute" ] && aws ec2 stop-instances --instance-ids "$compute" > /dev/null 2>&1; then
    aws ec2 wait instance-stopped --instance-ids "$compute"
  fi

  step "Emptying the buckets"
  for name in DataBucket SiteBucket; do
    bucket=$(output "$STACK_NAME" $name)
    # A second run finds no outputs, or no bucket.
    if [ -n "$bucket" ] && aws s3api head-bucket --bucket "$bucket" > /dev/null 2>&1; then
      empty_bucket "$bucket"
    fi
  done

  step "Deleting $STACK_NAME (about 20 minutes)"
  aws cloudformation delete-stack --stack-name "$STACK_NAME"
  aws cloudformation wait stack-delete-complete --stack-name "$STACK_NAME" ||
    fail "Some resources were not deleted. The reason is in the events of the stack $STACK_NAME in the
AWS console. Run destroy.sh again afterwards."
fi

step "Deleting the machine images"
for image in $(aws ec2 describe-images --owners self --filters "Name=tag:Project,Values=$STACK_NAME" \
  --query 'Images[].ImageId' --output text); do
  snapshots=$(aws ec2 describe-images --image-ids "$image" \
    --query 'Images[0].BlockDeviceMappings[].Ebs.SnapshotId' --output text)
  aws ec2 deregister-image --image-id "$image" > /dev/null
  for snapshot in $snapshots; do aws ec2 delete-snapshot --snapshot-id "$snapshot"; done
  echo "$image"
done

if [ -n "$(stack_status "$BASE_STACK")" ]; then
  step "Deleting $BASE_STACK with the container images"
  bucket=$(output "$BASE_STACK" ArtifactBucket)
  if [ -n "$bucket" ] && aws s3api head-bucket --bucket "$bucket" > /dev/null 2>&1; then
    empty_bucket "$bucket"
  fi
  aws cloudformation delete-stack --stack-name "$BASE_STACK"
  aws cloudformation wait stack-delete-complete --stack-name "$BASE_STACK"
fi
echo
echo "Everything is deleted."
