"""Runs an original SPTnet script without a display, with the parameters of the web interface.

    python run_sptnet.py training|inference <parameters.json> <folder of the SPTnet repository>

SPTnet asks for its folders and files in dialogs, and fixes some parameters in the code. This
program answers the dialogs and sets the parameters from outside, so the scripts stay unchanged.

Inference also runs without a GPU. The scripts ask for "cuda" by name, so on a CPU this program
reads them with "cpu" in those places. Nothing else changes: the model, its weights and the
calculation are the same.
"""

import builtins
import glob
import json
import os
import re
import runpy
import sys
import types

# "Random seed" in Supplementary Table S1 of the SPTCloud article
SEED = 42
# SPTnet_inference.py builds its model for videos of this length
INFERENCE_FRAMES = 30
# Where SPTnet names the device, and what it says on a machine without a GPU
CPU_CODE = [
    (r"torch\.device\((['\"])cuda(:0)?\1\)", 'torch.device("cpu")'),
    (r"\.cuda\(\)", ".cpu()"),
    (r"use_gpu\s*=\s*True", "use_gpu=False"),
    # The weights were saved on a GPU.
    (r"torch\.load\((self\.path_saved_model)\)", r'torch.load(\1, map_location="cpu")'),
]


def describe(path):
    """Return videos, frames and image size of a dataset, and the most particles in one video."""
    import h5py

    try:
        with h5py.File(path, "r") as file:
            shape = file["timelapsedata"].shape
            particles = file["Hlabel"].shape[0] if "Hlabel" in file else 0
    except KeyError:
        sys.exit(f"{path} has no variable named timelapsedata.")
    except OSError:
        sys.exit(f"SPTnet cannot read {path}. Save it with the MATLAB option -v7.3.")
    videos, frames, width, height = (1,) * (4 - len(shape)) + shape
    return videos, frames, (height, width), particles


def training_files(params):
    path = params["training_data_path"]
    files = [path] if os.path.isfile(path) else sorted(glob.glob(os.path.join(path, "*.mat")))
    if not files:
        sys.exit(f"There are no .mat files in {path}. Run a simulation first.")
    size, frames = params["image_size"], params["number_of_frame"]
    total = 0
    for file in files:
        videos, found_frames, found_size, particles = describe(file)
        if found_frames != frames or found_size != (size, size):
            sys.exit(
                f"{file} has {found_frames} frames of {found_size[0]} x {found_size[1]} pixels, "
                f"but the parameters say {frames} frames of {size} x {size} pixels."
            )
        if particles >= params["num_queries"]:
            sys.exit(f"The number of queries must be larger than {particles}, as in {file}.")
        total += videos
    # SPTnet splits the videos into 80 % and 20 % and drops incomplete batches.
    train, validation = int(total * 0.8), int(total * 0.2)
    if train + validation != total:
        sys.exit(f"The number of videos must be a multiple of 5. There are {total}.")
    if validation < params["batch_size"]:
        sys.exit(
            f"The validation set has {validation} videos, fewer than one batch of "
            f"{params['batch_size']}. Simulate more videos or choose a smaller batch size."
        )
    print(f"Training with {total} videos from {len(files)} files", flush=True)
    return tuple(files)


def answer_dialogs(folder, files):
    """Replace tkinter by a module that answers each question at once."""
    answers = iter(files)
    dialogs = types.ModuleType("tkinter.filedialog")
    dialogs.askdirectory = lambda **_: folder
    dialogs.askopenfilename = lambda **_: next(answers)
    tkinter = types.ModuleType("tkinter")
    tkinter.Tk = lambda: types.SimpleNamespace(withdraw=lambda: None)
    tkinter.filedialog = dialogs
    sys.modules["tkinter"] = tkinter
    sys.modules["tkinter.filedialog"] = dialogs


def fix_settings(values):
    """Give the SPTnet toolbox these values instead of those written in the script."""
    from SPTnet_toolbox import SPTnet_toolbox

    original = SPTnet_toolbox.__init__

    def init(self, **settings):
        original(self, **settings)
        for name, value in values.items():
            setattr(self, name, value)

    SPTnet_toolbox.__init__ = init


