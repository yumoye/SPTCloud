#!/usr/bin/env bash
# Copies the example data and the trained models of SPTnet into the workspace, once.
#   copy_examples.sh <folder of SPTnet> <workspace>
set -euo pipefail

CODE=$1 ROOT=$2
DONE=$ROOT/.examples-copied
if [ -e "$DONE" ]; then exit 0; fi  # so examples that somebody has removed do not come back

# copy <from> <to> <find conditions ...>: never replaces a file
copy() {
  local from=$1 to=$2
  shift 2
  mkdir -p "$to"
  find "$from" -type f -not -name '.*' "$@" -exec cp -n -t "$to" {} +
}
copy "$CODE/Example testdata" "$ROOT/testingdata" \( -iname '*.mat' -o -iname '*.tif' -o -iname '*.tiff' \)
copy "$CODE/Trained models" "$ROOT/train/trainedmodel" -not -iname '*.md' -not -iname '*.txt'
# In a folder of its own, because a training uses every file in "trainingdata".
copy "$CODE/Example trainingdata" "$ROOT/trainingdata/example" -iname '*.mat'
touch "$DONE"
