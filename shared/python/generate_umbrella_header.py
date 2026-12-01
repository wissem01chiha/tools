# https://github.com/leavez/ComponentSwift/blob/edee21a7468c668ed275a5144ee8654cdf2fbff6/Script/generate_umbrella_header.py#L12
# -*- coding: utf-8 -*-
import os
import re
import sys

def traverse_dir(path, action):
    for root, dirs, files in os.walk(path):
        if "private" in root:
            continue
        if "3rdparty" in root:
            continue
        for f in files:
            action(root, f)

def generate_umbrella_header(headers):
    top = '''
// =============================================================
// == DO NOT MODIFY THIS FILE BY HAND - IT IS AUTO GENERATED! ==
// =============================================================
/*
 * Copyright 2025-2026 Wissem Chiha
 *
 * Licensed under the Apache License, Version 2.0 (the "License");
 * you may not use this file except in compliance with the License.
 * You may obtain a copy of the License at
 *
 *   http://www.apache.org/licenses/LICENSE-2.0
 *
 * Unless required by applicable law or agreed to in writing, software
 * distributed under the License is distributed on an "AS IS" BASIS,
 * WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
 * See the License for the specific language governing permissions and
 * limitations under the License.
 */

#pragma once

'''
    bottom = '''
     '''
    content = "\n".join(
    '#include "%s"' % h
        for h in sorted(headers)
    )
    return  top + content + bottom


if __name__ == '__main__':
    if len(sys.argv) < 2:
        print("Usage: python generate_umbrella_header.py <output_header>")
        sys.exit(1)
    umbrellaPath = os.path.abspath(sys.argv[1])

    scriptPath = os.path.abspath(__file__)
    projectRoot = os.getcwd()

    targetDir = os.path.join(projectRoot, "src")

    excludeDir = os.path.dirname(os.path.dirname(scriptPath)) + "/src/3rdparty"
    headers = []
    def find_header_file(root, file_name):
        if file_name.split(".")[-1] == "h":
            full_path = os.path.join(root, file_name)
            rel_path = os.path.relpath(
                full_path,
                targetDir
            )
            headers.append(rel_path.replace("\\", "/"))
        
    traverse_dir(targetDir, find_header_file)
    headers = [
        h for h in headers
        if "umbrella" not in h
        and "Subclass" not in h
        and h != "slxio.h"
    ]
    headers.sort()
    headerFile = generate_umbrella_header(headers)

    # write
    f = open(umbrellaPath, "w+")
    f.write(headerFile)
    print("Umbrella header generated!")
    f.close()
