# How SPTCloud works

## Parts

| Layer (Fig. 3) | Folder | What it holds |
| --- | --- | --- |
| User interface | `frontend/` | React, TypeScript, Tailwind CSS, shadcn/ui |
| Control plane | `backend/` | Django REST Framework, Gunicorn. Turns parameters into commands |
| | `orchestration/` | Two AWS Lambda functions: task submission and task status |
| Compute plane | `compute/matlab/`, `compute/sptnet/` | Docker images for the four computational modules |
| | `compute/instance/` | The setup of the compute instance, and of its machine image |
| | `compute/license-server/` | MATLAB Network License Manager |
| All of them | `infrastructure/` | AWS CloudFormation templates |

There are two ways to run a task. Both use the same programs and the same files in S3.

```
Researcher -- React (S3, CloudFront) -- load balancer -- Django (EC2, Docker Compose, Nginx, Gunicorn)
                                                            |
      Remote commands (Fig. 4)                              |        Asynchronous tasks (Figs. 5, 6)
      Systems Manager, send_command()  <--------------------+---------------->  SQS -> Lambda
                   |                                                                     |
      Compute instance (EC2, from an AMI)                                AWS Batch, ECS, EC2 Auto Scaling
      MATLAB, PyTorch, SPTnet                                            CPU and GPU instances, images
                   |                                                     from ECR
                   |                                                                     |
                   +------------------>  Amazon S3: datasets, models, results  <---------+
                   +------------------>  Amazon CloudWatch: logs, metrics      <---------+
                   +------------------>  MATLAB Network License Manager        <---------+

Status (Fig. S6):  AWS Batch -> EventBridge -> SNS -> Lambda -> DynamoDB -> Django
```

The components of Table 2 of the article:

| Component | Where |
| --- | --- |
| User interaction: React | `frontend/` |
| Application management: Django, REST API | `backend/`, `infrastructure/web.yaml` |
| Remote command execution: SSM, Boto3 | `backend/workflow/remote.py`, `backend/workflow/jobs.py` |
| Computational resources: Amazon EC2 | `infrastructure/compute.yaml`, `infrastructure/orchestration.yaml` |
| Environment replication: AMI | `compute/instance/setup.sh`, `scripts/aws/create_ami.sh` |
| Environment containerization: Docker | `compute/matlab/Dockerfile`, `compute/sptnet/Dockerfile` |
| Container image management: Amazon ECR | `infrastructure/base.yaml`, `scripts/aws/build.sh` |
| Asynchronous task submission: AWS Lambda | `backend/workflow/queue.py`, `orchestration/submit/` |
| Task orchestration: AWS Batch | `infrastructure/orchestration.yaml`, `compute/run_task.py` |
| Elastic resource management: AWS Batch, ASG | The compute environments in `infrastructure/orchestration.yaml` |
| Task status management: DynamoDB | `infrastructure/storage.yaml`, `orchestration/status/` |
| Centralized data management: Amazon S3 | `infrastructure/storage.yaml`, `compute/workspace.py` |
| Computational monitoring: CloudWatch | `backend/workflow/monitoring.py`, and the log groups `/sptcloud/...` |
| Software licensing: MATLAB Network License Manager | `infrastructure/license.yaml`, `compute/license-server/` |

The four computational modules in AWS Batch (Supplementary Fig. S5):

| Module | Image | Instance | At the same time |
| --- | --- | --- | --- |
| Simulation | `matlab:r2025b` | `c7i.large` | 3 tasks |
| Training | `sptnet:train` | `g5.2xlarge`, one for each task | 5 tasks |
| Inference | `sptnet:inference` | `c7i.large`, without a GPU | 5 tasks |
| Visualization | `matlab:r2025b` | `c7i.large` | 8 tasks |

A `c7i.large` has 2 vCPUs, and AWS Batch reserves at least one for each task, so it holds two tasks. With larger types in
`CPU_INSTANCE_TYPES`, for example `c7i.2xlarge`, more tasks share an instance.

SPTnet asks for a GPU by name. `run_sptnet.py` replaces this for inference on a machine without one; the
model, its weights and the calculation stay the same. With the trained model and the example test data (10
videos), the GPU and the CPU found the same 611 detections, and their positions differed by at most 0.0045
pixels. With one core and the 1650 MiB of the AWS Batch task, this took 17 seconds and 926 MiB. The buttons
of the website use the GPU of the compute instance.

