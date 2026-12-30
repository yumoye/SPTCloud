# Deployment without the templates

`deploy.sh` does all of this. Follow these steps only to use servers that you already have.

## 1. AWS resources

1. In AWS Secrets Manager, create one secret for Django with the key `secret_key`, and one for the database with
   the keys `username` and `password`. Use random values.
2. Create an empty MySQL database.
3. Create a Cognito user pool with a public app client, without a secret. Users sign in and sign up with their
   email address, and verify it with a code. Require only the attribute `email`.
4. For Google or GitHub sign-in, add them to the user pool as identity providers. Allow
   `https://<your domain>/login` as callback and sign-out URL. The provider must pass on `email_verified` for its
   users to run tasks.
5. Give the role of the web instance these permissions:

   | On | Permissions |
   | --- | --- |
   | Both secrets | `secretsmanager:GetSecretValue` |
   | The GPU instance | `ssm:SendCommand`, `ssm:GetCommandInvocation`, `ec2:DescribeInstanceStatus`, `ec2:StartInstances` |
   | The bucket | `s3:GetObject`, `s3:PutObject`, `s3:ListBucket` |
   | Metrics | `cloudwatch:GetMetricData` |
   | The queue, if you use it | `sqs:SendMessage` |

## 2. GPU instance

It needs an NVIDIA GPU, the SSM agent, `curl`, `ffmpeg` and `git-lfs`. Then install:

- SPTnet, in the folder `SPTNET_CODE`. Its [article](https://doi.org/10.1101/2025.02.04.636521) names the
  address of the repository:

  ```sh
  git clone <address of the SPTnet repository> ~/SPTnet && cd ~/SPTnet
  git checkout 9cec4296ba633ef1c066fbb3624428983d6ae47c
  git lfs pull
  ```

- Python (`SPTNET_PYTHON`) with PyTorch and these packages:

  ```sh
  pip install "numpy<2.3" h5py matplotlib positional-encodings scipy tifffile tqdm
  ```

- MATLAB with the Statistics and Machine Learning Toolbox, and a license.

## 3. Backend

1. On the web instance, copy `.env.example` to `.env` and fill it in. Write the names of the secrets there, never
   their values. Only people in `TASK_RUNNER_EMAILS` can run tasks.
2. Start the backend and create the tables. Back up an existing database first.

   ```sh
   docker compose up -d --build
   docker compose run --rm web python manage.py migrate
   ```

## 4. Website

1. Copy `frontend/.env.example` to `frontend/.env.production.local` and fill it in. `VITE_SOCIAL_PROVIDERS` names
   the sign-in buttons to show.
2. Run `scripts/deploy_frontend.sh`.
3. In CloudFront, send `/api/*` to the load balancer, without caching and with all headers, and everything else to
   S3. Answer 403 and 404 from S3 with `/index.html`.
