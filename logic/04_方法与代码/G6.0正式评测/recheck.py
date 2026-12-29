"""Recheck the closed batch read-only. Launch with the project Python -IB."""
from pathlib import Path
import sys
import json

sys.path.insert(0,str(Path(__file__).resolve().parent))
from launch import RUN, setup
setup("score")  # offline, labels allowed only after verifying the closed cohort
from runner60 import plan, read, sha, digest, require
from verification import rows, verify_cohort
from transport60 import provider, LIMIT, MAX_CALLS, CAP, MAX_TOKENS


def check():
    seal = "992b093c81f75db8f522be8f8b7870026d32dd9c4532af835af19f096a66d321"
    require(sha(RUN/"seal.json")==seal,"unexpected batch")
    batch = read(RUN/"seal.json")
    inputs, config = plan()
    require(batch["stopped"] is None and digest(config)==batch["plan"]
            and config==read(RUN/"plan.json"),"plan mismatch")
    receipts = batch["receipts"]
    require(len(receipts)==250 and {(r["case_id"],r["method"]) for r in receipts}==
            {(k,m) for k in inputs for m in config["methods"]},"unexpected roster")
    stats = verify_cohort(RUN/"ledgers",receipts,inputs)
    require(dict(seal=seal,plan=batch["plan"],**stats)==read(RUN/"accounting.json"),"accounting mismatch")
    checked, stops, ids = 0, [], set()
    for r in receipts:
        money, tokens, calls = 0,0,0
        for e in rows(RUN/"ledgers"/r["path"]):
            kind=e["event"]
            if kind=="request":
                bound=len(provider.encode(e["body"]))+1024
                reserve=1750*bound+14000*CAP
                require(reserve==e["reserve_nusd"] and money+reserve<=LIMIT and
                        tokens+bound+CAP<=MAX_TOKENS and calls<MAX_CALLS,"reservation")
                calls+=1
                checked+=1
            elif kind in ("received","reuse"):
                if kind=="received":
                    uid=e["response_id"]
                    require(uid and uid not in ids,"response double counted")
                    ids.add(uid)
                money+=e["cost"]["list_nusd"]
                tokens+=e["cost"]["input_tokens"]+e["cost"]["output_tokens"]
            elif kind=="cap":
                require(money+e["reserve_nusd"]>LIMIT or tokens+e["reserve_tokens"]>MAX_TOKENS
                        or calls>=MAX_CALLS,"unexplained stop")
                stops.append(dict(path=r["path"],money=money,tokens=tokens,calls=calls,
                                  next_nusd=e["reserve_nusd"],next_tokens=e["reserve_tokens"]))
        require(money==r["metrics"]["nominal_nusd"] and tokens==r["metrics"]["nominal_tokens"]
                and calls==r["metrics"]["calls"],"counter mismatch")
    require(checked==stats["total"]["calls"] and len(ids)==stats["total"]["billed"],"usage count")
    from judge60 import judge
    assessment=judge(receipts)|{"seal":seal}
    require(assessment==read(RUN/"assessment.json"),"scoring mismatch")
    return dict(seal=seal, all_registered_outputs_equal=True, reservations=checked,
                distinct_paid_responses=len(ids), stops=stops, common=assessment["common"]["cases"],
                eligible=assessment["eligible"], inference_requests=0)


if __name__=="__main__":
    print(json.dumps(check(),sort_keys=True,indent=2))

