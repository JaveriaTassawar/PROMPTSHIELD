import hashlib
import json
import os
import re
import stat
import sys
from pathlib import Path

HERE = Path(__file__).absolute().parent
ROOT = HERE.parent
BACKEND = ROOT if (ROOT / "build_model.py").is_file() else ROOT / "backend"
MODEL = BACKEND / "model_artifacts/run03"
SOURCE = BACKEND / "runtime_ml"
CASES = {"ordinary", "greeting", "direct", "email", "html", "urdu", "long"}
SOURCES = {"inference/classifier.py", "training/dataset.py",
           "training/subtype_dataset.py", "training/tokenize_check.py"}


def require(ok, message):
    if not ok:
        raise SystemExit(message)


def text_hash(data):
    return hashlib.sha256(data.replace(b"\r\n", b"\n")).hexdigest()


def linux_mounts():
    if sys.platform != "linux":
        return set()
    lines = Path("/proc/self/mountinfo").read_bytes().splitlines()
    require(lines, "Missing mount information")
    return {Path(os.fsdecode(re.sub(rb"\\([0-7]{3})",
            lambda m: bytes([int(m[1], 8)]), line.split()[4]))) for line in lines}


def check_node(path, directory, mounts):
    info = path.lstat()
    flags = getattr(info, "st_file_attributes", 0)
    require(not stat.S_ISLNK(info.st_mode) and not path.is_junction()
            and not (flags & stat.FILE_ATTRIBUTE_REPARSE_POINT), "Redirected path")
    require(path not in mounts, "Nested mount")
    if directory:
        require(stat.S_ISDIR(info.st_mode), "Expected directory")
    else:
        require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1, "Unsafe file")


def checked(path, mounts, directory=False):
    relative = path.relative_to(ROOT)
    require(relative.parts and ".." not in relative.parts, "Invalid path")
    current = ROOT
    for part in relative.parts:
        current /= part
        check_node(current, directory or current != path, mounts)
    require(path.resolve(strict=True).is_relative_to(ROOT.resolve(strict=True)),
            "Outside worktree")
    return path


def verify():
    mounts = linux_mounts()
    check_node(ROOT, True, set())
    manifest = json.loads(checked(HERE / "model-manifest.json", mounts).read_bytes())
    raw = checked(ROOT / "phase2/baseline.json", mounts).read_bytes()
    require(text_hash(raw) == manifest["baseline_lf_sha256"], "Baseline drift")
    baseline = json.loads(raw)
    require(set(baseline["cases"]) == CASES, "Reference cases changed")
    require(manifest["model"] == MODEL.name, "Wrong model")
    require(manifest["artifacts"] == baseline["sha256"]
            and set(baseline["sha256"]) == {"config.json", "model.safetensors",
                "tokenizer.json", "tokenizer_config.json"}, "Manifest drift")
    require(set(manifest["sources_lf_sha256"]) == SOURCES, "Source list drift")
    require(checked(BACKEND / "app/data/ordinary_words.txt", mounts).stat().st_size > 0,
            "Missing word list for the harmful-content check")
    for folder, entries in [(MODEL, manifest["artifacts"]),
                            (SOURCE, manifest["sources_lf_sha256"])]:
        checked(folder, mounts, directory=True)
        for name, expected in entries.items():
            path = checked(folder / name, mounts)
            if folder == MODEL:
                with path.open("rb") as f:
                    digest = hashlib.file_digest(f, "sha256").hexdigest()
            else:
                digest = text_hash(path.read_bytes())
                original = checked(ROOT / "ml" / name, mounts)
                require(text_hash(original.read_bytes()) == expected,
                        f"Original source drift in {name}")
            require(digest == expected, f"Digest mismatch in {name}")
        allowed = {folder / name for name in entries}
        directories = {folder} | {p.parent for p in allowed}
        for parent in directories:
            require(set(parent.iterdir()) == {p for p in allowed | directories
                    if p.parent == parent}, "Unexpected package entry")
    return baseline["cases"]


if __name__ == "__main__":
    verify()
    print("PASS checkpoint, reference and packaged sources")
