"""Run locally installed website updaters against fresh GitHub data.

Deploy this file and both update_*.py scripts to mular over SSH. Scheduled
runs never refresh executable code from GitHub.
"""

import argparse
import fcntl
import os
from pathlib import Path
import subprocess
import sys
import tempfile


REPOSITORY = "git@github.com:bussilab/bussilab.github.io.git"
DATA_FILES = (
    "_data/posts.yml",
    "_data/posts_preformatted_text.yml",
    "_data/publications.yml",
    "_data/publication_extras.yml",
    "_data/people.yml",
    "_data/grants.yml",
    "publications.csv",
)
OUTPUT_FILES = (
    "_data/posts.yml",
    "_data/posts_preformatted_text.yml",
    "_data/publications.yml",
    "publications.csv",
)


def load_data(checkout):
    """Materialize only regular data files; never check out repository code."""
    entries = subprocess.check_output(
        ["git", "ls-tree", "HEAD", "--", *DATA_FILES],
        cwd=checkout,
        text=True,
    )
    modes = {}
    for entry in entries.splitlines():
        metadata, name = entry.split("\t", 1)
        modes[name] = metadata.split()[0]
    for name in DATA_FILES:
        if modes.get(name) not in ("100644", "100755"):
            raise RuntimeError(f"Missing or non-regular data file: {name}")

    # Preserve the complete repository index so commits change only output data.
    subprocess.run(["git", "read-tree", "HEAD"], cwd=checkout, check=True)
    for name in DATA_FILES:
        contents = subprocess.check_output(
            ["git", "show", f"HEAD:{name}"], cwd=checkout
        )
        destination = checkout / name
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(contents)


def updater_environment(checkout):
    """Exclude the downloaded data directory from Python's import search path."""
    environment = os.environ.copy()
    paths = (
        str(Path(path).resolve())
        for path in environment.get("PYTHONPATH", "").split(os.pathsep)
        if path
    )
    environment["PYTHONPATH"] = os.pathsep.join(
        path for path in paths
        if Path(path) != checkout.resolve()
    )
    # Omit an empty PYTHONPATH entirely, since an empty entry adds cwd.
    if not environment["PYTHONPATH"]:
        del environment["PYTHONPATH"]
    environment["PYTHONSAFEPATH"] = "1"
    environment["GIT_TERMINAL_PROMPT"] = "0"
    environment["GIT_SSH_COMMAND"] = "ssh -o BatchMode=yes -o ConnectTimeout=10"
    return environment


def update(dry_run=False):
    script_directory = Path(__file__).resolve().parent
    with tempfile.TemporaryDirectory(prefix="bussilab-web-update-") as directory:
        checkout = Path(directory)
        environment = updater_environment(checkout)
        subprocess.run(
            [
                "git", "clone", "--quiet", "--no-checkout", "--depth", "1",
                "--branch", "master", REPOSITORY, str(checkout),
            ],
            env=environment,
            check=True,
            timeout=120,
        )
        load_data(checkout)
        for name in ("update_posts.py", "update_publications.py"):
            subprocess.run(
                [sys.executable, "-P", str(script_directory / name)],
                cwd=checkout,
                env=environment,
                check=True,
                timeout=1800,
            )
        subprocess.run(
            ["git", "add", "--", *OUTPUT_FILES], cwd=checkout, check=True
        )
        changed = subprocess.run(
            ["git", "diff", "--cached", "--quiet"], cwd=checkout
        )
        if changed.returncode == 0:
            print("No website data changes.")
            return
        if changed.returncode != 1:
            changed.check_returncode()
        subprocess.run(
            ["git", "diff", "--cached", "--stat"], cwd=checkout, check=True
        )
        if dry_run:
            print("Dry run: no commit or push.")
            return
        subprocess.run(
            ["git", "commit", "-m", "Automated website update"],
            cwd=checkout,
            env=environment,
            check=True,
            timeout=60,
        )
        subprocess.run(
            ["git", "push", "origin", "HEAD:master"],
            cwd=checkout,
            env=environment,
            check=True,
            timeout=120,
        )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true")
    arguments = parser.parse_args()
    lock_path = Path(__file__).resolve().with_suffix(".lock")
    with lock_path.open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            print("Another website update is already running.")
            return
        update(dry_run=arguments.dry_run)


if __name__ == "__main__":
    main()
