"""Keeps a folder with SPTnet data and the S3 bucket the same, in both directions.

Amazon S3 is the central storage of SPTCloud. The compute instance (AWS Systems Manager) and the
containers (AWS Batch) both use this program, so each sees what the other has made:

    <root>/trainingdata/a.mat   <->   s3://<bucket>/workspace/trainingdata/a.mat

    python workspace.py --bucket <bucket> --root <folder> [--logs <folder>]

Nothing is ever deleted, neither in the folder nor in the bucket. When two machines have written a
file of the same name, both versions stay: the one that reached S3 first keeps the name, and the
other one gets the time of its last change, or the ID of its AWS Batch task, at the end of its name.
"""

import argparse
import hashlib
import json
import time
from pathlib import Path, PurePosixPath

PREFIX = "workspace/"
FOLDERS = ("trainingdata/", "testingdata/", "train/")
STATE = ".workspace-state.json"
# A program may still be writing to a file that changed a moment ago.
QUIET_SECONDS = 30
MIB = 1024 * 1024
# What Amazon S3 answers when an object is no longer what an upload expects
CONFLICTS = {"PreconditionFailed", "ConditionalRequestConflict", "NoSuchKey", "412", "409", "404"}
ATTEMPTS = 10


def labelled(name, label):
    """train/result.mat, task_1 -> train/result_task_1.mat"""
    path = PurePosixPath(name)
    return str(path.with_name(f"{path.stem}_{label}{path.suffix}"))


