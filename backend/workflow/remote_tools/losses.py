"""Runs on the compute instance: reads the loss values of every epoch from the training log."""

import base64
import gzip
import json
import os
import re
import sys

KEYS = ("loss", "cls_loss", "coor_loss", "hurst_loss", "diff_loss")
EPOCH = re.compile(r"(?:\bepoch\s*[:=#]?\s*|\[E)(\d+)", re.I)
NUMBER = r"([-+]?(?:\d+(?:\.\d*)?|\.\d+)(?:e[-+]?\d+)?)"
VALUE = re.compile(r"\b([tv])_(" + "|".join(KEYS) + r")\s*[:=]\s*" + NUMBER, re.I)


def parse(lines):
    """Return one row per epoch. When a value repeats within an epoch, the last one counts."""
    rows, epoch = {}, None
    for line in lines:
        for part in line.split("\r"):
            match = EPOCH.search(part)
            if match:
                epoch = int(match.group(1))
            if epoch is None:
                continue
            for split, key, number in VALUE.findall(part):
                name = ("train_" if split.lower() == "t" else "val_") + key.lower()
                rows.setdefault(epoch, {"epoch": epoch})[name] = float(number)
    return [rows[epoch] for epoch in sorted(rows)]


def main(arguments):
    path = arguments["path"]
    if not os.path.isfile(path):
        return []
    with open(path, encoding="utf-8", errors="replace", newline="\n") as log:
        return parse(log)


if __name__ == "__main__":
    try:
        answer = {"data": main(json.loads(base64.b64decode(sys.argv[1])))}
    except Exception as error:
        answer = {"error": f"{type(error).__name__}: {error}"}
    print(base64.b64encode(gzip.compress(json.dumps(answer).encode())).decode())
