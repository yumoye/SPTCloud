# SPTCloud

A cloud platform for single-particle tracking with SPTnet. Researchers simulate data, train a model, run
inference and view the results in a web browser. One script deploys all of it to your own AWS account.

## Deploy

You need:

- An AWS account in which you may create IAM roles.
- A terminal with Git, Bash and the AWS CLI, for example
  [AWS CloudShell](https://console.aws.amazon.com/cloudshell/). On Windows, use CloudShell or WSL.
- A [quota](https://us-east-2.console.aws.amazon.com/servicequotas/home/services/ec2/quotas/L-DB2E81BA) of
  at least 32 vCPUs for "Running On-Demand G and VT instances". The approval can take some days.

```sh
git clone https://github.com/yumoye/SPTCloud
cd SPTCloud
cp config.example.env config.env      # fill in the two required settings, see below
./deploy.sh
```

| Setting in `config.env` | Value |
| --- | --- |
| `TASK_RUNNER_EMAILS` | Your email address |
| `SPTNET_REPOSITORY` | The Git address of SPTnet, which is third-party software. It is in the [SPTnet article](https://doi.org/10.1101/2025.02.04.636521) |

The first run takes about 45 minutes and prints the address of your website. If it stops, run it again. Run it
again to update, too.

The platform costs about 120 USD a month, and more while tasks run
([estimate](docs/deployment.md#cost)).

## MATLAB license

Training and inference work without MATLAB. Simulation and visualization need your own license, which this
repository does not include. Add it after the deployment: [steps](docs/deployment.md#matlab-license).

## Delete

```sh
./destroy.sh
```

This deletes the whole deployment, with **all data, models, results and user accounts**. Copy what you need
first.

## More

- [Deployment guide](docs/deployment.md): license, cost, problems
- [How it works](docs/architecture.md): architecture, local demo, development
- [Deployment on your own servers](docs/manual-deployment.md)

## License

[MIT](LICENSE). Parts are adapted from SPTnet: [NOTICE](backend/workflow/programs/NOTICE).
