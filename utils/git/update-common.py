# Copyright 2025-2026, Wissem Chiha
#
# Distributed under the LGPL-2.1 license 
# (See accompanying file LICENSE or copy at
# https://www.gnu.org/licenses/old-licenses/lgpl-2.1.html)
#
# SPDX-License-Identifier: LGPL-2.1

"""
Update vendored files listed in one update.json manifest.
"""

import argparse
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path, PurePosixPath, PureWindowsPath


class UpdateError(Exception):
    """Raised when a vendor update cannot be completed."""


def info(message: str) -> None:
    print(f"[INFO] : {message}", file=sys.stderr)


def success(message: str) -> None:
    print(f"[INFO] : {message} OK", file=sys.stderr)


def relative_path(value: str, field: str) -> Path:
    """Convert a manifest path to a safe, relative filesystem path."""
    if not value or "\\" in value:
        raise UpdateError(f"'{field}' must be a non-empty relative path.")

    posix_path = PurePosixPath(value)
    windows_path = PureWindowsPath(value)
    if (
        not posix_path.parts
        or posix_path.is_absolute()
        or windows_path.is_absolute()
        or windows_path.drive
        or ".." in posix_path.parts
    ):
        raise UpdateError(
            f"'{field}' must stay inside its expected directory."
        )

    return Path(*posix_path.parts)


def is_within(path: Path, parent: Path) -> bool:
    try:
        path.relative_to(parent)
    except ValueError:
        return False
    return True


def load_manifest(manifest_path: Path) -> dict:
    if not manifest_path.is_file():
        raise UpdateError(f"manifest does not exist: {manifest_path}")

    try:
        with manifest_path.open(encoding="utf-8") as manifest_file:
            data = json.load(manifest_file)
    except (OSError, json.JSONDecodeError) as error:
        raise UpdateError(f"could not read manifest: {error}") from error

    if not isinstance(data, dict):
        raise UpdateError("the manifest must contain a JSON object.")

    required_fields = {
        "name",
        "repository",
        "subtree",
        "version",
        "tag",
        "files",
    }
    missing_fields = required_fields - data.keys()
    extra_fields = data.keys() - required_fields
    if missing_fields:
        missing = ", ".join(sorted(missing_fields))
        raise UpdateError(f"manifest is missing required fields: {missing}")
    if extra_fields:
        extra = ", ".join(sorted(extra_fields))
        raise UpdateError(f"manifest has unsupported fields: {extra}")

    for field in ("name", "repository", "subtree"):
        if not isinstance(data[field], str) or not data[field].strip():
            raise UpdateError(f"'{field}' must be a non-empty string.")

    if Path(data["name"]).name != data["name"]:
        raise UpdateError("'name' must be a directory name.")
    if manifest_path.name != "update.json":
        raise UpdateError("the manifest file must be named 'update.json'.")
    if manifest_path.parent.name != data["name"]:
        raise UpdateError(
            "'name' must match the directory containing update.json."
        )

    for field in ("version", "tag"):
        if not isinstance(data[field], str):
            raise UpdateError(f"'{field}' must be a string.")
    if bool(data["version"]) == bool(data["tag"]):
        raise UpdateError("Set exactly one of 'version' and 'tag'.")

    if not isinstance(data["files"], list):
        raise UpdateError("'files' must be a list of relative paths.")

    parsed_files = []
    seen_files = set()
    for item in data["files"]:
        if not isinstance(item, str):
            raise UpdateError("Every entry in 'files' must be a string.")
        file_path = relative_path(item, "files")
        if file_path in seen_files:
            raise UpdateError(f"Duplicate file in 'files': {item}")
        seen_files.add(file_path)
        parsed_files.append((item, file_path))

    data["subtree_path"] = relative_path(data["subtree"], "subtree")
    if data["subtree_path"].parts[0] != data["name"]:
        raise UpdateError("'subtree' must start with the package name.")
    data["parsed_files"] = parsed_files
    return data


def find_git() -> str:
    git_path = shutil.which("git")
    if git_path is None:
        raise UpdateError(
            "Git is not installed. Updates require Git to be installed "
            "and available on PATH."
        )
    return git_path


