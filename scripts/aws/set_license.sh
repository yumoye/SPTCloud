#!/usr/bin/env bash
# Installs your MATLAB license file. The file never becomes part of the repository or of an image.
#
#   scripts/aws/set_license.sh                      shows the Host IDs that MathWorks asks for
#   scripts/aws/set_license.sh server <file>        a license for the Network License Manager, which
#                                                   serves the compute instance and AWS Batch
#   scripts/aws/set_license.sh compute <file>       a license for the compute instance alone
. "$(dirname "$0")/common.sh"

SERVER=$(output "$STACK_NAME" LicenseInstanceId)
COMPUTE=$(output "$STACK_NAME" ComputeInstanceId)
# Paths are relative to the folder where the script was started.
FILE=${2:-}
case "$FILE" in "" | /* | [A-Za-z]:*) ;; *) FILE=$OLDPWD/$FILE ;; esac
COPY=.build/license.tmp
if [ -n "$FILE" ]; then
  [ -f "$FILE" ] || fail "The file $FILE does not exist."
  mkdir -p .build
  trap 'rm -f "$COPY"' EXIT
  (umask 077 && cp "$FILE" "$COPY")
fi

host_id() {
  aws ec2 describe-instances --instance-ids "$1" --output text \
    --query 'Reservations[0].Instances[0].NetworkInterfaces[0].MacAddress'
}

case "${1:-}" in
  "")
    if [ -n "$SERVER" ]; then echo "License server:   Host ID $(host_id "$SERVER") (Linux)"; fi
    echo "Compute instance: Host ID $(host_id "$COMPUTE") (Linux, user name root)"
    echo "MATLAB release:   $MATLAB_RELEASE"
    ;;
  server)
    [ -n "$SERVER" ] || fail "This deployment has no license server (LICENSE_SERVER in config.env)."
    [ -n "$FILE" ] || fail "Name the license file."
    aws secretsmanager put-secret-value --secret-id "$(output "$STACK_NAME" LicenseSecret)" \
      --secret-string "file://$COPY" > /dev/null
    run_on "$SERVER" 300 "bash /opt/sptcloud/apply.sh" ||
      fail "The license server did not start with this file. See the messages above."
    ;;
  compute)
    [ -n "$FILE" ] || fail "Name the license file."
    # The file travels through a bucket that only this account can read, and is deleted at once.
    BUCKET=$(output "$STACK_NAME" DataBucket)
    KEY=logs/license-$RANDOM$RANDOM
    trap 'rm -f "$COPY"; aws s3 rm --only-show-errors "s3://$BUCKET/$KEY"' EXIT
    aws s3 cp --only-show-errors "$COPY" "s3://$BUCKET/$KEY"
    run_on "$COMPUTE" 120 "aws s3 cp --only-show-errors s3://$BUCKET/$KEY /opt/sptcloud/license.lic && \
chmod 600 /opt/sptcloud/license.lic && echo The license file is installed." ||
      fail "The compute instance must be running. Start it on the website first."
    ;;
  *) fail "Unknown: $1. Use server or compute." ;;
esac
