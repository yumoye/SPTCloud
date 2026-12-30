"""Runs the MATLAB programs with Octave and the PSF toolbox of the original SPTnet repository.

    SPTNET_CODE=~/SPTnet pytest tests/test_programs.py

The folder "octave" adds the few MATLAB functions that Octave lacks.
"""

import json
import os
import shutil
import subprocess
from pathlib import Path

import numpy as np
import pytest
from scipy.io import loadmat, savemat

from workflow.jobs import PROGRAMS
from workflow.parameters import simulation_defaults

CODE = os.getenv("SPTNET_CODE", "")
pytestmark = pytest.mark.skipif(
    not (CODE and shutil.which("octave-cli")), reason="needs Octave and SPTNET_CODE"
)


def octave(program, params, folder):
    file = folder / "params.json"
    file.write_text(json.dumps(params))
    paths = [PROGRAMS, Path(__file__).parent / "octave"]
    code = f"addpath(genpath('{CODE}/PSF-toolbox'));"
    code += "".join(f"addpath('{path}');" for path in paths)
    code += (
        "if any(strcmp(available_graphics_toolkits(), 'gnuplot')) graphics_toolkit('gnuplot');end;"
    )
    code += f"warning('off', 'all'); {program}('{file}', '{folder}');"
    subprocess.run(["octave-cli", "-q", "--eval", code], check=True, timeout=100)


@pytest.fixture
def simulated(tmp_path):
    params = simulation_defaults() | {"Num_file": 1, "Videos_per_file": 2, "Frames": 12}
    octave("sptcloud_simulate", params, tmp_path)
    (file,) = tmp_path.glob("trainingvideos_*.mat")
    return file


def test_particles_are_where_the_labels_say(simulated):
    data = loadmat(simulated)
    videos = data["timelapsedata"]
    assert videos.shape == (64, 64, 12, 2)
    for n, k in np.ndindex(data["traceposition"].shape):
        track = data["traceposition"][n, k]
        if not track.size or data["photonlabel"][n, k] < 4000:
            continue
        for t, (x, y) in enumerate(track):
            if np.isnan(x) or max(abs(x), abs(y)) > 28:
                continue
            column, row = round(float(x)) + 32, round(float(y)) + 32
            spot = videos[row - 1 : row + 2, column - 1 : column + 2, t, n].mean()
            assert spot > np.median(videos[:, :, t, n]) + 50


def test_the_seed_repeats_or_changes_the_videos(tmp_path):
    def simulate(name, seed):
        folder = tmp_path / name
        folder.mkdir()
        params = simulation_defaults() | {"Num_file": 1, "Videos_per_file": 2, "Frames": 3}
        octave("sptcloud_simulate", params | {"seed": seed}, folder)
        data = loadmat(next(folder.glob("trainingvideos_*.mat")))
        assert data["seed"].item() == seed
        return data["timelapsedata"]

    first = simulate("first", 4_000_000_000)
    assert np.array_equal(first, simulate("again", 4_000_000_000))
    assert not np.array_equal(first, simulate("other", 4_000_000_001))


def test_preview(tmp_path):
    octave("sptcloud_preview", simulation_defaults(), tmp_path)
    names = {"psf_clean.png", "psf_noise.png", "pupil_mag.png", "pupil_phase.png"}
    assert names | {"preview_video.avi"} <= {f.name for f in tmp_path.iterdir()}


def test_visualization(simulated, tmp_path):
    result = tmp_path / "result.mat"
    savemat(
        result,
        {
            "obj_estimation": np.ones((2, 1, 3, 12)),
            "estimation_xy": np.zeros((2, 3, 12, 2)),
            "estimation_H": np.full((2, 3), 0.5),
            "estimation_C": np.full((2, 3), 0.5),
        },
    )
    params = {
        "test_data_file": str(simulated),
        "inference_output_file": str(result),
        "number_of_test_videos": 1,
    }
    octave("sptcloud_visualize", params, tmp_path)
    assert (tmp_path / "result_1.avi").stat().st_size > 0
