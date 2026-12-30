#!/usr/bin/env bash
# Runs in AWS CodeBuild, started by deploy.sh. TARGET names what to build:
#   backend, matlab, matlab-runtime, train, inference: a Docker image, which goes to Amazon ECR
#   site: the React application, which goes to Amazon S3 and CloudFront
set -euo pipefail

if [ "$TARGET" = site ]; then
  cat > frontend/.env.production.local <<SETTINGS
VITE_COGNITO_USER_POOL_ID=$USER_POOL_ID
VITE_COGNITO_CLIENT_ID=$USER_POOL_CLIENT_ID
SETTINGS
  exec bash scripts/deploy_frontend.sh
fi

. compute/versions.env
case "$TARGET" in
  backend) IMAGE=backend TAG=latest FILE=backend/Dockerfile CONTEXT=backend ;;
  matlab) IMAGE=matlab TAG=$MATLAB_TAG FILE=compute/matlab/Dockerfile CONTEXT=. ;;
  matlab-runtime) IMAGE=matlab TAG=$MATLAB_TAG FILE=compute/matlab-runtime/Dockerfile CONTEXT=. ;;
  train | inference) IMAGE=sptnet TAG=$TARGET FILE=compute/sptnet/Dockerfile CONTEXT=. ;;
  *) echo "Unknown target: $TARGET" >&2; exit 1 ;;
esac

aws ecr get-login-password | docker login --username AWS --password-stdin "${REGISTRY%%/*}"
ARGUMENTS=()
if [ "$TARGET" != backend ] && [ "$TARGET" != matlab-runtime ]; then
  . ./sptnet.env  # SPTNET_REPOSITORY, from deploy.sh
  ARGUMENTS+=(--build-arg "SPTNET_REPOSITORY=$SPTNET_REPOSITORY"
    --build-arg "SPTNET_REVISION=$SPTNET_REVISION")
fi
if [ "$TARGET" = matlab-runtime ]; then
  ARGUMENTS+=(--build-arg "MATLAB_RUNTIME=$MATLAB_RUNTIME")
  aws s3 cp --only-show-errors "s3://$SOURCE_BUCKET/compiled.tar.gz" - | tar -xz
fi
if [ "$TARGET" = matlab ]; then ARGUMENTS+=(--build-arg "MATLAB_RELEASE=$MATLAB_RELEASE"); fi
docker build -f "$FILE" -t "$REGISTRY/$IMAGE:$TAG" "${ARGUMENTS[@]}" "$CONTEXT"
docker push "$REGISTRY/$IMAGE:$TAG"
# The second tag tells deploy.sh which sources are in the image. It comes last.
docker tag "$REGISTRY/$IMAGE:$TAG" "$REGISTRY/$IMAGE:$SOURCE_TAG"
docker push "$REGISTRY/$IMAGE:$SOURCE_TAG"
