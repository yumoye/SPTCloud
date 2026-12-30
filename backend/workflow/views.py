import io
import re
import uuid
import zipfile

from django.conf import settings
from django.http import HttpResponse
from rest_framework import serializers
from rest_framework.decorators import api_view, authentication_classes, permission_classes
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.response import Response

from accounts.models import Task
from accounts.permissions import may_run_tasks

from . import jobs, monitoring, queue, storage
from .parameters import (
    SimulationParameters,
    TrainingParameters,
    simulation_defaults,
    training_defaults,
)
from .remote import run_tool

SAFE_NAME = re.compile(r"^[^/\\\0]+$")


# --- Helpers ----------------------------------------------------------------------------------
def _simulation_params(request) -> dict:
    form = SimulationParameters(data=request.data)
    form.is_valid(raise_exception=True)
    return dict(form.validated_data)


def _training_params(request, step: str) -> dict:
    form = TrainingParameters(data=request.data, context={"step": step})
    form.is_valid(raise_exception=True)
    return dict(form.validated_data)


def _keep_copy(request, step: str, params: dict) -> None:
    """Keep each submitted configuration in S3, so that a run can be repeated later."""
    if settings.S3_BUCKET:
        name = f"configurations/{request.user.id}/{step}/{uuid.uuid4().hex}.json"
        storage.save_json(name, params)


def _integer(request, name: str, default: int, low: int, high: int) -> int:
    try:
        return min(max(int(request.query_params.get(name, default)), low), high)
    except ValueError:
        raise ValidationError({name: "Enter a whole number."}) from None


# --- Session ----------------------------------------------------------------------------------
@api_view(["GET"])
@authentication_classes([])
@permission_classes([])
def health(request):
    return Response({"status": "ok"})


@api_view(["GET"])
def me(request):
    user = request.user
    return Response(
        {
            "name": str(user),
            "email": user.email,
            "can_run": may_run_tasks(request),
            # Without the table, the website could not show what became of a task.
            "batch": bool(settings.SQS_TASK_QUEUE_URL and settings.DYNAMODB_TASK_TABLE),
        }
    )


@api_view(["GET"])
def defaults(request):
    return Response({"simulation": simulation_defaults(), "training": training_defaults()})


# --- Simulation -------------------------------------------------------------------------------
@api_view(["POST"])
def simulation_start(request):
    params = _simulation_params(request)
    result = jobs.start(jobs.simulation(params))
    _keep_copy(request, "simulation", params)
    return Response(result, status=202)


def _preview_prefix(request, preview_id) -> str:
    return f"previews/{request.user.id}/{preview_id.hex}/"


@api_view(["POST"])
def preview_start(request):
    params = _simulation_params(request)
    preview_id = uuid.uuid4()
    prefix = _preview_prefix(request, preview_id)
    urls = {key: storage.upload_url(prefix + name) for key, name in jobs.PREVIEW_FILES.items()}
    jobs.start(jobs.preview(params, urls))
    return Response({"id": str(preview_id), "state": "running"}, status=202)


@api_view(["GET"])
def preview_detail(request, preview_id):
    """The files appear one by one while the preview program runs."""
    prefix = _preview_prefix(request, preview_id)
    ready = storage.names(prefix)
    if ready >= set(jobs.PREVIEW_FILES.values()):
        state = "finished"  # also while the GPU server is off
    else:
        # Ask for the state first: files uploaded in between are then still counted.
        state = jobs.status("preview")["state"]
        ready = storage.names(prefix)
    return Response(
        {
            "id": str(preview_id),
            "state": state,
            "files": {
                key: storage.download_url(
                    prefix + name, "video/mp4" if name.endswith(".mp4") else "image/png"
                )
                for key, name in jobs.PREVIEW_FILES.items()
                if name in ready
            },
        }
    )


@api_view(["GET"])
def preview_archive(request, preview_id):
    prefix = _preview_prefix(request, preview_id)
    ready = sorted(storage.names(prefix))
    if not ready:
        raise NotFound("This preview has no files yet.")
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:  # PNG and MP4 are compressed already
        for name in ready:
            archive.writestr(name, storage.read(prefix + name))
    return HttpResponse(
        buffer.getvalue(),
        content_type="application/zip",
        headers={"Content-Disposition": 'attachment; filename="simulation_preview.zip"'},
    )


# --- Training, inference, visualization -------------------------------------------------------
def _start_view(step: str, build):
    @api_view(["POST"])
    def view(request):
        params = _training_params(request, step)
        result = jobs.start(build(params))
        _keep_copy(request, step, params)
        return Response(result, status=202)

    return view


training_start = _start_view("training", jobs.training)
inference_start = _start_view("inference", jobs.inference)
visualization_start = _start_view("visualization", jobs.visualization)


@api_view(["PUT"])
def parameters(request, step):
    """Save the parameters on the compute instance without starting anything."""
    if step == "simulation":
        params = _simulation_params(request)
    else:
        params = _training_params(request, step)
    jobs.save_parameters(step, params)
    _keep_copy(request, step, params)
    return Response({"saved": True})


@api_view(["GET"])
def job_status(request, name):
    return Response(jobs.status(name))


