#!/usr/bin/env bash
# Deploys SPTCloud to your AWS account, or updates it. Safe to run again after an error.
#   ./deploy.sh          everything
#   ./deploy.sh images   only the images of the computational modules, in Amazon ECR
. "$(dirname "$0")/scripts/aws/common.sh"

[[ "${1:-}" =~ ^(images)?$ ]] || fail "Use ./deploy.sh or ./deploy.sh images"
ONLY_IMAGES=${1:-}
[ -n "$ONLY_IMAGES" ] || [[ "${TASK_RUNNER_EMAILS:-}" == *@* ]] ||
  fail "Fill in TASK_RUNNER_EMAILS in config.env."
[[ "${SPTNET_REPOSITORY:-}" =~ ^https://[A-Za-z0-9._/-]+$ ]] ||
  fail "Fill in SPTNET_REPOSITORY in config.env, the https address of the Git repository of SPTnet."
if [ -n "${DOMAIN_NAME:-}" ]; then
  [[ "${CERTIFICATE_ARN:-}" == arn:*:acm:us-east-1:* ]] ||
    fail "DOMAIN_NAME needs CERTIFICATE_ARN, a certificate in the region us-east-1."
fi
LICENSE_SERVER=${LICENSE_SERVER:-create}
[[ "$LICENSE_SERVER" =~ ^(create|none|[0-9]+@[A-Za-z0-9.-]+)$ ]] ||
  fail "LICENSE_SERVER must be create, none or port@host."
case "$MATLAB_IN_BATCH" in
  license) ;;
  runtime)
    [ "${AGREE_TO_MATLAB_RUNTIME_LICENSE:-}" = yes ] ||
      fail "MATLAB_IN_BATCH=runtime needs AGREE_TO_MATLAB_RUNTIME_LICENSE=yes in config.env."
    for program in sptcloud_simulate sptcloud_visualize; do
      [ -f "compiled/$program" ] && [ -f "compiled/run_$program.sh" ] ||
        fail "compiled/ has no $program. Run compute/matlab-runtime/compile.sh first."
    done
    ;;
  *) fail "MATLAB_IN_BATCH must be license or runtime." ;;
esac
git rev-parse HEAD > /dev/null 2>&1 || fail "Get this repository with git clone, not as a ZIP file."

COMPUTE_INSTANCE_TYPE=${COMPUTE_INSTANCE_TYPE:-g5.4xlarge}
CPU_INSTANCE_TYPES=${CPU_INSTANCE_TYPES:-c7i.large}
GPU_INSTANCE_TYPES=${GPU_INSTANCE_TYPES:-g5.2xlarge}
mkdir -p .build

# A first deployment that failed leaves an empty stack, which cannot be updated.
STACKS=("$BASE_STACK")
if [ -z "$ONLY_IMAGES" ]; then STACKS+=("$STACK_NAME"); fi
for stack in "${STACKS[@]}"; do
  case "$(stack_status "$stack")" in
    ROLLBACK_COMPLETE | ROLLBACK_FAILED | REVIEW_IN_PROGRESS)
      step "Removing the failed first deployment $stack"
      aws cloudformation delete-stack --stack-name "$stack"
      aws cloudformation wait stack-delete-complete --stack-name "$stack"
      ;;
    *_IN_PROGRESS) fail "The stack $stack is being changed. Try again when that has finished." ;;
  esac
done

step "Checking account $ACCOUNT in $AWS_REGION"
FIRST=""
if [ -z "$ONLY_IMAGES" ] && [ -z "$(stack_status "$STACK_NAME")" ]; then
  FIRST=yes
  # "Running On-Demand G and VT instances", in vCPUs
  QUOTA=$(aws service-quotas get-service-quota --service-code ec2 --quota-code L-DB2E81BA \
    --query Quota.Value --output text 2> /dev/null || echo 0)
  QUOTA=${QUOTA%.*}
  NEEDED=$(aws ec2 describe-instance-types --instance-types "$COMPUTE_INSTANCE_TYPE" \
    --query 'InstanceTypes[0].VCpuInfo.DefaultVCpus' --output text)
  if [[ "$COMPUTE_INSTANCE_TYPE" == g* ]] && [ "$QUOTA" -lt "$NEEDED" ]; then
    fail "$COMPUTE_INSTANCE_TYPE needs $NEEDED vCPUs, but your quota for G instances is $QUOTA. Request
more, 32 for example, and wait for the approval:
https://$AWS_REGION.console.aws.amazon.com/servicequotas/home/services/ec2/quotas/L-DB2E81BA"
  fi
  echo "GPU quota: $QUOTA vCPUs. The compute instance needs $NEEDED, and each training in AWS Batch 8 more."
fi

