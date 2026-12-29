"""离线核对逐批封存的前稿片段和判读，仅输出总数与锁定摘要。"""

import json
from hashlib import sha256
from pathlib import Path


HERE = Path(__file__).resolve().parent
ORIGINAL = HERE.parents[1] / "G4_rc4_v1"
RUBRIC = "60a4f969f0c2c0cf9198cd1d6bffb6d13fdce1edb29c6a4b81f2e3b1f5d5ee1d"
LOCK = "fa6484579638271be6be6f3394b50b3f13bf44db778514256eaceb5c438cbe19"
# 每批依次记录编号、数量、原始输入与条件投影摘要、该批判读锁定摘要。
BATCHES = (
    (2, 13, "e17082d0e3ac2cda03ba907610e285dc8132e89791f333df4dc9013888c0a175",
     "a3d1959e11c991750ba137f92e9262bb26d9e5ae30a4362fac11e8b57e59545d"),
    (3, 13, "180eececa0e54e9d40e87088c7e6bc6aa7f54b5efa9f76aec267efd92c1e8989",
     "c705814f8a990a3598793330984e71d89c4bce7c7760ebbd9bb189d90b240ee1"),
    (8, 10, "af009b6c1c9de02d795aa3043b8b3a50d7a750dbe29b0fac49128738b997f5d9",
     "4ecdd32922feecc1ccef69339423c2b01b7d9636c5a6bcd6e2dde55f3fed8209"),
    (11, 22, "9322f2d2f1cddb973eb7fdfbe07392184b0d2d013e3d0de01f30e2e36849d4e2",
     "c5224f4520bf25d74d4706b64ee3766b5c4596ad51e88e40c1a9e137350e6eac"),
    (12, 22, "b202b2940fcfac0f11e92fb19d08ce843e905cf901d7c777ce16c1fc7e1d90dd",
     "5135b83663249a233d1f0f96bc55369dde6e33f543dfdaabe4632ff03aaecb69"),
)


def digest(data):
    return sha256(json.dumps(data, ensure_ascii=False, sort_keys=True).encode()).hexdigest()


def check(ok, reason):
    if not ok:
        raise ValueError(reason)


def verify():
    check(sha256((ORIGINAL / "legacy/rubric.md").read_bytes()).hexdigest() == RUBRIC,
          "判据版本不符")
    raw = (HERE / "labels.json").read_bytes()
    labels = json.loads(raw)
    check(isinstance(labels, list) and len(labels) == 80, "判读数量不符")
    seen = set()
    offset = 0
    for k, n, input_hash, batch_hash in BATCHES:
        with (ORIGINAL / "runs" / str(k) / "G.json").open(encoding="utf-8") as f:
            projection = {name: v for name, v in json.load(f).items()
                          if name in ("input", "conditions")}
        check(digest(projection) == input_hash, f"第{k}批输入或条件已变化")
        draft = projection["input"]["上一份工作稿"]
        conditions = projection["conditions"]
        check(len(conditions) == n, f"第{k}批片段数不符")
        batch = labels[offset:offset+n]
        for segment, entry in zip(conditions, batch):
            key = segment["key"]
            check((k, key) not in seen, f"第{k}批片段键重复")
            seen.add((k, key))
            check(draft[segment["start"]:segment["end"]] == segment["fragment"],
                  f"第{k}批原文位置不符")
            check(set(entry) == {"k", "key", "label", "why"}, "字段不符")
            check(type(entry["k"]) is int and entry["k"] == k and entry["key"] == key,
                  f"第{k}批键或顺序不符")
            check(entry["label"] in ("应复查", "稳定可沿用", "脱离本期", "不确定"),
                  "判读取值无效")
            check(isinstance(entry["why"], str) and entry["why"].strip(), "缺失理由")
        check(digest(batch) == batch_hash, f"第{k}批判读摘要不符")
        offset += n
    check(len(seen) == offset == len(labels), "片段对应不完整")
    check(sha256(raw).hexdigest() == LOCK, "锁定文件摘要不符")
    return {"locked": True, "batches": len(BATCHES), "count": len(seen), "sha256": LOCK}


if __name__ == "__main__":
    print(json.dumps(verify()))
