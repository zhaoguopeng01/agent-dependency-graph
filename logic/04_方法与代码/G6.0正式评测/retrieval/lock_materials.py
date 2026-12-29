"""Verify offline all-MiniLM-L6-v2 and PyPI wheel inputs before installation."""
from hashlib import sha1, sha256
import json
from pathlib import Path
import sys

BASE = Path(__file__).resolve().parent
REPO = "sentence-transformers/all-MiniLM-L6-v2"
REV = "1110a243fdf4706b3f48f1d95db1a4f5529b4d41"
MODEL_SHA = "53aa51172d142c89d9012cce15ae4d6cc0ca6895895114379cacb4fab128d9db"
MODEL_FILES = ("model.safetensors", "tokenizer.json", "vocab.txt", "tokenizer_config.json",
               "config.json", "special_tokens_map.json", "README.md")


def pinned_file(name, data):
    p = BASE / name
    if p.is_file() and p.read_text() != data:
        raise ValueError(f"refusing to overwrite existing lock: {name}")
    if not p.is_file():
        p.write_text(data)


def lock_model():
    upstream = json.loads((BASE / "upstream.json").read_text())
    if upstream["id"] != REPO or upstream["sha"] != REV:
        raise ValueError("unexpected repository or revision")
    siblings = {s["rfilename"]:s for s in upstream["siblings"]}
    manifest = {"repo":REPO, "revision":REV, "sha256":{}}
    for name in MODEL_FILES:
        meta = siblings[name]
        raw = (BASE / "model" / name).read_bytes()
        if len(raw) != meta["size"]:
            raise ValueError(f"size mismatch: {name}")
        digest = sha256(raw).hexdigest()
        if name == "model.safetensors":
            if not digest == MODEL_SHA == meta["lfs"]["sha256"]:
                raise ValueError("unexpected weight fingerprint")
        elif sha1(f"blob {len(raw)}\0".encode() + raw).hexdigest() != meta["blobId"]:
            raise ValueError(f"Git blob mismatch: {name}")
        manifest["sha256"][name] = digest
    pinned_file("model-lock.json", json.dumps(manifest, sort_keys=True,indent=2)+"\n")
    print(REPO, REV, len(MODEL_FILES), "files verified")


def lock_wheels():
    pins = {}
    for p in sorted((BASE / "wheels").glob("*.whl")):
        name, version = p.name.split("-")[:2]
        if name in pins:
            raise ValueError("duplicate wheel")
        pins[name] = f"{name}=={version} --hash=sha256:{sha256(p.read_bytes()).hexdigest()}"
    if not {"torch","transformers","tokenizers","safetensors","numpy","huggingface_hub"} <= pins.keys():
        raise ValueError("incomplete wheels")
    pinned_file("requirements.lock", "".join(line+"\n" for line in pins.values()))
    print(len(pins), "wheel fingerprints")


if __name__ == "__main__":
    {"model":lock_model,"wheels":lock_wheels}[sys.argv[1]]()
