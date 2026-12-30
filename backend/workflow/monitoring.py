from datetime import UTC, datetime, timedelta

from django.conf import settings

from . import aws
from .errors import Conflict, NotConfigured
from .remote import run_script

GPU_FIELDS = {
    "index": "index",
    "name": "name",
    "utilization": "utilization.gpu",
    "memory_used": "memory.used",
    "memory_total": "memory.total",
    "temperature": "temperature.gpu",
    "power": "power.draw",
    "power_limit": "power.limit",
}


def _number(text: str):
    try:
        return float(text)
    except ValueError:  # nvidia-smi prints [N/A] for values a GPU does not report
        return None


def gpu_status() -> dict:
    """Current GPU readings from NVIDIA-SMI. Memory is in MiB, power in W, temperature in °C."""
    output = run_script(
        "IMDS=http://169.254.169.254/latest\n"
        'TOKEN="$(curl -sf -m 2 -X PUT $IMDS/api/token'
        " -H 'X-aws-ec2-metadata-token-ttl-seconds: 60' || true)\"\n"
        'echo "TYPE=$(curl -sf -m 2 -H "X-aws-ec2-metadata-token: $TOKEN"'
        ' $IMDS/meta-data/instance-type || true)"\n'
        "if command -v nvidia-smi > /dev/null; then\n"
        f"  nvidia-smi --query-gpu={','.join(GPU_FIELDS.values())} --format=csv,noheader,nounits\n"
        "fi\n",
        comment="SPTCloud GPU status",
    )
    instance_type, gpus = "", []
    for line in output.splitlines():
        if line.startswith("TYPE="):
            instance_type = line[5:].strip()
            continue
        parts = [part.strip() for part in line.split(",")]
        if len(parts) != len(GPU_FIELDS):
            continue
        row = dict(zip(GPU_FIELDS, parts, strict=True))
        gpus.append({k: v if k == "name" else _number(v) for k, v in row.items()})
    return {
        "time": datetime.now(UTC).isoformat(),
        "instance_type": instance_type or None,
        "gpus": gpus,
    }


INFRASTRUCTURE_METRICS = [
    "CPUUtilization",
    "NetworkIn",
    "NetworkOut",
    "DiskReadOps",
    "DiskWriteOps",
]


def _instance_id() -> str:
    if not settings.SPTNET["INSTANCE_ID"]:
        raise NotConfigured("No compute instance is configured (COMPUTE_INSTANCE_ID).")
    return settings.SPTNET["INSTANCE_ID"]


def instance_state() -> str:
    """The word of EC2: pending, running, stopping, stopped and so on."""
    statuses = aws.client("ec2").describe_instance_status(
        InstanceIds=[_instance_id()], IncludeAllInstances=True
    )["InstanceStatuses"]
    return statuses[0]["InstanceState"]["Name"] if statuses else "unknown"


def start_instance() -> str:
    state = instance_state()
    if state in {"pending", "running"}:
        return state
    if state != "stopped":
        raise Conflict("The GPU server is still shutting down. Try again in a minute.")
    answer = aws.client("ec2").start_instances(InstanceIds=[_instance_id()])
    return answer["StartingInstances"][0]["CurrentState"]["Name"]


def infrastructure(hours: int) -> dict:
    """The state of the compute instance and its CloudWatch metrics."""
    instance_id = _instance_id()
    end = datetime.now(UTC)
    answer = aws.client("cloudwatch").get_metric_data(
        StartTime=end - timedelta(hours=hours),
        EndTime=end,
        ScanBy="TimestampAscending",
        MetricDataQueries=[
            {
                "Id": f"m{i}",
                "MetricStat": {
                    "Metric": {
                        "Namespace": "AWS/EC2",
                        "MetricName": metric,
                        "Dimensions": [{"Name": "InstanceId", "Value": instance_id}],
                    },
                    "Period": 300,
                    "Stat": "Average",
                },
            }
            for i, metric in enumerate(INFRASTRUCTURE_METRICS)
        ],
    )
    series = {item["Id"]: item for item in answer["MetricDataResults"]}
    return {
        "instance_state": instance_state(),
        "metrics": {
            metric: [
                {"time": time.isoformat(), "value": value}
                for time, value in zip(
                    series[f"m{i}"]["Timestamps"], series[f"m{i}"]["Values"], strict=True
                )
            ]
            if f"m{i}" in series
            else []
            for i, metric in enumerate(INFRASTRUCTURE_METRICS)
        },
    }
