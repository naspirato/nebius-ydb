#!/usr/bin/env python3

import os
import sys


STATE_NAME = ".s3cmd-job-configs"


def main() -> int:
    workspace = os.environ.get("GITHUB_WORKSPACE")
    if not workspace:
        return 0

    state_path = os.path.join(workspace, STATE_NAME)
    if not os.path.isfile(state_path):
        return 0

    with open(state_path, encoding="utf-8") as fh:
        relatives = [line.strip() for line in fh if line.strip()]

    workspace_real = os.path.realpath(workspace)
    for relative in relatives:
        config_path = os.path.realpath(os.path.join(workspace, relative))
        if config_path != workspace_real and not config_path.startswith(workspace_real + os.sep):
            print("skipping s3cmd config outside workspace: " + relative, file=sys.stderr)
            continue
        try:
            os.remove(config_path)
        except FileNotFoundError:
            pass

    try:
        os.remove(state_path)
    except FileNotFoundError:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
