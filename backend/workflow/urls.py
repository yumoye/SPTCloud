from django.urls import path, register_converter

from . import views


def _choice(name: str, *values: str):
    """A path converter that accepts only the given words."""
    converter = type(
        f"{name.title()}Converter",
        (),
        {
            "regex": "|".join(values),
            "to_python": lambda self, value: value,
            "to_url": lambda self, value: value,
        },
    )
    register_converter(converter, name)


_choice("step", "simulation", "training", "inference", "visualization")
_choice("job", "simulation", "preview", "training", "inference", "visualization")
_choice("kind", *views.FILE_KINDS)

urlpatterns = [
    path("health/", views.health),
    path("me/", views.me),
    path("parameters/", views.defaults),
    path("parameters/<step:step>/", views.parameters),
    # Tasks on the compute instance
    path("simulation/start/", views.simulation_start),
    path("preview/start/", views.preview_start),
    path("training/start/", views.training_start),
    path("inference/start/", views.inference_start),
    path("visualization/start/", views.visualization_start),
    path("<job:name>/status/", views.job_status),
    path("<job:name>/stop/", views.job_stop),
    path("<job:name>/log/", views.job_log),
    path("preview/<uuid:preview_id>/", views.preview_detail),
    path("preview/<uuid:preview_id>/archive/", views.preview_archive),
    path("training/losses/", views.losses),
    # Data
    path("files/<kind:kind>/", views.files),
    path("datasets/", views.datasets),
    path("datasets/<str:name>/", views.dataset_detail),
    path("datasets/<str:name>/videos/<int:index>/", views.dataset_video),
    path("results/", views.results),
    path("results/<str:name>/", views.result_video),
    # Monitoring
    path("monitoring/gpu/", views.gpu),
    path("monitoring/infrastructure/", views.infrastructure),
    path("instance/", views.instance),
    path("instance/start/", views.instance_start),
    # Asynchronous submission to AWS Batch
    path("tasks/", views.tasks),
]
