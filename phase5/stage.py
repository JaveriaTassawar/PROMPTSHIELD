"""Prepare isolated source trees only. No network, credentials or checkpoints."""
import argparse
import hashlib
import json
import subprocess
import tempfile
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PHASE = ROOT / "phase5"
# Read by the harmful-content rules. Without it they answer "unavailable".
DATA_FILES = {"backend/app/data/ordinary_words.txt"}


def copy(source, target, digest=None):
    if source.is_symlink() or not source.resolve(strict=True).is_relative_to(ROOT):
        raise SystemExit(f"Unexpected source path: {source}")
    data = source.read_bytes()
    if digest and hashlib.sha256(data.replace(b"\r\n", b"\n")).hexdigest() != digest:
        raise SystemExit(f"Manifest mismatch for {source.name}")
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("xb") as stream:
        stream.write(data)


def sources(folder, extensions, output, approved):
    paths = subprocess.check_output(
        ["git", "ls-files", "-z", "--", folder], cwd=ROOT
    ).decode("utf8").split("\0")
    untracked = set(filter(None, subprocess.check_output(
        ["git", "ls-files", "--others", "--exclude-standard", "-z", "--", folder],
        cwd=ROOT,
    ).decode("utf8").split("\0")))
    pending = sorted(untracked - approved)
    if pending:
        raise SystemExit(
            "Review untracked sources before packaging. Use --include-source for each "
            "approved path: " + ", ".join(pending)
        )
    selected = set(filter(None, paths)) | untracked
    if not selected:
        raise SystemExit(f"Missing sources: {folder}")
    approved.difference_update(untracked)
    for rel in sorted(selected):
        if (Path(rel).suffix not in extensions and rel not in DATA_FILES) or rel.endswith("/verified_cpu.py"):
            raise SystemExit(f"Review unexpected file before packaging: {rel}")
        copy(ROOT / rel, output / rel)


def backend(output, approved):
    dest = output / "backend"
    sources("backend/app", {".py"}, output, approved)
    if not (dest / "app/main.py").is_file():
        raise SystemExit("Missing FastAPI entry point")
    for name in DATA_FILES:
        if not (output / name).is_file():
            raise SystemExit(f"Missing data file: {name}")
    for name in ("pyproject.toml", "build_model.py", "vercel.json", ".vercelignore"):
        copy(ROOT / "backend" / name, dest / name)
    for name in ("benchmark_inference.py", "verify_model_package.py",
                 "check_linux_dependencies.py", "model-manifest.json"):
        copy(PHASE / name, dest / "phase5" / name)
    manifest = json.loads((PHASE / "model-manifest.json").read_bytes())
    baseline = ROOT / "phase2/baseline.json"
    copy(baseline, dest / "phase2/baseline.json", manifest["baseline_lf_sha256"])
    reference = json.loads(baseline.read_bytes())
    if reference["sha256"] != manifest["artifacts"] or len(reference["cases"]) != 7:
        raise SystemExit("Reference drift")
    required = {"inference/classifier.py", "training/dataset.py",
                "training/subtype_dataset.py", "training/tokenize_check.py"}
    if set(manifest["sources_lf_sha256"]) != required:
        raise SystemExit("Unexpected ML source list")
    for name, digest in manifest["sources_lf_sha256"].items():
        if Path(name).is_absolute() or ".." in Path(name).parts or not name.endswith(".py"):
            raise SystemExit("Invalid ML source")
        # Separate files let the verifier compare the import tree with the source.
        for folder in ("ml", "runtime_ml"):
            copy(ROOT / "ml" / name, dest / folder / name, digest)
    config = tomllib.loads((dest / "pyproject.toml").read_text(encoding="utf8"))
    if config["tool"]["vercel"]["scripts"]["build"] != "python -B build_model.py":
        raise SystemExit("Missing checkpoint verification hook")
    uv = config["tool"]["uv"]
    cpu_index = "https://download.pytorch.org/whl/cpu"
    if (uv["sources"]["torch"] != {"index": "pytorch-cpu"} or
            uv["index"] != [{"name": "pytorch-cpu", "url": cpu_index, "explicit": True}]):
        raise SystemExit("Incorrect PyTorch CPU index")
    for path in dest.rglob("*.py"):
        compile(path.read_bytes(), str(path), "exec")


def frontend(output, approved):
    sources("frontend/src", {".js", ".jsx", ".css", ".svg", ".png", ".webp"}, output, approved)
    sources("frontend/public", {".svg", ".png", ".webp", ".ico"}, output, approved)
    for name in ("src/main.jsx", "public/favicon.svg"):
        if not (output / "frontend" / name).is_file():
            raise SystemExit(f"Missing frontend source: {name}")
    for name in ("index.html", "package.json", "package-lock.json", "vite.config.js",
                 "vercel.json"):
        copy(ROOT / "frontend" / name, output / "frontend" / name)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("service", choices=["backend", "frontend"])
    parser.add_argument("--include-source", action="append", default=[], metavar="PATH",
                        help="Reviewed untracked source, relative to the repository root")
    args = parser.parse_args()
    approved = {Path(name).as_posix() for name in args.include_source}
    output = Path(tempfile.mkdtemp(prefix=f"promptshield-{args.service}-"))
    {"backend": backend, "frontend": frontend}[args.service](output, approved)
    if approved:
        raise SystemExit("Unused source approvals: " + ", ".join(sorted(approved)))
    print(output)
