"""Runs on the compute instance: lists the files in some folders, newest first.

Of two files with the same name, only the one in the earlier folder is listed.
"""

import base64
import gzip
import json
import os
import sys

LIMIT = 1000


def extension(name):
    return os.path.splitext(name.lower())[1]


def main(arguments):
    files = {}
    for folder in arguments["folders"]:
        if not os.path.isdir(folder):
            continue
        for entry in os.scandir(folder):
            hidden = entry.name.startswith(".") or "optimizer_stat" in entry.name
            if hidden or not entry.is_file() or entry.name in files:
                continue
            if extension(entry.name) in arguments["extensions"]:
                info = entry.stat()
                files[entry.name] = {
                    "name": entry.name,
                    "path": os.path.join(folder, entry.name),
                    "size": info.st_size,
                    "modified": int(info.st_mtime),
                }
    return sorted(files.values(), key=lambda f: (-f["modified"], f["name"]))[:LIMIT]


if __name__ == "__main__":
    try:
        answer = {"data": main(json.loads(base64.b64decode(sys.argv[1])))}
    except Exception as error:
        answer = {"error": f"{type(error).__name__}: {error}"}
    print(base64.b64encode(gzip.compress(json.dumps(answer).encode())).decode())