# Values that are found once. Later deployments leave them out, and CloudFormation keeps the old ones,
# because a new machine image, for example, would replace the instance.
FOUND=()
if [ -n "$FIRST" ]; then
  # Two zones that offer every instance type
  TYPES="$COMPUTE_INSTANCE_TYPE,$CPU_INSTANCE_TYPES,$GPU_INSTANCE_TYPES"
  UNIQUE=$(tr ',' '\n' <<< "$TYPES" | sort -u)
  ZONES=$(aws ec2 describe-instance-type-offerings --location-type availability-zone \
    --filters "Name=instance-type,Values=$(paste -sd, - <<< "$UNIQUE")" \
    --query 'InstanceTypeOfferings[].Location' --output text | tr '\t' '\n' | tr -d '\r' |
    sort | uniq -c | awk -v n="$(wc -l <<< "$UNIQUE")" '$1 == n {print $2}' | head -n 2 |
    paste -sd, -)
  [[ "$ZONES" == *,* ]] || fail "No two zones of $AWS_REGION offer all of these: $TYPES"
  PREFIX_LIST=$(aws ec2 describe-managed-prefix-lists \
    --filters Name=prefix-list-name,Values=com.amazonaws.global.cloudfront.origin-facing \
    --query 'PrefixLists[0].PrefixListId' --output text)
  # 3.08 is the first version that can pause.
  ENGINE=$(aws rds describe-db-engine-versions --engine aurora-mysql \
    --query 'DBEngineVersions[].EngineVersion' --output text | tr '\t' '\n' | tr -d '\r' |
    grep -E '^8\.0\.mysql_aurora\.3\.' | sort -V | tail -n 1)
  FOUND+=("AvailabilityZones=$ZONES" "CloudFrontPrefixList=$PREFIX_LIST"
    "DatabaseEngineVersion=$ENGINE")
  if [ -z "${COMPUTE_AMI_ID:-}" ]; then
    COMPUTE_AMI_ID=$(aws ssm get-parameter --query Parameter.Value --output text --name \
      /aws/service/deeplearning/ami/x86_64/oss-nvidia-driver-gpu-pytorch-2.7-ubuntu-22.04/latest/ami-id)
  fi
  echo "Zones: $ZONES. Database: $ENGINE. Machine image: $COMPUTE_AMI_ID"
fi
if [ -n "${COMPUTE_AMI_ID:-}" ]; then FOUND+=("ComputeAmiId=$COMPUTE_AMI_ID"); fi

step "1/5 Image repositories and build project ($BASE_STACK)"
aws cloudformation deploy --stack-name "$BASE_STACK" --template-file infrastructure/base.yaml \
  --capabilities CAPABILITY_IAM --no-fail-on-empty-changeset \
  --parameter-overrides "Project=$STACK_NAME" --tags "Project=$STACK_NAME"
BUCKET=$(output "$BASE_STACK" ArtifactBucket)
REGISTRY=$(output "$BASE_STACK" Registry)
BUILD_PROJECT=$(output "$BASE_STACK" BuildProject)

# The files as they are now, with changes that are not committed yet. New files need "git add".
TREE=$(git -c user.name=deploy -c user.email=deploy@localhost stash create)
TREE=${TREE:-HEAD}
echo "SPTNET_REPOSITORY=$SPTNET_REPOSITORY" > .build/sptnet.env
git archive --format=zip --add-file=.build/sptnet.env -o .build/source.zip "$TREE"
aws s3 cp --only-show-errors .build/source.zip "s3://$BUCKET/source.zip"

# start_build <variables as name=value ...>: prints the ID of the build
start_build() {
  local variables=()
  for pair in "$@"; do variables+=("name=${pair%%=*},value=${pair#*=},type=PLAINTEXT"); done
  aws codebuild start-build --project-name "$BUILD_PROJECT" \
    --environment-variables-override "${variables[@]}" --query build.id --output text
}
wait_for_build() {
  local status=IN_PROGRESS
  while [ "$status" = IN_PROGRESS ]; do
    sleep 15
    printf .
    status=$(aws codebuild batch-get-builds --ids "$1" --query 'builds[0].buildStatus' --output text)
  done
  echo " $status"
  [ "$status" = SUCCEEDED ] ||
    fail "The build failed. Its log: aws logs tail /$STACK_NAME/build --since 3h"
}

# build <target> <repository> <sources ...>: builds an image unless it already has these sources
build() {
  local target=$1 repository=$2 sources="" path tag id
  shift 2
  for path in "$@"; do
    sources+=" $(git rev-parse "$TREE:$path" 2> /dev/null)" || fail "$path is not in Git."
  done
  if [ "$target" = matlab ]; then sources+=" $MATLAB_TAG"; fi
  if [ "$target" = matlab-runtime ]; then sources+=" $(cat compiled/* | git hash-object --stdin)"; fi
  tag=$target-$(git hash-object --stdin <<< "$sources" | cut -c1-12)
  if aws ecr describe-images --repository-name "$STACK_NAME/$repository" \
    --image-ids "imageTag=$tag" > /dev/null 2>&1; then
    echo "$target: up to date"
    return
  fi
  printf '%s: building ' "$target"
  id=$(start_build "TARGET=$target" "SOURCE_TAG=$tag" "MATLAB_RELEASE=$MATLAB_RELEASE" \
    "MATLAB_TAG=$MATLAB_TAG" "SOURCE_BUCKET=$BUCKET")
  wait_for_build "$id"
}

