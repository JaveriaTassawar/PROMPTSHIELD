"""Private checkpoint and CPU verification. Never serve this directory as static assets."""
import hashlib, json, os, re, subprocess, sys, tempfile
from pathlib import Path
from http.client import HTTPSConnection

ROOT = Path(__file__).resolve().parent
MODEL = "run01_ck28371"
SIZES = {"config.json":803, "tokenizer.json":711661,
         "tokenizer_config.json":351, "model.safetensors":267835644}

def fetch(token, store):
    if not re.fullmatch("[a-z0-9]+", store) or not token.startswith("vercel_blob_rw_") or token.split("_")[3].lower() != store:
        raise SystemExit("Unexpected private store credential")
    manifest = json.loads((ROOT/"phase5/model-manifest.json").read_bytes())
    hashes = manifest["artifacts"]
    if manifest["model"] != MODEL or hashes.keys() != SIZES.keys():
        raise SystemExit("Unexpected artifact set")
    parent = ROOT/"model_artifacts"
    parent.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=parent) as tmp:
        for name, size in SIZES.items():
            conn = HTTPSConnection(store+".private.blob.vercel-storage.com", timeout=120)
            try:
                conn.request("GET", "/"+MODEL+"/"+name, headers={"Authorization":"Bearer "+token})
                res = conn.getresponse()
                if res.status != 200:
                    raise SystemExit(f"Private read failed: {name} HTTP {res.status}")
                digest = hashlib.sha256()
                with (Path(tmp)/name).open("xb") as out:
                    while chunk := res.read(1048576):
                        if out.tell()+len(chunk)>size:
                            raise SystemExit("Oversized artifact")
                        digest.update(chunk)
                        out.write(chunk)
                    if out.tell()!=size or digest.hexdigest()!=hashes[name]:
                        raise SystemExit("Artifact mismatch: "+name)
            finally:
                conn.close()
        Path(tmp).rename(parent/MODEL)

if __name__ == "__main__":
    if not os.environ.get("BLOB_READ_WRITE_TOKEN"):
        raise SystemExit("Production Blob credential unavailable")
    fetch(os.environ.pop("BLOB_READ_WRITE_TOKEN"), os.environ["PS_BLOB_STORE_ID"].removeprefix("store_").lower())
    print("Private retrieval and four SHA-256 checks passed",flush=True)
    env = {k:os.environ[k] for k in ("PATH","HOME","LD_LIBRARY_PATH","LANG") if k in os.environ}
    env.update(OMP_NUM_THREADS="1", MKL_NUM_THREADS="1", TOKENIZERS_PARALLELISM="false",
               PROMPTSHIELD_ML_ENABLED="true", HF_HUB_OFFLINE="1")
    subprocess.run([sys.executable,"-B","phase5/benchmark_inference.py"], cwd=ROOT, env=env, check=True)
    import sysconfig
    roots = {ROOT, Path(sysconfig.get_path("purelib")), Path(sysconfig.get_path("platlib"))}
    size = sum(f.stat().st_size for d in roots if not any(p in roots for p in d.parents)
               for f in d.rglob("*") if f.is_file())
    print("Installed files and app bytes",size)
    if size >= 5000000000:
        raise SystemExit("Large Functions size limit")
    (ROOT/"app/verified_cpu.py").write_text("VERIFIED = True")
