import subprocess

import h5py
import numpy as np
import pytest
from scipy.io import savemat

VIDEOS, FRAMES, HEIGHT, WIDTH = 3, 5, 16, 20


@pytest.fixture
def data(sptnet):
    """The array as MATLAB sees it: height x width x frames x videos."""
    folder = sptnet / "trainingdata"
    folder.mkdir()
    array = np.zeros((HEIGHT, WIDTH, FRAMES, VIDEOS), dtype=np.float32)
    array[2, 15, :, 1] = 100  # a bright pixel at row 2, column 15 of the second video
    savemat(folder / "old.mat", {"timelapsedata": array})
    with h5py.File(folder / "new.mat", "w") as file:
        file["timelapsedata"] = array.T
    return folder


@pytest.mark.parametrize("name", ["old.mat", "new.mat"])
def test_dataset(api, data, tmp_path, name):
    assert {f["name"] for f in api.get("/api/datasets/").data} == {"old.mat", "new.mat"}
    shape = api.get(f"/api/datasets/{name}/").data
    assert shape == {"videos": VIDEOS, "frames": FRAMES, "height": HEIGHT, "width": WIDTH}

    answer = api.get(f"/api/datasets/{name}/videos/1/", {"version": 7})
    assert answer.status_code == 200, answer.data
    path = tmp_path / "bucket" / answer.data["url"].removeprefix("/fake-s3/")
    raw = subprocess.run(
        ["ffmpeg", "-loglevel", "error", "-i", path, "-f", "rawvideo", "-pix_fmt", "gray", "-"],
        capture_output=True,
        check=True,
    ).stdout
    frames = np.frombuffer(raw, np.uint8).reshape(FRAMES, HEIGHT, WIDTH)
    assert np.unravel_index(frames[0].argmax(), frames[0].shape) == (2, 15)


def test_the_example_dataset_is_listed_too(api, data):
    example = data / "example"
    example.mkdir()
    for name, videos in (("example.mat", 7), ("new.mat", 7)):
        with h5py.File(example / name, "w") as file:
            file.create_dataset("timelapsedata", (videos, FRAMES, WIDTH, HEIGHT), "f4")
    paths = {f["name"]: f["path"] for f in api.get("/api/datasets/").data}
    assert set(paths) == {"old.mat", "new.mat", "example.mat"}
    assert paths["new.mat"] == str(data / "new.mat")
    assert api.get("/api/datasets/example.mat/").data["videos"] == 7
    assert api.get("/api/datasets/new.mat/").data["videos"] == VIDEOS


def test_rendered_video_is_reused(api, data, cloud):
    for _ in range(2):
        api.get("/api/datasets/new.mat/videos/0/", {"version": 7})
    assert len(cloud["ssm"].scripts) == 1


def test_video_out_of_range(api, data):
    answer = api.get("/api/datasets/new.mat/videos/3/")
    assert answer.status_code == 502
    assert "Video 4 does not exist; the file has 3" in answer.data["message"]


@pytest.mark.parametrize("name", ["..%2F..%2Fsecret.mat", "notes.txt"])
def test_dataset_names_cannot_leave_the_folder(api, data, name):
    assert api.get(f"/api/datasets/{name}/").status_code == 404


def test_missing_folder_is_an_empty_list(api, sptnet):
    assert api.get("/api/files/models/").data == []


def test_result_video_is_converted(api, sptnet):
    folder = sptnet / "train/videos"
    folder.mkdir(parents=True)
    subprocess.run(
        ["ffmpeg", "-loglevel", "error", "-f", "lavfi", "-i", "testsrc=size=63x64:duration=1"]
        + ["-c:v", "mpeg4", folder / "it's 1.avi"],
        check=True,
    )
    (item,) = api.get("/api/results/").data
    answer = api.get(f"/api/results/{item['name']}/", {"version": item["modified"]})
    assert answer.status_code == 200, answer.data
    assert answer.data["url"].endswith(".mp4")
