"""CUPMem's frozen CPU all-MiniLM-L6-v2 retriever, preinstalled offline."""
from hashlib import sha256
import importlib
import importlib.metadata as metadata
import importlib.util
import json
import math
import os
from pathlib import Path
import sys
from threading import RLock

HERE = Path(__file__).resolve().parent
NATIVE = HERE.parents[1] / "G6.0/peers/_cup/retrieval/embedding.py"
NATIVE_SHA = "16205ad279003cebd2760ebd7ff5fddc8d07363b1c0d3b3f69c93f57e6a96548"
MODEL = HERE / "model"
MODEL_PIN = "34ba17267b6126983e97200b528e7eb363645244c4dc98d95d3ef3aee7771952"
SITE = HERE / ".venv/lib/python3.12/site-packages"
_LOCK = RLock()
_INSTANCE = None
_CORE = ("torch", "transformers", "tokenizers", "safetensors", "numpy", "huggingface_hub")


def _sha(path):
    with path.open("rb") as f:
        digest = sha256()
        while block := f.read(1024 * 1024):
            digest.update(block)
        return digest.hexdigest()


def _require(ok, label):
    if not ok:
        raise RuntimeError("CUPMem retrieval: " + label)


def _pin():
    _require(sys.version_info[:2] == (3, 12), "requires the project Python 3.12 environment")
    _require(_sha(NATIVE) == NATIVE_SHA, "unexpected CUPMem source")
    raw = (HERE / "model-lock.json").read_bytes()
    _require(sha256(raw).hexdigest() == MODEL_PIN, "unexpected model pin")
    manifest = json.loads(raw)
    _require(set(manifest["sha256"]) == {p.name for p in MODEL.iterdir()}, "unexpected model files")
    for name, expected in manifest["sha256"].items():
        _require(_sha(MODEL / name) == expected, "model drift: " + name)
    return manifest


def _versions():
    lock = HERE / "requirements.lock"
    expected = {name.lower():v for name,v in (line.split()[0].split("==") for line in lock.read_text().splitlines())}
    _require(set(_CORE) <= expected.keys(), "missing required versions")
    local = {d.metadata["Name"].replace("-", "_").lower(): d.version
             for d in metadata.distributions(path=[str(SITE)])}
    _require(all(local.get(k.lower()) == v for k,v in expected.items()), "retrieval venv changed")
    # The host venv stays first so the other arms keep their frozen dependencies.
    # Validate the actual core packages and record all effective versions.
    paths = [*sys.path, str(SITE)]
    actual = {}
    for d in metadata.distributions(path=paths):
        name = d.metadata.get("Name","").replace("-", "_").lower()
        if name in expected:
            actual.setdefault(name, d.version)
    _require(all(actual.get(k) == expected[k] for k in _CORE), "host core version conflict")
    return dict(requirements_sha256=_sha(lock), runtime=dict(sorted(actual.items())))


def identity():
    """Revalidate pins without constructing the model or downloading anything."""
    with _LOCK:
        return dict(_pin(), **_versions(), native_sha256=NATIVE_SHA, device="cpu",
                    max_length=256, dimensions=384, threads=1, interop=1, offline=True,
                    ranker="CUPMem TransformerRetriever", wrapper_sha256=_sha(HERE / "__init__.py"))


class LockedMiniLM:
    """One shared native model. Serialise calls from every case without changing rankings."""
    def __init__(self, runtime):
        self._runtime = runtime

    def rank(self, *, query_text, candidates, text_getter, top_k):
        with _LOCK:
            result = self._runtime.rank(query_text=query_text,candidates=candidates,
                                        text_getter=text_getter,top_k=top_k)
            _require(all(math.isfinite(entry["score"]) for entry in result), "nonfinite score")
            return result


def build():
    global _INSTANCE
    with _LOCK:
        if _INSTANCE is not None:
            return _INSTANCE
        record = identity()
        if str(SITE) not in sys.path:
            sys.path.append(str(SITE))
        os.environ.update(HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1",
                          HF_HUB_DISABLE_IMPLICIT_TOKEN="1", HF_HUB_DISABLE_TELEMETRY="1",
                          HF_HOME=str(HERE / ".cache/hf"), TOKENIZERS_PARALLELISM="false",
                          OMP_NUM_THREADS="1", MKL_NUM_THREADS="1", RAYON_NUM_THREADS="1",
                          USE_TF="0", USE_FLAX="0")
        import torch
        torch.set_num_threads(1)
        if torch.get_num_interop_threads() != 1:
            torch.set_num_interop_threads(1)
        spec = importlib.util.spec_from_file_location("cupmem_cpu_embedding", NATIVE)
        native = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(native)
        runtime = native.build_retriever(str(MODEL),device="cpu")
        _require(runtime.model.config.hidden_size == record["dimensions"] and
                 runtime.model.device.type == "cpu" and not runtime.model.training,
                 "unexpected encoder configuration")
        _require(all(str(importlib.import_module(k).__version__) == record["runtime"][k] for k in _CORE),
                 "loaded implementation differs from the pinned versions")
        _INSTANCE = LockedMiniLM(runtime)
        return _INSTANCE
