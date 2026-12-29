"""只读核验盲审投影、逐批锁定内容、键序和旧稿定位，仅输出汇总。"""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
SOURCE = HERE.parents[1] / "G4_rc4_v1"
RUBRIC = "60a4f969f0c2c0cf9198cd1d6bffb6d13fdce1edb29c6a4b81f2e3b1f5d5ee1d"
CATEGORIES = ("应复查", "稳定可沿用", "脱离本期", "不确定")
# 批次、条数、当批判读摘要、当批输入投影摘要
LOCKS = (
    (2, 13, "19c148227c12ea042f3b362deb69516ec26581325a50568e65371f0247fe50ed",
     "e17082d0e3ac2cda03ba907610e285dc8132e89791f333df4dc9013888c0a175"),
    (3, 13, "8a88225fef97bb3d7d12dc7088ec5f33d02411dabaf86646c3913c8c3c9b006c",
     "180eececa0e54e9d40e87088c7e6bc6aa7f54b5efa9f76aec267efd92c1e8989"),
    (8, 10, "cc2d51578f74cfc618e12e6b238957053233c47aac2b9d409431868639dfb6bd",
     "af009b6c1c9de02d795aa3043b8b3a50d7a750dbe29b0fac49128738b997f5d9"),
    (11, 22, "c8757a8c1648f4db10b2f1be34c7d4c17169bd2bf15bcc976dceeb8bec8526db",
     "9322f2d2f1cddb973eb7fdfbe07392184b0d2d013e3d0de01f30e2e36849d4e2"),
    (12, 22, "da400c8ca64b3607128aa5ce23d5724f670f0932d18a57449f2f8b345448f165",
     "b202b2940fcfac0f11e92fb19d08ce843e905cf901d7c777ce16c1fc7e1d90dd"),
    (9, 6, "e6fcad5cd2b048e25366b542ab0f84cd478a7cf9f35a4be692714981f88ee0ed",
     "1f2b1713ceb3ef9536b4b89b8cb84b7075522fb807a63094cf3486762b76cf50"),
    (13, 28, "c4417256c814a20efc48a318ed2e981631b02e779b0251666d745353b513acb7",
     "52c4106271b877375a54dbbf2cba960131cb23178f4ab183c7695b120c7e3c30"),
    ("wrong2", 10, "5b91b9601c02cf03ba8a15d37e5c4feafdd012c0627d6d2344a83f99dcc54330",
     "f0c0e3e737fa07a0dca70afbc24586944f3b2a7be663c36cb22938a669b30097"),
    ("wrong3", 10, "2e61e989da6eef39b356ca458539096227fc0d63e00b729c902537e14f4b3e68",
     "99855219bc5961abf2d1cb5b51c869a6e044e63dc613098f7b2b7e031a2c8c02"),
)


def digest(value):
    encoded = json.dumps(value, ensure_ascii=False, sort_keys=True).encode("utf-8")
    return sha256(encoded).hexdigest()


def project(k):
    data = json.loads((SOURCE / "runs" / str(k) / "G.json").read_text(encoding="utf-8"))
    return {field: data[field] for field in ("input", "conditions")}


def require(value, message):
    if not value:
        raise ValueError(message)


def main():
    require(sha256((SOURCE / "legacy/rubric.md").read_bytes()).hexdigest() == RUBRIC,
            "判据与锁定版本不一致")
    rows = json.loads((HERE / "labels.json").read_text(encoding="utf-8"))
    require(isinstance(rows, list) and len(rows) == 134, "总条数错误")
    seen = set()
    offset = 0
    for k, count, original, projected in LOCKS:
        data = project(k)
        require(digest(data) == projected, f"{k} 输入投影变化")
        draft = data["input"]["上一份工作稿"]
        conditions = data["conditions"]
        batch = rows[offset:offset + count]
        require(count == len(conditions) == len(batch), f"{k} 批内数量不符")
        last_end = 0
        for row, condition in zip(batch, conditions):
            require(set(row) == {"k", "key", "label", "why"}, f"{k} 字段错误")
            require(type(row["k"]) is type(k) and row["k"] == k
                    and row["key"] == condition["key"], f"{k} 批次或键序有误")
            require((k, row["key"]) not in seen, f"{k} 重复位置")
            seen.add((k, row["key"]))
            a, b = condition["start"], condition["end"]
            require(last_end <= a < b <= len(draft)
                    and draft[a:b] == condition["fragment"], f"{k} 旧稿位置错误")
            last_end = b
            require(row["label"] in CATEGORIES and isinstance(row["why"], str)
                    and row["why"].strip(), f"{k} 标签或理由有误")
        require(digest(batch) == original, f"{k} 判读内容在锁定后发生变化")
        offset += count
    require(offset == len(seen) == len(rows), "批次覆盖错误")
    counts = Counter(row["label"] for row in rows)
    print(json.dumps({"batches": len(LOCKS), "n": offset,
                      "counts": {c: counts[c] for c in CATEGORIES}}, ensure_ascii=False))


if __name__ == "__main__":
    main()
