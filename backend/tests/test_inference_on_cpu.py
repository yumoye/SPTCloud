"""Runs the original SPTnet inference without a GPU, with random weights that were "saved on a GPU".

    SPTNET_CODE=~/SPTnet pytest tests/test_inference_on_cpu.py

This needs PyTorch and the packages of SPTnet.
"""

import json
import os
import subprocess
import sys
import types

import h5py
import numpy as np
import pytest
from scipy.io import loadmat

from workflow.jobs import PROGRAMS

CODE = os.getenv("SPTNET_CODE", "")
torch = pytest.importorskip("torch") if CODE else None
pytestmark = pytest.mark.skipif(not CODE, reason="needs PyTorch and SPTNET_CODE")
SETTINGS = {
    "d_model": 256,
    "dropout": 0,
    "nhead": 8,
    "dim_feedforward": 1024,
    "num_encoder_layers": 6,
    "num_decoder_layers": 6,
    "normalize_before": False,
}


def test_inference_without_a_gpu(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(CODE)
    monkeypatch.setitem(sys.modules, "tkinter", types.ModuleType("tkinter"))
    from SPTnet_toolbox import SPTnet_toolbox
    from transformer import Transformer
    from transformer3d import Transformer3d

    model = SPTnet_toolbox.SPTnet(
        num_classes=1,
        num_queries=20,
        num_frames=30,
        spatial_t=Transformer(**SETTINGS),
        temporal_t=Transformer3d(**SETTINGS),
        input_channel=512,
    )
    monkeypatch.setattr(torch.serialization, "location_tag", lambda _: "cuda:0")
    torch.save(model.state_dict(), tmp_path / "model")
    with h5py.File(tmp_path / "videos.mat", "w") as file:
        file["timelapsedata"] = np.random.default_rng(0).random((2, 30, 64, 64), "f4")
    params = {
        "trained_model_path": f"{tmp_path}/model",
        "test_data_path": f"{tmp_path}/videos.mat",
        "use_gpu": False,
    }
    (tmp_path / "params.json").write_text(json.dumps(params))

    program = f"{PROGRAMS}/run_sptnet.py"
    command = [sys.executable, program, "inference", tmp_path / "params.json", CODE]
    subprocess.run(command, check=True, timeout=100)
    result = loadmat(tmp_path / "inference_results/resultvideos.mat")
    assert result["obj_estimation"].shape == (2, 1, 20, 30)
    assert result["estimation_xy"].shape == (2, 20, 30, 2)
    assert np.isfinite(result["estimation_H"]).all()
