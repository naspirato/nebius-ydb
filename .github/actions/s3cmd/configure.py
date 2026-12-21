#!/usr/bin/env python3

import os
import secrets
import stat
import subprocess
import sys


MIME_TYPES_LINE = "text/plain                                      out err log"
MIME_TYPES_FILE = "/etc/mime.types"
STATE_NAME = ".s3cmd-job-configs"


def workspace() -> str:
    path = os.environ.get("GITHUB_WORKSPACE")
    if not path:
        raise RuntimeError("GITHUB_WORKSPACE is not set")
    return path


def append_github_env(lines: list[str]) -> None:
    env_file = os.environ.get("GITHUB_ENV")
    if not env_file:
        raise RuntimeError("GITHUB_ENV is not set")
    with open(env_file, "a", encoding="utf-8") as fh:
        for line in lines:
            fh.write(line + "\n")


def config_dir() -> str:
    tmp_dir = os.environ.get("TMP_DIR") or ""
    if tmp_dir and os.path.isdir(tmp_dir):
        return tmp_dir
    # build_and_test_ya cleanup removes TMP_DIR before later s3cmd calls.
    # Keep those configs under the workspace so the job post step can delete them.
    fallback = os.path.join(workspace(), "tmp")
    os.makedirs(fallback, exist_ok=True)
    return fallback


def write_config() -> str:
    directory = config_dir()
    config_path = os.path.join(directory, "s3cmd_" + secrets.token_hex(8))
    body = "\n".join(
        [
            "[default]",
            "access_key = " + os.environ.get("S3_KEY_ID", ""),
            "secret_key = " + os.environ.get("S3_KEY_SECRET", ""),
            "bucket_location = ru-central1",
            "host_base = storage.yandexcloud.net",
            "host_bucket = %(bucket)s.storage.yandexcloud.net",
            "",
        ]
    )
    fd = os.open(config_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        fh.write(body)
    os.chmod(config_path, stat.S_IRUSR | stat.S_IWUSR)

    relative = os.path.relpath(config_path, workspace())
    if relative.startswith(".."):
        raise RuntimeError("s3cmd config must stay inside GITHUB_WORKSPACE")
    state_path = os.path.join(workspace(), STATE_NAME)
    with open(state_path, "a", encoding="utf-8") as fh:
        fh.write(relative + "\n")

    append_github_env(["S3CMD_CONFIG=" + config_path])
    return config_path


def ensure_mime_types() -> None:
    script = (
        "grep -qF -- '{line}' '{path}' || echo '{line}' >> '{path}'"
    ).format(line=MIME_TYPES_LINE, path=MIME_TYPES_FILE)
    completed = subprocess.run(["sudo", "bash", "-c", script], check=False)
    if completed.returncode != 0:
        raise RuntimeError("failed to update " + MIME_TYPES_FILE)


def export_bucket_paths() -> None:
    preset = os.environ.get("BUILD_PRESET") or ""
    if not preset:
        return

    arch = os.environ.get("RUNNER_ARCH") or ""
    if arch == "X64":
        folder = "x86-64"
    elif arch == "ARM64":
        folder = "arm64"
    else:
        folder = "unknown"

    if preset == "debug":
        folder += "-debug"
    elif preset.startswith("release"):
        folder += "-" + preset.replace("release-", "", 1)
    elif preset != "relwithdebinfo":
        raise RuntimeError("Invalid preset: " + preset)

    repository = os.environ.get("GITHUB_REPOSITORY", "")
    workflow = os.environ.get("GITHUB_WORKFLOW", "")
    run_id = os.environ.get("GITHUB_RUN_ID", "")
    prefix = os.environ.get("FOLDER_PREFIX", "")
    bucket = os.environ.get("S3_BUCKET", "")
    endpoint = os.environ.get("S3_ENDPOINT", "")
    base = "{}/{}/{}/{}{}".format(repository, workflow, run_id, prefix, folder)

    append_github_env(
        [
            "S3_BUCKET_PATH=s3://{}/{}".format(bucket, base),
            "S3_URL_PREFIX={}/{}/{}".format(endpoint, bucket, base),
            "S3_TEST_ARTIFACTS_BUCKET_PATH=s3://{}/testing_out_stuff/{}".format(bucket, base),
            "S3_TEST_ARTIFACTS_URL_PREFIX={}/{}/testing_out_stuff/{}".format(endpoint, bucket, base),
        ]
    )


def main() -> int:
    write_config()
    ensure_mime_types()
    export_bucket_paths()
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as error:
        print(error, file=sys.stderr)
        sys.exit(1)