def choose_optimizer(name, learning_rate, momentum):
    """SPTnet prepares SGD, Adam and AdamW and then always uses AdamW. Return another one there."""
    import torch

    choices = {
        "Adam": lambda weights: torch.optim.Adam(weights, lr=learning_rate, weight_decay=1e-5),
        "SGD": lambda weights: torch.optim.SGD(weights, lr=learning_rate, momentum=momentum),
    }
    if name in choices:
        torch.optim.AdamW = lambda weights, **_: choices[name](weights)


def run_on_cpu(path, name, **variables):
    """Run a file of SPTnet, as the module of this name, on the CPU."""
    with open(path, encoding="utf-8") as file:
        code = file.read()
    for gpu, cpu in CPU_CODE:
        code = re.sub(gpu, cpu, code)
    module = types.ModuleType(name)
    module.__dict__.update(variables, __file__=path)
    sys.modules[name] = module
    exec(compile(code, path, "exec"), module.__dict__)


def open_and_show(path, mode="r", *args, **kwargs):
    """Like open(), but the training record also goes to the log at once, for the loss curves."""
    file = builtins.open(path, mode, *args, **kwargs)
    if not str(path).endswith("training_log.txt"):
        return file

    def write(text):
        file.write(text)
        file.flush()
        print(text, end="\n" if "v_bg_loss" in text else "", flush=True)

    return types.SimpleNamespace(write=write, close=file.close)


def main(step, params_file, sptnet):
    with open(params_file) as file:
        params = json.load(file)
    script = os.path.join(sptnet, f"SPTnet_{step}.py")
    if not os.path.isfile(script):
        sys.exit(f"SPTnet is not installed: {script} does not exist.")
    os.environ["MPLBACKEND"] = "Agg"
    sys.path.insert(0, sptnet)
    sys.argv = [script]

    if step == "training":
        folder = params["path_saved_model"]
        # SPTnet appends "optimizer_stat", "training_log.txt" and "learning curve" to this path.
        model = os.path.join(folder, params["save_model_name"])
        if os.path.exists(model):
            sys.exit(f"{model} already exists. Choose another model name.")
        files = training_files(params)
        os.makedirs(folder, exist_ok=True)
        answer_dialogs(folder, [files])
        rate, momentum = params["learning_rate"], params["momentum"]
        sys.argv += ["--batch-size", str(params["batch_size"]), "--learning-rate", str(rate)]

        import numpy
        import torch

        numpy.random.seed(SEED)
        torch.manual_seed(SEED)
        fix_settings(
            {
                "path_saved_model": model,
                "num_queries": params["num_queries"],
                "momentum": momentum,
            }
        )
        choose_optimizer(params["optimizer"], rate, momentum)
    else:
        model, data = params["trained_model_path"], params["test_data_path"]
        for path in (model, data):
            if not os.path.isfile(path):
                sys.exit(f"{path} does not exist.")
        if not data.lower().endswith((".tif", ".tiff")) and describe(data)[1] != INFERENCE_FRAMES:
            sys.exit(f"SPTnet needs videos of {INFERENCE_FRAMES} frames for inference.")
        answer_dialogs(None, [model, (data,)])

        import torch

        on_gpu = params.get("use_gpu", True) and torch.cuda.is_available()
        print(f"Applying {model} to {data} on the {'GPU' if on_gpu else 'CPU'}", flush=True)
        if not on_gpu:
            run_on_cpu(os.path.join(sptnet, "SPTnet_toolbox.py"), "SPTnet_toolbox")
            run_on_cpu(script, "__main__")
            print("The inference has finished.", flush=True)
            return

    runpy.run_path(script, init_globals={"open": open_and_show}, run_name="__main__")
    print(f"The {step} has finished.", flush=True)


if __name__ == "__main__":
    main(*sys.argv[1:])
