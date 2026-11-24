# Build environment for the HPCC ns-3 RDMA simulator (ns-3.17).
# ns-3.17 needs GCC 5 and Python 2; Ubuntu 16.04 ships both as defaults.
FROM ubuntu:16.04

RUN apt-get update && apt-get install -y --no-install-recommends \
        build-essential gcc-5 g++-5 python python-dev \
    && rm -rf /var/lib/apt/lists/*

ENV CC=gcc-5 CXX=g++-5

# The repo is bind-mounted here so edits on the host are built in place.
WORKDIR /hpcc/simulation
