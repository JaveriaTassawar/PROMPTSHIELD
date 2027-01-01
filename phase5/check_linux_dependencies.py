import platform
import re
import sys
import tomllib
from importlib.metadata import distributions
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT if (ROOT / "build_model.py").is_file() else ROOT / "backend"
ML = {
    "torch": "2.16.0+cpu", "transformers": "5.27.1",
    "tokenizers": "0.23.3", "safetensors": "0.8.0",
    "numpy": "2.5.5", "pandas": "3.1.2",
}


def check_versions():
    if (sys.platform, platform.machine(), sys.implementation.name,
            sys.version_info[:2]) != ("linux", "x86_64", "cpython", (3, 13)):
        raise SystemExit("Expected Linux x86_64 CPython 3.13")
    expected = {**ML, "psycopg-binary": "3.3.11"}
    with (BACKEND / "pyproject.toml").open("rb") as f:
        for spec in tomllib.load(f)["project"]["dependencies"]:
            name, version = spec.split("==")
            name = name.split("[")[0].lower()
            if name in expected and version != expected[name]:
                raise SystemExit(f"Conflicting pin for {name}")
            expected[name] = version
    installed = {}
    for dist in distributions():
        name = re.sub(r"[-_.]+", "-", dist.metadata["Name"].lower())
        if re.search(r"nvidia|cuda|cudnn|cublas|nccl|cupy|triton|rocm|tensorrt", name):
            raise SystemExit(f"Unexpected accelerator package {name}")
        installed.setdefault(name, []).append(dist.version)
    for name, version in expected.items():
        if installed.get(name) != [version]:
            raise SystemExit(f"Missing, duplicate or incorrect package {name}")


def check_cpu(torch):
    if (torch.__version__ != ML["torch"] or torch.version.cuda is not None
            or torch.version.hip is not None or torch.backends.cuda.is_built()
            or torch.cuda.is_available()):
        raise SystemExit("Expected CPU-only PyTorch")


if __name__ == "__main__":
    check_versions()
    import torch
    check_cpu(torch)
    print("PASS Linux pins and CPU-only PyTorch")
