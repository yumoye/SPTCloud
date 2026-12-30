"""Runs on the compute instance: describes a simulated dataset, or uploads one of its videos.

MATLAB stores "timelapsedata" as height x width x frames x videos. HDF5 files (MATLAB v7.3) show
the same array in reverse order: videos x frames x width x height.
"""

import base64
import gzip
import json
import os
import shutil
import subprocess
import sys
import tempfile

import numpy as np

VARIABLE = "timelapsedata"


def load(path, index=None):
    """Return the shape (videos, frames, height, width), and one video (frames, height, width)."""
    try:
        import h5py

        file = h5py.File(path, "r")
    except OSError:
        file = None
    if file is not None:
        with file:
            if VARIABLE not in file:
                raise ValueError(f"The file has no variable named {VARIABLE}")
            data = file[VARIABLE]
            dims = (1,) * (4 - data.ndim) + data.shape
            videos, frames, width, height = dims
            video = None
            if index is not None:
                check(index, videos)
                video = np.asarray(data[index] if data.ndim == 4 else data).transpose(0, 2, 1)
            return [videos, frames, height, width], video

    from scipy.io import loadmat

    data = loadmat(path, variable_names=[VARIABLE]).get(VARIABLE)
    if data is None:
        raise ValueError(f"The file has no variable named {VARIABLE}")
    data = data.reshape(data.shape + (1,) * (4 - data.ndim))
    height, width, frames, videos = data.shape
    video = None
    if index is not None:
        check(index, videos)
        video = data[:, :, :, index].transpose(2, 0, 1)
    return [videos, frames, height, width], video


def check(index, videos):
    if not 0 <= index < videos:
        raise ValueError(f"Video {index + 1} does not exist; the file has {videos}")


def to_gray(video):
    """Stretch the contrast between the 0.5th and 99.5th percentiles, for display only."""
    video = video.astype(np.float32)
    low, high = np.percentile(video, (0.5, 99.5))
    if not high > low:
        low, high = float(video.min()), float(video.max())
    scaled = np.clip((video - low) / max(high - low, 1e-6), 0, 1)
    return (scaled * 255 + 0.5).astype(np.uint8)


def encode(video, target, fps=10):
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        import imageio_ffmpeg

        ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
    _, height, width = video.shape
    command = [ffmpeg, "-loglevel", "error", "-y", "-f", "rawvideo", "-pix_fmt", "gray"]
    command += ["-s", f"{width}x{height}", "-r", str(fps), "-i", "-"]
    # H.264 needs even dimensions.
    command += ["-vf", "pad=ceil(iw/2)*2:ceil(ih/2)*2", "-c:v", "libx264", "-crf", "16"]
    command += ["-pix_fmt", "yuv420p", "-movflags", "+faststart", target]
    subprocess.run(command, input=np.ascontiguousarray(video).tobytes(), check=True)


def main(arguments):
    index = arguments.get("index")
    paths = arguments["paths"]  # the first one that exists
    path = next((path for path in paths if os.path.exists(path)), paths[0])
    shape, video = load(path, index)
    if index is not None:
        handle, target = tempfile.mkstemp(suffix=".mp4")
        os.close(handle)
        try:
            encode(to_gray(video), target)
            subprocess.run(["curl", "-fsS", "-T", target, arguments["upload_url"]], check=True)
        finally:
            os.unlink(target)
    videos, frames, height, width = map(int, shape)
    return {"videos": videos, "frames": frames, "height": height, "width": width}


if __name__ == "__main__":
    try:
        answer = {"data": main(json.loads(base64.b64decode(sys.argv[1])))}
    except Exception as error:
        answer = {"error": f"{type(error).__name__}: {error}"}
    print(base64.b64encode(gzip.compress(json.dumps(answer).encode())).decode())
