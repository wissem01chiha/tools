# Copyright 2025-2026, Wissem Chiha 
# 
# Distributed under the LGPL-2.1 license 
# (See accompanying file LICENSE or copy at
# https://www.gnu.org/licenses/old-licenses/lgpl-2.1.html)
#
# SPDX-License-Identifier: LGPL-2.1

FROM ubuntu:22.04

ENV DEBIAN_FRONTEND=noninteractive
ENV CX=/usr/bin/g++

RUN apt-get update && apt-get -y install --no-install-recommends \
        git \
        curl \
        cmake \
        python3 \
        python3-pip 
        
RUN  rm -rf /var/lib/apt/lists/*

COPY requirements.txt /tmp/requirements.txt
RUN python3 -m pip install --no-cache-dir -r /tmp/requirements.txt
