"""Local MiniLM test independent of corpus text, answers, or API credentials."""
import json
from pathlib import Path
import sys
from concurrent.futures import ThreadPoolExecutor

BASE = Path(__file__).resolve().parent
sys.path.insert(0,str(BASE.parent))
import launch

launch.setup("verify")


def guard(event,args):
    if event not in ("open",):
        return
    if isinstance(args[0],str) and Path(args[0]).is_relative_to(launch.BANK):
        raise PermissionError("Corpus access forbidden during component verification")


sys.addaudithook(guard)
import peers
import provider
import retrieval
from peers.fixture import _respond


def require(ok,why):
    if not ok:
        raise ValueError(why)


def run():
    before = retrieval.identity()
    backend = retrieval.build()
    import torch
    require(torch.get_num_threads() == torch.get_num_interop_threads() == 1, "threads")
    require(retrieval.build() is backend, "duplicate model")
    require(before == retrieval.identity(), "unstable identity")
    corpus = ["When is my order delivered?", "A cat is sleeping on a sofa.", "This bank closes at 4 pm."]
    questions = ["The kitten is napping on the couch.", "What time does the bank close?",
                 "Where is the package I purchased?"]
    expected = [1,2,0]
    def task(i):
        output = backend.rank(query_text=questions[i],candidates=corpus,
                              text_getter=str, top_k=2)
        require(len(output)==2 and output[0]["item"] is corpus[expected[i]] and
                output[0]["score"]>output[1]["score"],"semantic ranking")
        return output
    reference = [task(i) for i in range(3)]
    with ThreadPoolExecutor(max_workers=12) as pool:
        actual = list(pool.map(task, [0,1,2]*8))
    require(actual==reference*8,"concurrent results differ")
    require(not backend.rank(query_text="x", candidates=[],text_getter=str,top_k=2),"empty set")
    vectors = backend._runtime._encode(corpus)
    require(tuple(vectors.shape)==(3,384),"embedding size")
    norms = torch.linalg.vector_norm(vectors,dim=1)
    require(torch.allclose(norms,torch.ones_like(norms),atol=1e-6),"normalization")
    result = peers.run("cup_cascade","LOCAL_VOLUME_FIXTURE","r1", *peers.demo_inputs(),
                       _respond,embed=backend)
    native = result["native"]
    nonempty = [x for x in native["cup_retrieval"] if x["ranked"]]
    require(result["retrieval"]=="LockedMiniLM" and nonempty,"retriever not reached")
    require(native["cup_after"]["p_00001"]["status"]=="STALE" and
            native["cup_after"]["p_00002"]["status"]=="ACTIVE","native lifecycle")
    require(set(result["prediction"]["invalidated"])=={"p_00001","p_00002"},"V3 cascade")
    return {"identity":before,"runtime_threads":torch.get_num_threads(),
            "load_order":["peers","provider","retrieval"], "parallel_workers":12,
            "concurrent_trials":len(actual),"queries":questions,"rankings":reference,
            "norms":norms.tolist(),"synthetic_cup_calls":len(result["requests"]),
            "synthetic_native_rankings":nonempty,"synthetic_prediction":result["prediction"],
            "benchmark_cases":0,"model_API_calls":0}


if __name__ == "__main__":
    print(json.dumps(run(),sort_keys=True,ensure_ascii=False,allow_nan=False,indent=2))