def clone_repository(
    git_path: str, repository: str, ref: str, destination: Path
) -> None:
    info(f"Cloning {repository} at {ref} ...")
    command = [
        git_path,
        "-c",
        "advice.detachedHead=false",
        "clone",
        "--depth",
        "1",
        "--branch",
        ref,
        "--single-branch",
        "--no-checkout",
        repository,
        str(destination),
    ]

    try:
        subprocess.run(
            command,
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            text=True,
        )
    except subprocess.CalledProcessError as error:
        details = error.stderr.strip()
        message = f"Failed to clone {repository} at {ref}."
        if details:
            message = f"{message} {details}"
        raise UpdateError(message) from error

    success(f"Cloning {ref} ...")


def checkout_selected_files(
    git_path: str,
    repository_path: Path,
    files: list,
) -> None:
    if not files:
        return

    info("Checking out selected files ...")
    commands = [
        [
            git_path,
            "-C",
            str(repository_path),
            "read-tree",
            "HEAD",
        ],
        [
            git_path,
            "-C",
            str(repository_path),
            "checkout-index",
            "--force",
            "--",
            *[file_name for file_name, _ in files],
        ],
    ]

    for command in commands:
        try:
            subprocess.run(
                command,
                check=True,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.PIPE,
                text=True,
            )
        except subprocess.CalledProcessError as error:
            details = error.stderr.strip()
            message = "Failed to check out the manifest files."
            if details:
                message = f"{message} {details}"
            raise UpdateError(message) from error


def synchronize_files(
    source_root: Path,
    destination_root: Path,
    files: list,
) -> None:
    source_root = source_root.resolve()
    destination_root = destination_root.resolve()
    copies = []

    for file_name, relative_file in files:
        source_file = source_root.joinpath(relative_file)
        try:
            resolved_source = source_file.resolve(strict=True)
        except OSError as error:
            raise UpdateError(
                f"File is missing from the cloned repository: {file_name}"
            ) from error

        if (
            not is_within(resolved_source, source_root)
            or not resolved_source.is_file()
        ):
            raise UpdateError(
                "File is missing or outside the cloned repository: "
                f"{file_name}"
            )

        destination_file = destination_root.joinpath(relative_file)
        resolved_destination = destination_file.resolve()
        if not is_within(resolved_destination, destination_root):
            raise UpdateError(
                f"Destination is outside the vendor directory: {file_name}"
            )

        copies.append((file_name, resolved_source, destination_file))

    info("Synchronizing files ...")
    try:
        for file_name, source_file, destination_file in copies:
            destination_file.parent.mkdir(parents=True, exist_ok=True)
            if not is_within(destination_file.resolve(), destination_root):
                raise UpdateError(
                    f"Destination is outside the vendor directory: {file_name}"
                )
            shutil.copy2(source_file, destination_file)
    except OSError as error:
        raise UpdateError(f"Could not synchronize files: {error}") from error


def update(manifest_path: Path) -> None:
    manifest_path = manifest_path.expanduser().resolve()
    data = load_manifest(manifest_path)
    git_path = find_git()

    ref = f"v{data['version']}" if data["version"] else data["tag"]
    project_root = manifest_path.parent.parent
    destination_root = project_root.joinpath(data["subtree_path"]).resolve()
    if not is_within(destination_root, project_root.resolve()):
        raise UpdateError("'subtree' points outside the vendor directory.")

    with tempfile.TemporaryDirectory(
        prefix=f"{data['name']}-update-"
    ) as temporary_directory:
        clone_path = Path(temporary_directory)
        clone_repository(git_path, data["repository"], ref, clone_path)
        checkout_selected_files(
            git_path,
            clone_path,
            data["parsed_files"],
        )
        synchronize_files(
            clone_path,
            destination_root,
            data["parsed_files"],
        )

    success(f"Updated {len(data['files'])} files for {data['name']} ...")


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Update vendored files from one update.json manifest."
    )
    parser.add_argument("manifest", type=Path, help="path to update.json")
    arguments = parser.parse_args()

    try:
        update(arguments.manifest)
    except UpdateError as error:
        print(f"[FATAL] : {error}", file=sys.stderr)
        return 1

    return 0

if __name__ == "__main__":
    raise SystemExit(main())