def same_content(path, size, etag):
    """Whether a file is the same as an object in S3, as far as its ETag tells."""
    if path.stat().st_size != size:
        return False
    digest, _, parts = etag.strip('"').partition("-")
    # A large file is uploaded in parts, and its ETag is the MD5 of their MD5s. boto3 and the AWS
    # CLI use parts of 8 MiB. The other value is the smallest size that gives this number of parts.
    sizes = {8 * MIB, -(-size // (int(parts) * MIB)) * MIB} if parts else {MIB}
    for part_size in sizes:
        whole, md5s = hashlib.md5(), []
        with path.open("rb") as file:
            while part := file.read(part_size):
                whole.update(part)
                md5s.append(hashlib.md5(part).digest())
        if not parts and whole.hexdigest() == digest:
            return True
        if parts == str(len(md5s)) and hashlib.md5(b"".join(md5s)).hexdigest() == digest:
            return True
    return False


class Workspace:
    def __init__(self, s3, bucket, root, task=None):
        """``task`` is the ID of the AWS Batch task, on a machine that runs only this task."""
        self.s3, self.bucket, self.root = s3, bucket, Path(root)
        self.task, self.names = task, {}
        self.already_there = set()  # results that the bucket had before, with the same content
        self.state_file = self.root / STATE
        try:
            # name -> [size, modification time, ETag] when both sides were last the same
            self.state = json.loads(self.state_file.read_text())
        except (FileNotFoundError, ValueError):
            self.state = {}

    def _save_state(self):
        self.root.mkdir(parents=True, exist_ok=True)
        temporary = self.state_file.with_suffix(".tmp")
        temporary.write_text(json.dumps(self.state))
        temporary.replace(self.state_file)

    def _signature(self, name):
        info = (self.root / name).stat()
        return [info.st_size, info.st_mtime_ns]

    def _remember(self, name, etag):
        self.state[name] = [*self._signature(name), etag]
        self._save_state()

    def _changed(self, name):
        return self.state.get(name, [])[:2] != self._signature(name)

    def remote(self, prefix=""):
        """The files in the bucket whose names start with the prefix: name -> (size, ETag)."""
        pages = self.s3.get_paginator("list_objects_v2").paginate(
            Bucket=self.bucket, Prefix=PREFIX + prefix
        )
        found = {}
        for page in pages:
            for item in page.get("Contents", []):
                name = item["Key"][len(PREFIX) :]
                if name.startswith(FOLDERS) and not name.endswith("/") and ".." not in name:
                    found[name] = (item["Size"], item["ETag"])
        return found

    def pull(self, prefix=""):
        """Download what is new in the bucket. A file that changed here is never overwritten."""
        done = []
        for name, (size, etag) in self.remote(prefix).items():
            path = self.root / name
            if path.exists():
                if name not in self.state and same_content(path, size, etag):
                    self._remember(name, etag)  # the same file, for example from a machine image
                if self._changed(name) or self.state[name][2] == etag:
                    continue
            path.parent.mkdir(parents=True, exist_ok=True)
            temporary = path.with_name(path.name + ".part")
            self.s3.download_file(self.bucket, PREFIX + name, str(temporary))
            temporary.replace(path)
            self._remember(name, etag)
            done.append(name)
        return done

    def _head(self, name):
        """The size and the ETag of a file in the bucket, or None."""
        from botocore.exceptions import ClientError

        try:
            head = self.s3.head_object(Bucket=self.bucket, Key=PREFIX + name)
        except ClientError as error:
            if error.response["Error"]["Code"] in {"404", "NoSuchKey", "NotFound"}:
                return None
            raise
        return head["ContentLength"], head["ETag"]

    def _upload(self, name, target, etag):
        """Upload a file, unless the object in the bucket is no longer the one with this ETag, or
        None. Amazon S3 checks this itself, so two machines cannot replace each other's file when
        they finish at the same time. Returns whether the file was uploaded."""
        from boto3.exceptions import S3UploadFailedError
        from botocore.exceptions import ClientError

        condition = {"IfMatch": etag} if etag else {"IfNoneMatch": "*"}

        def add_condition(params, **_):
            return {**params, **condition}

        # upload_file has no option for this. A large file is stored by CompleteMultipartUpload.
        events = [f"provide-client-params.s3.{x}" for x in ("PutObject", "CompleteMultipartUpload")]
        for event in events:
            self.s3.meta.events.register(event, add_condition)
        try:
            self.s3.upload_file(str(self.root / name), self.bucket, PREFIX + target)
        except S3UploadFailedError as error:
            cause = error.__context__
            if isinstance(cause, ClientError) and cause.response["Error"]["Code"] in CONFLICTS:
                return False
            raise
        finally:
            for event in events:
                self.s3.meta.events.unregister(event, add_condition)
        return True

    def _store(self, name):
        """Upload one file under a name that is free. Returns the name in the bucket, or None if the
        file is there already or changed during the upload."""
        for _ in range(ATTEMPTS):
            target = self.names.get(name, name)
            remote = self._head(target)
            known = self.state.get(name, [None] * 3)[2]
            # A name with the ID of this task belongs to this task.
            if remote and remote[1] != known and name not in self.names:
                # Another machine has written a file of this name.
                path = self.root / name
                if same_content(path, *remote):
                    self._remember(name, remote[1])
                    self.already_there.add(name)
                    return None
                if self.task:
                    # The program may still use the file, so only the name in S3 changes.
                    target = self.names[name] = labelled(name, self.task)
                    self.already_there.discard(name)
                else:
                    changed = time.gmtime(path.stat().st_mtime)
                    target = labelled(name, time.strftime("%Y%m%dT%H%M%S", changed))
                    path.rename(self.root / target)
                    # The next download brings the other version.
                    self.state.pop(name, None)
                    name = target
                print("kept both versions:", target, flush=True)
                remote = self._head(target)
            before = self._signature(name)
            if not self._upload(name, target, remote and remote[1]):
                continue  # another machine was faster, so look again
            etag = self._head(target)[1]
            # Remember what was uploaded. If the file changed meanwhile, the next push sees it.
            self.state[name] = [*before, etag]
            self._save_state()
            return target if self._signature(name) == before else None
        raise RuntimeError(f"{name} could not be stored, because it changes in S3 all the time.")

    def push(self, quiet=QUIET_SECONDS):
        """Upload what is new in the folder, except files that are still being written.

        Returns the names in the bucket.
        """
        done = []
        for folder in FOLDERS:
            for path in sorted((self.root / folder).rglob("*")):
                name = path.relative_to(self.root).as_posix()
                if not path.is_file() or ".part" in path.suffixes or not self._changed(name):
                    continue
                if time.time() - path.stat().st_mtime < quiet:
                    continue
                if stored := self._store(name):
                    done.append(stored)
        return done

    def push_logs(self, folder):
        """Copy the logs of the compute instance to s3://<bucket>/logs/."""
        done = []
        for path in sorted(Path(folder).glob("*.log")):
            name = f"logs/{path.name}"
            if path.is_symlink():  # "<step>-latest.log"
                continue
            signature = [path.stat().st_size, path.stat().st_mtime_ns]
            if self.state.get(name) != signature:
                self.s3.upload_file(str(path), self.bucket, name)
                self.state[name] = signature
                self._save_state()
                done.append(name)
        return done


def main():
    import boto3

    parser = argparse.ArgumentParser()
    parser.add_argument("--bucket", required=True)
    parser.add_argument("--root", required=True)
    parser.add_argument("--logs")
    options = parser.parse_args()
    workspace = Workspace(boto3.client("s3"), options.bucket, options.root)
    for name in workspace.pull():
        print("downloaded", name, flush=True)
    for name in workspace.push():
        print("uploaded", name, flush=True)
    if options.logs:
        workspace.push_logs(options.logs)


if __name__ == "__main__":
    main()
