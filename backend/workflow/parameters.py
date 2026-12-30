"""Scientific parameters: defaults, validation, and the JSON files the algorithms read.

The defaults are those of Supplementary Table S1 of the SPTCloud article. The files in "programs"
read the values by these names.
"""

import posixpath
import re

from django.conf import settings
from rest_framework import serializers

ZERNIKE_TERMS = 3


class RangeField(serializers.Field):
    """A closed interval, as [low, high]."""

    default_error_messages = {"invalid": "Enter a lower and an upper limit, in that order."}

    def __init__(self, *, min_value=0, max_value=1_000_000, **kwargs):
        super().__init__(**kwargs)
        self.min_value, self.max_value = min_value, max_value

    def to_internal_value(self, data):
        if not isinstance(data, list) or len(data) != 2:
            self.fail("invalid")
        if any(isinstance(v, bool) or not isinstance(v, int | float) for v in data):
            self.fail("invalid")
        low, high = data
        if not self.min_value <= low <= high <= self.max_value:
            self.fail("invalid")
        return [low, high]

    def to_representation(self, value):
        return value


class ComputePathField(serializers.CharField):
    """An absolute path on the compute instance that stays inside the SPTnet folder."""

    default_error_messages = {"outside": "The path must be inside {root}."}

    def to_internal_value(self, data):
        value = super().to_internal_value(data)
        root = settings.SPTNET["ROOT"]
        normal = posixpath.normpath(value)
        if "\0" in value or not (normal == root or normal.startswith(f"{root}/")):
            self.fail("outside", root=root)
        return normal + ("/" if value.endswith("/") else "")


def _positive(high):
    return {"min_value": 1e-9, "max_value": high}


class SimulationParameters(serializers.Serializer):
    NA = serializers.FloatField(**_positive(2))
    Lambda = serializers.FloatField(**_positive(5))
    RefractiveIndex = serializers.FloatField(min_value=1, max_value=3)
    nMed = serializers.FloatField(min_value=1, max_value=3)
    OTFscale_SigmaX = serializers.FloatField(min_value=0, max_value=100)
    OTFscale_SigmaY = serializers.FloatField(min_value=0, max_value=100)
    Pixelsize = serializers.FloatField(**_positive(10))
    PSFsize = serializers.IntegerField(min_value=16, max_value=1024)
    Photon_Range = RangeField()
    Bg_Range = RangeField()
    Perlin_Bg_Range = RangeField()
    Zernike_Phase = serializers.ListField(
        child=serializers.FloatField(), min_length=ZERNIKE_TERMS, max_length=ZERNIKE_TERMS
    )
    Zernike_Magnitude = serializers.ListField(
        child=serializers.FloatField(), min_length=ZERNIKE_TERMS, max_length=ZERNIKE_TERMS
    )
    Num_file = serializers.IntegerField(min_value=1, max_value=10_000)
    Videos_per_file = serializers.IntegerField(min_value=1, max_value=100_000)
    Frames = serializers.IntegerField(min_value=2, max_value=5_000)
    Image_dims = serializers.IntegerField(min_value=8, max_value=1024)
    Max_particles = serializers.IntegerField(min_value=1, max_value=1_000)
    # Optional, to repeat a run. The website does not send it, so every run gets another seed.
    seed = serializers.IntegerField(min_value=0, max_value=2**32 - 1, required=False)

    def validate(self, values):
        if values["NA"] >= values["RefractiveIndex"]:
            raise serializers.ValidationError(
                {"NA": "The numerical aperture must be smaller than the refractive index."}
            )
        if values["PSFsize"] % 2:
            raise serializers.ValidationError({"PSFsize": "The PSF size must be even."})
        if values["Image_dims"] > values["PSFsize"]:
            raise serializers.ValidationError(
                {"Image_dims": "The image cannot be larger than the PSF size."}
            )
        if not any(values["Zernike_Magnitude"]):
            raise serializers.ValidationError(
                {"Zernike_Magnitude": "One magnitude must differ from 0, or the PSF is empty."}
            )
        return values


class TrainingParameters(serializers.Serializer):
    training_data_path = ComputePathField()
    path_saved_model = ComputePathField()
    save_model_name = serializers.RegexField(re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,99}$"))
    momentum = serializers.FloatField(min_value=0, max_value=1)
    learning_rate = serializers.FloatField(**_positive(10))
    batch_size = serializers.IntegerField(min_value=1, max_value=4096)
    image_size = serializers.IntegerField(min_value=8, max_value=1024)
    number_of_frame = serializers.IntegerField(min_value=2, max_value=5_000)
    num_queries = serializers.IntegerField(min_value=1, max_value=1_000)
    optimizer = serializers.ChoiceField(choices=["AdamW", "Adam", "SGD"])
    use_gpu = serializers.BooleanField()
    # Inference and visualization. They stay empty until a model has been trained.
    trained_model_path = ComputePathField(allow_blank=True)
    test_data_path = ComputePathField(allow_blank=True)
    test_data_file = ComputePathField(allow_blank=True)
    inference_output_file = ComputePathField(allow_blank=True)
    number_of_test_videos = serializers.IntegerField(min_value=1, max_value=1_000)

    # The fields each step needs, by name.
    REQUIRED = {
        "inference": ["trained_model_path", "test_data_path"],
        "visualization": ["test_data_file", "inference_output_file"],
    }

    def validate(self, values):
        missing = [f for f in self.REQUIRED.get(self.context.get("step"), []) if not values[f]]
        if missing:
            raise serializers.ValidationError({f: "Select a file first." for f in missing})
        if self.context.get("step") == "training" and not values["use_gpu"]:
            raise serializers.ValidationError({"use_gpu": "SPTnet trains on a GPU only."})
        return values


def simulation_defaults() -> dict:
    return {
        "NA": 1.49,
        "Lambda": 0.69,
        "RefractiveIndex": 1.518,
        "nMed": 1.33,
        "OTFscale_SigmaX": 0.95,
        "OTFscale_SigmaY": 0.95,
        "Pixelsize": 0.157,
        "PSFsize": 128,
        "Photon_Range": [300, 10000],
        "Bg_Range": [1, 50],
        "Perlin_Bg_Range": [1, 50],
        "Zernike_Phase": [0] * ZERNIKE_TERMS,
        "Zernike_Magnitude": [1] + [0] * (ZERNIKE_TERMS - 1),
        "Num_file": 100,
        "Videos_per_file": 1000,
        "Frames": 30,
        "Image_dims": 64,
        "Max_particles": 10,
    }


def training_defaults() -> dict:
    sptnet = settings.SPTNET
    return {
        "training_data_path": f"{sptnet['TRAINING_DATA_DIR']}/",
        "path_saved_model": f"{sptnet['MODEL_DIR']}/",
        "save_model_name": "SPTnet_v1",
        "momentum": 0.9,
        "learning_rate": 0.0001,
        "batch_size": 24,
        "image_size": 64,
        "number_of_frame": 30,
        "num_queries": 30,
        "optimizer": "AdamW",
        "use_gpu": True,
        "trained_model_path": "",
        "test_data_path": "",
        "test_data_file": "",
        "inference_output_file": "",
        "number_of_test_videos": 6,
    }