### Remote commands

The backend starts the SPTnet programs through AWS Systems Manager. It writes the parameters to a
JSON file on the compute instance, starts the program in the background, and follows its process and
its log. The buttons of the website work this way. Users sign in with Amazon Cognito, and the backend
checks their token on every request.

SPTnet asks for its folders and files in dialogs, which a server cannot show. The programs in
`backend/workflow/programs/` run it without dialogs, with the parameters of the web page. The
algorithm is unchanged: training and inference run the original scripts, and the MATLAB programs call
the original PSF toolbox. The backend copies these programs to the compute instance at every start, so
there is nothing to install for them. `NOTICE` in that folder holds the MIT license of SPTnet.

### Asynchronous tasks

The part "AWS Batch" on the pages Simulation, Training and Inference submits a task with the values of the
page, and lists the newest tasks with their status. It calls `POST` and `GET /api/tasks/`, and only shows
when the backend has `SQS_TASK_QUEUE_URL` and `DYNAMODB_TASK_TABLE`. The files on the Inference page can only
be chosen while the compute instance runs. To try the whole way with a small simulation, run
`scripts/aws/check.sh --batch`. Without a MATLAB license, try the inference with the example data:
`scripts/aws/check.sh --batch inference`.

### Data

Every minute, the compute instance exchanges its files with `s3://<data bucket>/workspace/`, so results
of AWS Batch appear on the website while the compute instance runs. Files that you upload there arrive
as well: test data belongs into `workspace/testingdata/`, and trained models into
`workspace/train/trainedmodel/`. Nothing is deleted on either side.

When the compute instance and AWS Batch write a file of the same name, both versions stay. The one that
reached S3 first keeps the name. The other one gets the ID of its Batch task, or the time of its last
change, at the end of its name, for example `resultExample_testdata_task_1a2b3c4d5e6f.mat`. The bucket also
keeps replaced and deleted files for 30 days, as older versions. Give trainings that run at the same time
different model names.

### Machine image

`scripts/aws/create_ami.sh` saves the finished compute instance as an AMI. With its ID in
`COMPUTE_AMI_ID`, the next compute instance is ready in minutes. A change of this ID, or of
`COMPUTE_DISK_GIB`, replaces the compute instance of a running deployment. Its data comes back from S3,
but a license for one machine must be activated again, because the Host ID changes.

## Pages

- **Simulation**: optics, Zernike coefficients and dataset size, with a preview of the PSF and of one
  video. The defaults are those of Supplementary Table S1. Each simulation has its own random seed, and
  every file it makes has this number in the variable `seed`. The same `seed` in the parameters of a
  request to the backend makes the same videos again, with the same version of the programs and of MATLAB.
- **Data Explorer**: two videos of a simulated dataset, next to each other.
- **Training**: the training parameters, with GPU metrics and loss curves.
- **Inference**: inference and visualization with a trained model, and the prediction videos.
- **Overview**: the workflow, and CloudWatch metrics of the GPU instance.

## Look at it without AWS

```sh
cd frontend
npm ci
npm run dev:demo
```

This version uses built-in example data, which is labeled "Illustrative data" everywhere. The
figures of the Supplementary Materials come from it. `scripts/make_demo_media.sh` makes its images
and videos with the simulation program and the default parameters. The loss curves, the GPU metrics
and the results are invented.

## Development

```sh
cd backend
python -m venv .venv && . .venv/bin/activate
pip install -r requirements-dev.txt
export DJANGO_DEBUG=1 AUTH_DISABLED=1      # SQLite, and no sign-in
python manage.py migrate
python manage.py runserver
```

```sh
cd frontend
npm run dev                                # sends /api to http://127.0.0.1:8000
```

Tests need `ffmpeg`, and no AWS account:

```sh
cd backend && pytest
pip install -r tests/requirements.txt && pytest tests      # compute, orchestration, infrastructure
cd frontend && npm test
```

With [GNU Octave](https://octave.org) and a copy of SPTnet, `pytest` also runs the MATLAB programs,
and with PyTorch the inference on the CPU:

```sh
cd backend && SPTNET_CODE=~/SPTnet pytest tests/test_programs.py tests/test_inference_on_cpu.py
```
