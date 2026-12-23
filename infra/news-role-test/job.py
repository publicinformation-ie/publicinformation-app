"""Stand-in for the news job's image. VERSION is baked into each image."""

import json
import os
import socket
import sys
import time

version, args = os.environ["VERSION"], sys.argv[1:]


def fill(folder):
    """Write until the filesystem refuses, or far past any limit it should have."""
    written = 0
    try:
        with open(folder + "/fill", "wb", buffering=0) as f:
            while written < 512:
                f.write(bytes(1 << 20))
                written += 1
    except OSError:
        pass
    print(f"filled {folder} after {written} MB", flush=True)


if args[:2] == ["run", "--dry-run"]:
    print("dry run by version", version)
elif args[0] == "fill":
    fill(args[1])
elif args[0] == "run":
    if version in os.environ.get("STAND_IN_FAIL", "").split():
        sys.exit(f"{version} is faulty")
    if os.environ.get("STAND_IN_HANG"):
        time.sleep(600)
    if os.environ.get("STAND_IN_FILL"):
        fill("/output")
        sys.exit(1)
    with open("/output/result.json", "w") as f:
        json.dump(
            {
                "attempt_id": args[args.index("--attempt-id") + 1],
                "finished": True,
                "result": "good",
                "stage": "done",
                "image": version,
                "actions": [],
            },
            f,
        )
elif args[0] == "probe":  # probe HOST;PORT ...
    for target in args[1:]:
        host, _, port = target.rpartition(";")
        try:
            socket.create_connection((host, int(port)), 3).close()
            print("OPEN", target)
        except OSError:
            print("blocked", target)
elif args[0] == "import":
    print("uid", os.getuid(), "input", *sorted(os.listdir("/input")))
    print("read", open("/input/a-file").read().strip())
else:
    print("command", *args, "version", version)
