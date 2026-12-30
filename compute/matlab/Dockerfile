# Simulation and visualization: MATLAB with the Statistics and Machine Learning Toolbox.
# Build from the root of the repository: docker build -f compute/matlab/Dockerfile .
# The image holds no license. MLM_LICENSE_FILE names the license server when a job starts.
ARG MATLAB_RELEASE=R2025b
FROM mathworks/matlab-deps:${MATLAB_RELEASE}-ubuntu22.04

ARG MATLAB_RELEASE
ARG SPTNET_REPOSITORY
ARG SPTNET_REVISION
USER root
RUN apt-get update \
    && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
       ca-certificates git python3 python3-pip wget \
    && rm -rf /var/lib/apt/lists/* \
    && pip3 install --no-cache-dir "boto3>=1.40,<2"

RUN wget -q https://www.mathworks.com/mpm/glnxa64/mpm -O /tmp/mpm \
    && chmod +x /tmp/mpm \
    && (/tmp/mpm install --release=${MATLAB_RELEASE} --destination=/opt/matlab \
          --products MATLAB Statistics_and_Machine_Learning_Toolbox \
        || (cat /tmp/mathworks_root.log; false)) \
    && rm -f /tmp/mpm /tmp/mathworks_root.log \
    && ln -s /opt/matlab/bin/matlab /usr/local/bin/matlab

# The PSF toolbox needs no large files, so git-lfs is not necessary here.
RUN git clone "${SPTNET_REPOSITORY}" /opt/SPTnet \
    && git -C /opt/SPTnet checkout ${SPTNET_REVISION}

COPY backend/workflow/programs /opt/sptcloud/programs
COPY compute/run_task.py compute/workspace.py /opt/sptcloud/
ENV SPTNET_CODE=/opt/SPTnet
ENTRYPOINT ["python3", "-u", "/opt/sptcloud/run_task.py"]
