#!/usr/bin/env bash
# Makes the example images and videos with the simulation program of SPTCloud
# and the parameters of Supplementary Table S1. Needs Octave, ffmpeg and a copy of SPTnet.
#
#   SPTNET_CODE=~/SPTnet scripts/make_demo_media.sh
set -euo pipefail

: "${SPTNET_CODE:?Set the folder with SPTnet, see docs/architecture.md}"
cd "$(dirname "$0")/../backend"
TARGET=../frontend/src/examples/media
WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT

DJANGO_DEBUG=1 DJANGO_SETTINGS_MODULE=sptcloud.settings python -c '
import json
from workflow.parameters import simulation_defaults
print(json.dumps(simulation_defaults()))' > "$WORK/params.json"

for n in 1 2; do
  octave-cli -q --eval "warning('off', 'all'); addpath(genpath('$SPTNET_CODE/PSF-toolbox'));
    addpath('workflow/programs'); addpath('tests/octave');
    sptcloud_preview('$WORK/params.json', '$WORK')"
  # The browser enlarges the pixels, so keep them sharp.
  ffmpeg -nostdin -loglevel error -y -i "$WORK/preview_video.avi" \
    -c:v libx264 -crf 12 -pix_fmt yuv420p -movflags +faststart "$TARGET/video_$n.mp4"
done
cp "$WORK"/{psf_clean,psf_noise,pupil_mag,pupil_phase}.png "$TARGET/"
