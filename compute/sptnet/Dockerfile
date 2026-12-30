# Training on a GPU and inference on a CPU: Python with PyTorch. Both steps use the same software, so
# the images sptnet:train and sptnet:inference come from this file.
# Build from the root of the repository: docker build -f compute/sptnet/Dockerfile .
FROM pytorch/pytorch:2.7.1-cuda12.6-cudnn9-runtime

ARG SPTNET_REPOSITORY
ARG SPTNET_REVISION
RUN apt-get update \
    && apt-get install -y --no-install-recommends git git-lfs \
    && rm -rf /var/lib/apt/lists/* \
    && pip install --no-cache-dir "numpy<2.3" h5py matplotlib positional-encodings scipy tifffile \
       tqdm "boto3>=1.40,<2"

# git-lfs fetches the CRLB matrix, which the training needs.
RUN git lfs install \
    && git clone "${SPTNET_REPOSITORY}" /opt/SPTnet \
    && cd /opt/SPTnet \
    && git checkout ${SPTNET_REVISION} \
    && git lfs pull \
    && rm -rf .git

COPY backend/workflow/programs /opt/sptcloud/programs
COPY compute/run_task.py compute/workspace.py /opt/sptcloud/
ENV SPTNET_CODE=/opt/SPTnet MPLBACKEND=Agg
ENTRYPOINT ["python", "-u", "/opt/sptcloud/run_task.py"]
