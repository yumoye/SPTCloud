# shellcheck shell=bash
# Shared by the scripts in this folder, deploy.sh and destroy.sh.
set -euo pipefail
export AWS_PAGER="" AWS_CLI_AUTO_PROMPT=off
export MSYS_NO_PATHCONV=1  # Git Bash on Windows would change names such as /aws/service/...

cd "$(dirname "${BASH_SOURCE[0]}")/../.."

fail() { echo "ERROR: $*" >&2; exit 1; }
step() { printf '\n== %s\n' "$*"; }

[ -f config.env ] || fail "Copy config.example.env to config.env and fill it in first."
set -a
# shellcheck disable=SC1090
. <(tr -d '\r' < config.env)
set +a

STACK_NAME=${STACK_NAME:-sptcloud}
AWS_REGION=${AWS_REGION:-us-east-2}
AWS_DEFAULT_REGION=$AWS_REGION
export AWS_REGION AWS_DEFAULT_REGION
BASE_STACK=$STACK_NAME-base
MATLAB_RELEASE=${MATLAB_RELEASE:-R2025b}
MATLAB_TAG=$(tr "[:upper:]" "[:lower:]" <<< "$MATLAB_RELEASE")  # of the image, as in Fig. S5
MATLAB_IN_BATCH=${MATLAB_IN_BATCH:-license}
if [ "$MATLAB_IN_BATCH" = runtime ]; then MATLAB_TAG=r2023a-runtime; fi

[[ "$STACK_NAME" =~ ^[a-z][a-z0-9-]{0,19}$ ]] ||
  fail "STACK_NAME must have lowercase letters, digits and hyphens, at most 20 characters."
command -v aws > /dev/null || fail "Install the AWS CLI, version 2: https://aws.amazon.com/cli/"
# On Windows, the AWS CLI ends its lines with a carriage return.
aws() { command aws "$@" | tr -d '\r'; }
ACCOUNT=$(aws sts get-caller-identity --query Account --output text) ||
  fail "The AWS CLI is not signed in. Run: aws configure"

# The status of a stack, or nothing if it does not exist
stack_status() {
  aws cloudformation describe-stacks --stack-name "$1" \
    --query 'Stacks[0].StackStatus' --output text 2> /dev/null || true
}

# output <stack> <name>
output() {
  local value
  value=$(aws cloudformation describe-stacks --stack-name "$1" \
    --query "Stacks[0].Outputs[?OutputKey=='$2'].OutputValue" --output text)
  if [ "$value" != None ]; then echo "$value"; fi
}

# run_on <instance> <seconds> <command>: runs a command through AWS Systems Manager.
# The command must not contain double quotes or backslashes.
run_on() {
  local id status waited
  mkdir -p .build
  printf '{"commands": ["%s"], "executionTimeout": ["%s"]}' "$3" "$2" > .build/command.json
  id=$(aws ssm send-command --instance-ids "$1" --document-name AWS-RunShellScript \
    --parameters file://.build/command.json \
    --query Command.CommandId --output text) || return 1
  for ((waited = 0; waited < $2; waited += 5)); do
    sleep 5
    status=$(aws ssm get-command-invocation --command-id "$id" --instance-id "$1" \
      --query Status --output text 2> /dev/null || echo Pending)
    case "$status" in
      Pending | InProgress | Delayed | Cancelling) ;;
      *) break ;;
    esac
  done
  aws ssm get-command-invocation --command-id "$id" --instance-id "$1" \
    --query '[StandardOutputContent, StandardErrorContent]' --output text
  [ "$status" = Success ]
}

# empty_bucket <bucket>: deletes every version of every object, 1000 at a time
empty_bucket() {
  local errors
  mkdir -p .build
  while true; do
    # shellcheck disable=SC2016
    aws s3api list-object-versions --bucket "$1" --no-paginate --output json \
      --query '{Objects: [Versions, DeleteMarkers][].{Key: Key, VersionId: VersionId}, Quiet: `true`}' \
      > .build/versions.json
    grep -q '"Key"' .build/versions.json || break
    errors=$(aws s3api delete-objects --bucket "$1" --delete file://.build/versions.json \
      --query 'Errors[0].Message' --output text)
    [ -z "$errors" ] || [ "$errors" = None ] || fail "The bucket $1 cannot be emptied: $errors"
  done
}
