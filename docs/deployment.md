# Deployment guide

Start with the [README](../README.md). This page covers the options and the problems.

## After the first run

- `scripts/aws/check.sh` shows when the compute instance is ready. It installs its software after `deploy.sh`
  ends.
- You can try inference at once, with the example data and models of SPTnet.
- To try training, set the training dataset path to `/opt/sptcloud/workspace/trainingdata/example/`.
- To change a setting, edit `config.env` and run `./deploy.sh` again. The file explains each setting.
- To update the programs on an existing compute instance, also run `bash /opt/sptcloud/apply.sh` there, in
  Session Manager.

## MATLAB license

Only simulation and visualization need MATLAB. Choose one way:

| You have | Do this |
| --- | --- |
| A network license | Run `scripts/aws/set_license.sh` to see the Host ID of the license server. Activate the license for it, then run `scripts/aws/set_license.sh server license.lic` |
| Your own license server that AWS can reach | Set `LICENSE_SERVER=port@host` in `config.env` and run `./deploy.sh` |
| A license for one machine | Set `LICENSE_SERVER=none`, and `MATLAB_RELEASE` to the release of the license, before the first deployment. Activate the license for the Host ID of the compute instance and the user `root`, then run `scripts/aws/set_license.sh compute license.lic`. It does not work in AWS Batch |
| No license on AWS | [Compile the programs](#without-a-license-server) |

Check that your license permits use on a server, and by everybody in `TASK_RUNNER_EMAILS`. A license for an
individual is for that person only.

### Without a license server

AWS Batch can run compiled programs with the free MATLAB Runtime. Only the compilation needs a license: MATLAB
R2023a on Linux, with MATLAB Compiler and the Statistics and Machine Learning Toolbox.

1. Run `compute/matlab-runtime/compile.sh`.
2. Read the license of the MATLAB Runtime. If you accept it, set in `config.env`:

   ```sh
   MATLAB_IN_BATCH=runtime
   AGREE_TO_MATLAB_RUNTIME_LICENSE=yes
   LICENSE_SERVER=none
   ```

3. Run `./deploy.sh`.

Compile again after a change of the MATLAB programs. The website buttons that use the compute instance still
need MATLAB with a license.

### Memory of the MATLAB tasks

If the website says "The program was killed. It probably needed more memory than the task has.", set more memory
in `config.env`, run `./deploy.sh`, and submit the task again:

| Setting | Effect |
| --- | --- |
| `MATLAB_TASK_MEMORY=1850` | The default. Two tasks share a `c7i.large`. Enough for 1000 videos in a file with the default parameters |
| `MATLAB_TASK_MEMORY=3700` | About the most for a `c7i.large`, with one MATLAB task |
| `MATLAB_TASK_MEMORY=7000` and `CPU_INSTANCE_TYPES=c7i.xlarge` | For even larger data |

## Cost

Estimates from list prices in us-east-2, without tax. Check them with the
[AWS Pricing Calculator](https://calculator.aws/).

| What | About |
| --- | --- |
| Always: network, load balancer, web instance, license server, disks | 120 USD a month |
| Compute instance `g5.4xlarge`, only while it runs | 1.60 USD an hour |
| AWS Batch: `g5.2xlarge` for training, only while a task runs | 1.20 USD an hour |
| AWS Batch: `c7i.large` for simulation, inference and visualization, only while a task runs | 0.10 USD an hour |
| Data in S3 | 2.30 USD a month for 100 GB |

The compute instance stops after 30 minutes without a task. People in `TASK_RUNNER_EMAILS` can start it on the
website.

## Only the images

```sh
./deploy.sh images
```

This builds only the Docker images, in private repositories of Amazon ECR. `TASK_RUNNER_EMAILS` can stay empty, but
`SPTNET_REPOSITORY` cannot.

| Image (Fig. S5) | Module |
| --- | --- |
| `sptcloud/matlab:r2025b` | Simulation and visualization |
| `sptcloud/sptnet:train` | Training on a GPU |
| `sptcloud/sptnet:inference` | Inference on a CPU |

Keep the repositories private, because one image holds MATLAB. It holds no license, and needs a license server
with a license that covers MATLAB R2025b.

## If something fails

| Problem | What to do |
| --- | --- |
| `deploy.sh` stops | Run it again. It continues where it was |
| It stops again at step 1 or 3 | Read the events of the stacks `sptcloud...` in the CloudFormation console |
| `InsufficientInstanceCapacity` | Try again later, or choose another type in `config.env`, for example `COMPUTE_INSTANCE_TYPE=g5.2xlarge` |
| A build fails | `aws logs tail /sptcloud/build --since 3h` |
| The backend does not answer | Connect to the instance "sptcloud web" with Session Manager, and read `/var/log/sptcloud-setup.log` |
| The compute instance is not ready | Run `scripts/aws/check.sh`. To repeat the setup, run `bash /opt/sptcloud/apply.sh` there in Session Manager |
| A task in AWS Batch fails | The website shows the reason. For more: `aws logs tail /sptcloud/batch --since 1d`, or `/sptcloud/submit` for the submission |
| A task in AWS Batch stays "queued" | The quota for G instances is used up, or the instance type is not available at the moment |

## What has been tested

In December 2026, in a real AWS account:

- **Tested:** deployment, update and deletion; the website; training and inference from the website and in AWS
  Batch; simulation and visualization in AWS Batch with the MATLAB Runtime.
- **Not tested on AWS yet:** a MATLAB license on the license server or the compute instance, your own domain,
  `create_ami.sh`, the automatic stop after 30 minutes, the copy of the example files at the first start, and the
  AWS Batch buttons of the website after signing in.