step "2/5 Docker images (the longest step of the first deployment)"
COMPUTE_SOURCES=(compute/versions.env compute/run_task.py compute/workspace.py backend/workflow/programs)
if [ "$MATLAB_IN_BATCH" = runtime ]; then
  tar -czf .build/compiled.tar.gz compiled
  aws s3 cp --only-show-errors .build/compiled.tar.gz "s3://$BUCKET/compiled.tar.gz"
  build matlab-runtime matlab compute/matlab-runtime "${COMPUTE_SOURCES[@]}"
else
  build matlab matlab compute/matlab "${COMPUTE_SOURCES[@]}"
fi
build train sptnet compute/sptnet "${COMPUTE_SOURCES[@]}"
build inference sptnet compute/sptnet "${COMPUTE_SOURCES[@]}"
if [ -n "$ONLY_IMAGES" ]; then
  printf '\nThe images are in Amazon ECR, in private repositories:\n'
  printf '  %s\n' "$REGISTRY/matlab:$MATLAB_TAG" "$REGISTRY/sptnet:train" "$REGISTRY/sptnet:inference"
  exit
fi
build backend backend backend

step "3/5 Web application, control plane and compute plane ($STACK_NAME)"
aws cloudformation package --template-file infrastructure/main.yaml --s3-bucket "$BUCKET" \
  --s3-prefix templates --output-template-file .build/main.yaml > /dev/null
aws cloudformation deploy --stack-name "$STACK_NAME" --template-file .build/main.yaml \
  --capabilities CAPABILITY_IAM --no-fail-on-empty-changeset --tags "Project=$STACK_NAME" \
  --parameter-overrides \
  "Project=$STACK_NAME" \
  "ArtifactBucket=$BUCKET" \
  "Registry=$REGISTRY" \
  "TaskRunnerEmails=$TASK_RUNNER_EMAILS" \
  "NotificationEmail=${NOTIFICATION_EMAIL:-}" \
  "ComputeInstanceType=$COMPUTE_INSTANCE_TYPE" \
  "ComputeDiskGiB=${COMPUTE_DISK_GIB:-300}" \
  "CpuInstanceTypes=$CPU_INSTANCE_TYPES" \
  "GpuInstanceTypes=$GPU_INSTANCE_TYPES" \
  "MatlabRelease=$MATLAB_RELEASE" \
  "MatlabTag=$MATLAB_TAG" \
  "MatlabTaskMemory=${MATLAB_TASK_MEMORY:-1850}" \
  "MatlabRuntimeLicense=${AGREE_TO_MATLAB_RUNTIME_LICENSE:-no}" \
  "LicenseServer=$LICENSE_SERVER" \
  "DomainName=${DOMAIN_NAME:-}" \
  "HostedZoneId=${HOSTED_ZONE_ID:-}" \
  "CertificateArn=${CERTIFICATE_ARN:-}" \
  "${FOUND[@]}"

step "4/5 React application"
SITE=$(output "$STACK_NAME" SiteUrl)
id=$(start_build TARGET=site \
  "FRONTEND_BUCKET=$(output "$STACK_NAME" SiteBucket)" \
  "CLOUDFRONT_DISTRIBUTION_ID=$(output "$STACK_NAME" DistributionId)" \
  "USER_POOL_ID=$(output "$STACK_NAME" UserPoolId)" \
  "USER_POOL_CLIENT_ID=$(output "$STACK_NAME" UserPoolClientId)")
wait_for_build "$id"

step "5/5 Django backend"
if [ -z "$FIRST" ]; then
  run_on "$(output "$STACK_NAME" WebInstanceId)" 600 "bash /opt/sptcloud/apply.sh" ||
    fail "The backend was not updated."
fi
API=$(output "$STACK_NAME" DistributionId)
API=$(aws cloudfront get-distribution --id "$API" --query Distribution.DomainName --output text)
for ((i = 0; ; i++)); do
  if [[ "$(curl -fsS -m 10 "https://$API/api/health/" 2> /dev/null)" == *ok* ]]; then break; fi
  [ "$i" -lt 60 ] || fail "The backend does not answer. See docs/deployment.md, section \"If something fails\"."
  printf .
  sleep 10
done
echo " running"

printf '\nSPTCloud is deployed: %s\n' "$SITE"
if [ -z "$FIRST" ]; then
  echo "State of the compute instance, the license and AWS Batch: scripts/aws/check.sh"
else
  cat <<TEXT

Next:
  1. Open the site, and create an account with an address from TASK_RUNNER_EMAILS.
  2. The compute instance installs MATLAB and SPTnet at its first start, and may need some more
     minutes. Look at the progress with: scripts/aws/check.sh
  3. Simulation and visualization need a MATLAB license: scripts/aws/set_license.sh
TEXT
fi
if [ -n "${DOMAIN_NAME:-}" ] && [ -z "${HOSTED_ZONE_ID:-}" ]; then
  echo "Point $DOMAIN_NAME to $API, with a CNAME record at your DNS provider."
fi
