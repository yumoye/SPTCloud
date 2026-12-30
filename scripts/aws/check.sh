#!/usr/bin/env bash
# Shows the state of a deployment.
#   scripts/aws/check.sh                the website, the compute instance, the license and AWS Batch
#   scripts/aws/check.sh --batch        also sends a small simulation through SQS, Lambda and Batch.
#                                       It needs a MATLAB license, and costs a few cents.
#   scripts/aws/check.sh --batch inference
#                                       the same with an inference on the example data of SPTnet,
#                                       which needs no license
. "$(dirname "$0")/common.sh"

show() { printf '%-22s %s\n' "$1" "$2"; }
[ -n "$(stack_status "$STACK_NAME")" ] || fail "There is no deployment $STACK_NAME in $AWS_REGION."

SITE=$(output "$STACK_NAME" SiteUrl)
show "Website" "$SITE"
show "Backend" "$(curl -fsS -m 15 "$SITE/api/health/" 2> /dev/null || echo 'does not answer')"

COMPUTE=$(output "$STACK_NAME" ComputeInstanceId)
STATE=$(aws ec2 describe-instances --instance-ids "$COMPUTE" --output text \
  --query 'Reservations[0].Instances[0].State.Name')
show "Compute instance" "$COMPUTE, $STATE"
if [ "$STATE" = running ]; then
  run_on "$COMPUTE" 60 "if [ -e /opt/sptcloud/ready ]; then echo Setup: finished; \
else echo Setup: not finished; tail -n 5 /var/log/sptcloud-setup.log; fi" || true
fi

SERVER=$(output "$STACK_NAME" LicenseInstanceId)
if [ -n "$SERVER" ]; then
  run_on "$SERVER" 60 "docker exec license-manager /nlm/etc/glnxa64/lmutil lmstat -c 27000@localhost 2>/dev/null \
| grep -i MLM: || echo License server: no license yet" || true
fi

for queue in cpu gpu; do
  show "AWS Batch, $queue" "$(aws batch describe-job-queues --job-queues "$STACK_NAME-$queue" \
    --query 'jobQueues[0].[state, status]' --output text)"
done

[ "${1:-}" = --batch ] || exit 0
TYPE=${2:-simulation}
EXAMPLES=(train/trainedmodel/Pretrained_model_for_Ti2microscope testingdata/Example_testdata.mat)
TASK=test_$(date -u +%Y%m%d%H%M%S)
BUCKET=$(output "$STACK_NAME" DataBucket)
CONFIG=s3://$BUCKET/tasks/test/$TASK/params.json
step "Test of AWS Batch: $TYPE, $TASK"
mkdir -p .build
case "$TYPE" in
  simulation)
    # The default parameters of the article, but only one file with 10 videos
    cat > .build/test.json <<'JSON'
{"NA": 1.49, "Lambda": 0.69, "RefractiveIndex": 1.518, "nMed": 1.33, "OTFscale_SigmaX": 0.95,
 "OTFscale_SigmaY": 0.95, "Pixelsize": 0.157, "PSFsize": 128, "Photon_Range": [300, 10000],
 "Bg_Range": [1, 50], "Perlin_Bg_Range": [1, 50], "Zernike_Phase": [0, 0, 0],
 "Zernike_Magnitude": [1, 0, 0], "Num_file": 1, "Videos_per_file": 10, "Frames": 30,
 "Image_dims": 64, "Max_particles": 10}
JSON
    ;;
  inference)
    for file in "${EXAMPLES[@]}"; do
      aws s3api head-object --bucket "$BUCKET" --key "workspace/$file" > /dev/null 2>&1 ||
        fail "s3://$BUCKET/workspace/$file does not exist. The compute instance copies it there after its setup."
    done
    cat > .build/test.json <<JSON
{"trained_model_path": "/opt/sptcloud/workspace/${EXAMPLES[0]}",
 "test_data_path": "/opt/sptcloud/workspace/${EXAMPLES[1]}"}
JSON
    ;;
  *) fail "Choose simulation or inference." ;;
esac
aws s3 cp --only-show-errors .build/test.json "$CONFIG"
aws sqs send-message --queue-url "$(output "$STACK_NAME" TaskQueueUrl)" --message-body \
  "{\"task_id\": \"$TASK\", \"user_id\": \"test\", \"task_type\": \"$TYPE\", \"config_s3_path\": \"$CONFIG\"}" \
  > /dev/null
LAST=""
for _ in $(seq 120); do
  sleep 15
  STATUS=$(aws dynamodb get-item --table-name "$(output "$STACK_NAME" TaskTable)" \
    --key "{\"task_id\": {\"S\": \"$TASK\"}}" --output text \
    --query 'Item.[status.S, job_id.S, reason.S]')
  if [ "$STATUS" != "$LAST" ]; then echo "$(date +%T) $STATUS"; LAST=$STATUS; fi
  case "$STATUS" in
    finished*) aws s3 cp --only-show-errors "s3://$BUCKET/tasks/test/$TASK/result.json" -; exit 0 ;;
    failed*) fail "See the log: aws logs tail /$STACK_NAME/batch --since 1h" ;;
  esac
done
fail "The task has not finished after 30 minutes."
