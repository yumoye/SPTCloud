# Simulation and visualization without a MATLAB license: programs from compile.sh, which use the free
# MATLAB Runtime.
# Build from the root of the repository, after compile.sh:
#   docker build -f compute/matlab-runtime/Dockerfile .
# The MATLAB Runtime has its own license. A task only starts with
# AGREE_TO_MATLAB_RUNTIME_LICENSE=yes, which the image does not set.
ARG MATLAB_RUNTIME=r2023a-update-8
FROM containers.mathworks.com/matlab-runtime:${MATLAB_RUNTIME}

USER root
# Not for Python: the libraries of MATLAB would replace its own. run_*.sh sets it for the programs.
ENV LD_LIBRARY_PATH=
# The base image has Python 3.8, and 1.37 is the last version of boto3 for it.
RUN apt-get update \
    && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
       ca-certificates python3 python3-pip \
    && rm -rf /var/lib/apt/lists/* \
    && pip3 install --no-cache-dir "boto3>=1.36,<2"

ENV MATLAB_RUNTIME_ROOT=/opt/matlabruntime/R2023a
RUN test -d "$MATLAB_RUNTIME_ROOT/runtime/glnxa64" \
    || (echo "No MATLAB Runtime in $MATLAB_RUNTIME_ROOT:"; ls -d /opt/*/*; false)

COPY compiled /opt/sptcloud/compiled
COPY backend/workflow/programs/NOTICE /opt/sptcloud/compiled/NOTICE
COPY compute/run_task.py compute/workspace.py /opt/sptcloud/
ENV MCR_CACHE_ROOT=/tmp
ENTRYPOINT ["python3", "-u", "/opt/sptcloud/run_task.py"]
