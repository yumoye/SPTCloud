#!/usr/bin/env bash
# Builds the React application and publishes it to S3 and CloudFront.
#
#   FRONTEND_BUCKET=... CLOUDFRONT_DISTRIBUTION_ID=... scripts/deploy_frontend.sh
set -euo pipefail

: "${FRONTEND_BUCKET:?Set the S3 bucket that hosts the frontend}"
: "${CLOUDFRONT_DISTRIBUTION_ID:?Set the CloudFront distribution}"

cd "$(dirname "$0")/../frontend"
# Without a user pool the site would have neither login nor registration.
grep -qE '^VITE_COGNITO_USER_POOL_ID=.+' .env.production.local 2>/dev/null || {
  echo "Fill in frontend/.env.production.local first, see frontend/.env.example." >&2
  exit 1
}
npm ci
npm run build

# Hashed files never change. index.html must always be fetched again, and goes last,
# so that it never refers to files that are not there yet.
aws s3 sync dist/assets "s3://$FRONTEND_BUCKET/assets" \
  --cache-control "public,max-age=31536000,immutable"
aws s3 sync dist "s3://$FRONTEND_BUCKET" --exclude "assets/*" --exclude index.html
aws s3 cp dist/index.html "s3://$FRONTEND_BUCKET/index.html" --cache-control no-cache
aws cloudfront create-invalidation \
  --distribution-id "$CLOUDFRONT_DISTRIBUTION_ID" --paths / /index.html /logo.svg
