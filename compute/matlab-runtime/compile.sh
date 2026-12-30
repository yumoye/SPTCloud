#!/usr/bin/env bash
# Compiles the simulation and the visualization into programs that need no MATLAB license to run.
# Run it on Linux, with MATLAB R2023a, MATLAB Compiler and the Statistics and Machine Learning Toolbox:
#   compute/matlab-runtime/compile.sh [folder of SPTnet]
# Without a folder, it downloads SPTnet from SPTNET_REPOSITORY in config.env.
# MATLAB is the program to use, for example MATLAB=/usr/local/MATLAB/R2023a/bin/matlab.
# The programs go to the folder "compiled", which Git ignores. Only this step needs a license.
set -euo pipefail
cd "$(dirname "$0")/../.."
MATLAB=${MATLAB:-matlab}
OUTPUT=$PWD/compiled
PROGRAMS=$PWD/backend/workflow/programs
. compute/versions.env

WORK=$(mktemp -d)
trap 'rm -rf "$WORK"' EXIT
if [ $# -gt 0 ]; then
  SPTNET=$(cd "$1" && pwd)
else
  if [ -z "${SPTNET_REPOSITORY:-}" ] && [ -f config.env ]; then
    SPTNET_REPOSITORY=$(. <(tr -d '\r' < config.env); echo "${SPTNET_REPOSITORY:-}")
  fi
  [ -n "${SPTNET_REPOSITORY:-}" ] ||
    { echo "Name the folder of SPTnet, or fill in SPTNET_REPOSITORY in config.env." >&2; exit 1; }
  SPTNET=$WORK/SPTnet
  # The PSF toolbox needs no large files of git-lfs.
  GIT_LFS_SKIP_SMUDGE=1 git clone -q "$SPTNET_REPOSITORY" "$SPTNET"
  git -C "$SPTNET" checkout -q "$SPTNET_REVISION"
fi
TOOLBOX=$SPTNET/PSF-toolbox
[ -d "$TOOLBOX/@PSF_zernike" ] || { echo "$TOOLBOX is not the PSF toolbox." >&2; exit 1; }

# The search path is fixed here, because a compiled program cannot use addpath.
cat > "$WORK/compile_programs.m" <<CODE
function compile_programs
    release = version('-release');
    if ~strcmp(release, '2023a')
        error('The MATLAB Runtime of the image is R2023a, but this is MATLAB R%s.', release);
    end
    toolbox = '$TOOLBOX';
    mcc('-m', '$PROGRAMS/sptcloud_simulate.m', '-d', '$WORK/out', '-R', '-nodisplay', ...
        '-I', '$PROGRAMS', '-I', toolbox, ...
        '-a', [toolbox '/@PSF_zernike'], '-a', [toolbox '/@OTFrescale'], ...
        '-a', [toolbox '/@Zernike_Polynomials'], '-a', [toolbox '/perlin_noise.m']);
    mcc('-m', '$PROGRAMS/sptcloud_visualize.m', '-d', '$WORK/out', '-R', '-nodisplay', ...
        '-I', '$PROGRAMS');
end
CODE
mkdir "$WORK/out"
(cd "$WORK" && "$MATLAB" -batch compile_programs)

mkdir -p "$OUTPUT"
for program in sptcloud_simulate sptcloud_visualize; do
  cp "$WORK/out/$program" "$WORK/out/run_$program.sh" "$OUTPUT/"
  chmod 755 "$OUTPUT/$program" "$OUTPUT/run_$program.sh"
done
echo "Compiled:"
ls -l "$OUTPUT"
