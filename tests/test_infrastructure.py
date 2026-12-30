"""The templates are valid, and agree with the SPTCloud article and with each other."""

import re
import subprocess

import pytest
from cfnlint.decode import cfn_yaml
from conftest import ROOT

TEMPLATES = sorted((ROOT / "infrastructure").glob("*.yaml"))


def template(name):
    return cfn_yaml.load(str(ROOT / "infrastructure" / f"{name}.yaml"))


def test_cfn_lint():
    # W3002, W1101: "aws cloudformation package" replaces local paths and YAML aliases.
    done = subprocess.run(
        ["cfn-lint", "--ignore-checks", "W3002", "W1101", "--", *map(str, TEMPLATES)],
        capture_output=True,
        text=True,
    )
    assert done.returncode == 0, done.stdout


def test_nested_stacks_get_the_parameters_they_ask_for():
    main = template("main")
    for name, resource in main["Resources"].items():
        properties = resource["Properties"]
        nested = template(properties["TemplateURL"].removesuffix(".yaml"))
        given = set(properties.get("Parameters", {}))
        required = {k for k, v in nested.get("Parameters", {}).items() if "Default" not in v}
        assert given == required, name
    # Every output that main.yaml uses exists.
    text = (ROOT / "infrastructure/main.yaml").read_text()
    for stack, output in re.findall(r"!GetAtt (\w+)\.Outputs\.(\w+)", text):
        url = main["Resources"][stack]["Properties"]["TemplateURL"]
        assert output in template(url.removesuffix(".yaml"))["Outputs"], (stack, output)


def test_every_parameter_of_the_main_stack_is_set_by_deploy_sh():
    script = (ROOT / "deploy.sh").read_text()
    for name in template("main")["Parameters"]:
        assert f'"{name}=' in script, name


def test_resources_of_supplementary_figure_s5():
    """The article fixes these values. Change them only together with the article."""
    limits = template("orchestration")["Mappings"]["Limit"]
    assert {step: value["Tasks"] for step, value in limits.items()} == {
        "simulation": 3,
        "training": 5,
        "inference": 5,
        "visualization": 8,
    }
    resources = template("orchestration")["Resources"]
    queues = str(resources["Submit"]["Properties"]["Environment"]["Variables"]["BATCH_RESOURCES"])
    for step in limits:
        gpu = step == "training"  # simulation, inference and visualization run on the CPU
        assert f'"{step}": {{"queue": "${{{"Gpu" if gpu else "Cpu"}Queue}}"' in queues
        container = resources[f"{step.title()}Definition"]["Properties"]["ContainerProperties"]
        types = {item["Type"] for item in container["ResourceRequirements"]}
        assert ("GPU" in types) == gpu, step
    settings = (ROOT / "config.example.env").read_text()
    for line in (
        "CPU_INSTANCE_TYPES=c7i.large",
        "GPU_INSTANCE_TYPES=g5.2xlarge",
        "MATLAB_RELEASE=R2025b",
        "COMPUTE_INSTANCE_TYPE=g5.4xlarge",
    ):
        assert line in settings.splitlines()
    license_server = template("license")["Resources"]["Instance"]["Properties"]
    assert license_server["InstanceType"] == "t3.micro"


def test_image_names_of_supplementary_figure_s5():
    resources = template("orchestration")["Resources"]
    images = {
        "simulation": "matlab:${MatlabTag}",
        "training": "sptnet:train",
        "inference": "sptnet:inference",
        "visualization": "matlab:${MatlabTag}",
    }
    for step, image in images.items():
        container = resources[f"{step.title()}Definition"]["Properties"]["ContainerProperties"]
        assert container["Image"] == {"Fn::Sub": f"${{Registry}}/{image}"}
    # The tag has small letters in the figure: matlab:r2025b
    done = subprocess.run(
        ["bash", "-c", f"MATLAB_RELEASE=R2025b; {tag_line()}; echo $MATLAB_TAG"],
        capture_output=True,
        text=True,
    )
    assert done.stdout == "r2025b\n"


def tag_line():
    lines = (ROOT / "scripts/aws/common.sh").read_text().splitlines()
    return next(line for line in lines if line.startswith("MATLAB_TAG=")).split("  #")[0]


@pytest.mark.parametrize("step", ["simulation", "training", "inference", "visualization"])
def test_containers_use_the_paths_of_the_backend(step):
    """The parameters hold absolute paths, so both compute paths need the same root folder."""
    definition = template("orchestration")["Resources"][f"{step.title()}Definition"]
    environment = {
        item["Name"]: item["Value"]
        for item in definition["Properties"]["ContainerProperties"]["Environment"]
    }
    assert environment["TASK_TYPE"] == step
    web = (ROOT / "infrastructure/web.yaml").read_text()
    assert f"SPTNET_ROOT={environment['SPTNET_ROOT']}\n" in web
    assert (
        "BASE=/opt/sptcloud\nROOT=$BASE/workspace\n"
        in (ROOT / "compute/instance/setup.sh").read_text()
    )


def test_backend_settings_exist():
    """Each variable that web.yaml writes into .env is one that .env.example explains."""
    block = (ROOT / "infrastructure/web.yaml").read_text().split("- |\n", 1)[1].split("- Host:")[0]
    known = (ROOT / ".env.example").read_text()
    for name in re.findall(r"^\s+([A-Z][A-Z0-9_]+)=", block, re.M):
        assert name == "BACKEND_IMAGE" or f"\n{name}=" in known, name


def test_nothing_belongs_to_one_account():
    files = subprocess.run(
        ["git", "ls-files", "-co", "--exclude-standard"], cwd=ROOT, capture_output=True, text=True
    ).stdout.split("\n")
    for name in files:
        path = ROOT / name
        if path.suffix in {".yaml", ".sh", ".py", ".md", ".env", ".example"} and path.is_file():
            text = path.read_text()
            assert not re.search(r"arn:aws:[a-z0-9]+:[a-z0-9-]*:\d{12}", text), name
            assert not re.search(r"\bAKIA[A-Z0-9]{16}\b", text), name


def test_sptnet_repository_reaches_every_download():
    """config.env names the repository of SPTnet, and deploy.sh passes it on in source.zip."""
    assert "\nSPTNET_REPOSITORY=\n" in (ROOT / "config.example.env").read_text()
    assert "--add-file=.build/sptnet.env" in (ROOT / "deploy.sh").read_text()
    for name in ("compute/instance/setup.sh", "scripts/aws/build.sh"):
        assert "sptnet.env" in (ROOT / name).read_text(), name
    for name in (
        "compute/instance/setup.sh",
        "compute/matlab/Dockerfile",
        "compute/sptnet/Dockerfile",
        "compute/matlab-runtime/compile.sh",
    ):
        assert re.search(r'git clone (-q )?"\$\{?SPTNET_REPOSITORY\}?"', (ROOT / name).read_text()), name