@api_view(["POST"])
def job_stop(request, name):
    return Response(jobs.stop(name))


@api_view(["GET"])
def job_log(request, name):
    return Response(jobs.read_log(name, _integer(request, "lines", 200, 1, 2000)))


@api_view(["GET"])
def losses(request):
    return Response(
        run_tool(
            "losses.py",
            {"path": f"{settings.SPTNET['LOG_DIR']}/training-latest.log"},
        )
    )


# --- Data -------------------------------------------------------------------------------------
FILE_KINDS = {
    # SPTnet saves a model without an extension.
    "models": ("MODEL_DIR", ["", ".pth", ".pt"]),
    "testing": ("TESTING_DATA_DIR", [".mat", ".tif", ".tiff"]),
    "inference": ("INFERENCE_DIR", [".mat"]),
}


@api_view(["GET"])
def files(request, kind):
    folder, extensions = FILE_KINDS[kind]
    return Response(
        run_tool("files.py", {"folders": [settings.SPTNET[folder]], "extensions": extensions})
    )


def _dataset_folders() -> list[str]:
    folder = settings.SPTNET["TRAINING_DATA_DIR"]
    # A new deployment has the example of SPTnet in a folder of its own, because a training uses
    # every file in the first folder.
    return [folder, f"{folder}/example"]


@api_view(["GET"])
def datasets(request):
    arguments = {"folders": _dataset_folders(), "extensions": [".mat"]}
    return Response(run_tool("files.py", arguments))


def _dataset_paths(name: str) -> list[str]:
    if not SAFE_NAME.match(name) or not name.lower().endswith(".mat"):
        raise NotFound("Unknown dataset.")
    return [f"{folder}/{name}" for folder in _dataset_folders()]


@api_view(["GET"])
def dataset_detail(request, name):
    return Response(run_tool("dataset.py", {"paths": _dataset_paths(name)}))


@api_view(["GET"])
def dataset_video(request, name, index):
    """Render one simulated video. ``version`` is the file's modification time, for caching."""
    version = _integer(request, "version", 0, 0, 2**40)
    paths = _dataset_paths(name)
    key = f"dataset-videos/{uuid.uuid5(uuid.NAMESPACE_URL, paths[0]).hex}/{version}/{index}.mp4"
    if not (version and storage.exists(key)):
        run_tool(
            "dataset.py",
            {"paths": paths, "index": index, "upload_url": storage.upload_url(key)},
            timeout=60,
        )
    return Response({"url": storage.download_url(key, "video/mp4")})


@api_view(["GET"])
def results(request):
    """Prediction videos that the visualization step produced."""
    arguments = {
        "folders": [settings.SPTNET["RESULT_VIDEO_DIR"]],
        "extensions": [".mp4", ".avi"],
    }
    listing = run_tool("files.py", arguments)
    converted = {f["name"] for f in listing if f["name"].endswith(".mp4")}
    return Response(
        [f for f in listing if f["name"] in converted or f["name"][:-4] + ".mp4" not in converted]
    )


@api_view(["GET"])
def result_video(request, name):
    if not SAFE_NAME.match(name) or not name.lower().endswith((".mp4", ".avi")):
        raise NotFound("Unknown video.")
    version = _integer(request, "version", 0, 0, 2**40)
    path = f"{settings.SPTNET['RESULT_VIDEO_DIR']}/{name}"
    key = f"result-videos/{uuid.uuid5(uuid.NAMESPACE_URL, path).hex}/{version}.mp4"
    if not (version and storage.exists(key)):
        jobs.upload_video(path, storage.upload_url(key))
    return Response({"url": storage.download_url(key, "video/mp4")})


# --- Monitoring -------------------------------------------------------------------------------
@api_view(["GET"])
def gpu(request):
    return Response(monitoring.gpu_status())


@api_view(["GET"])
def infrastructure(request):
    return Response(monitoring.infrastructure(_integer(request, "hours", 8, 1, 72)))


@api_view(["GET"])
def instance(request):
    return Response({"state": monitoring.instance_state()})


@api_view(["POST"])
def instance_start(request):
    return Response({"state": monitoring.start_instance()}, status=202)


# --- Asynchronous tasks (SQS, Lambda, AWS Batch) ------------------------------------------------
class TaskSerializer(serializers.ModelSerializer):
    reason = serializers.SerializerMethodField()

    class Meta:
        model = Task
        exclude = ["user"]

    def get_reason(self, task) -> str | None:
        return getattr(task, "reason", None)


@api_view(["GET", "POST"])
def tasks(request):
    if request.method == "GET":
        queryset = Task.objects.filter(user=request.user).order_by("-created_time")[:100]
        return Response(TaskSerializer(queue.refresh(list(queryset)), many=True).data)
    task_type = request.data.get("task_type")
    config = request.data.get("config")
    if task_type == "simulation":
        form = SimulationParameters(data=config)
    elif task_type in {"training", "inference", "visualization"}:
        form = TrainingParameters(data=config, context={"step": task_type})
    else:
        raise ValidationError({"task_type": "Unknown task type."})
    form.is_valid(raise_exception=True)
    params = dict(form.validated_data)
    return Response(TaskSerializer(queue.submit(request.user, task_type, params)).data, status=201)
