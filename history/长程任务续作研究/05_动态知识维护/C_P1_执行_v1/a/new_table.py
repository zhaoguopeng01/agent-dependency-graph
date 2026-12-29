"""P1a B3+，一个序列对应一个内存数据库。仅依赖 Python 标准库。

索引分别支持事项、时间区间边界和反向资格订阅。基础列按事项和适用环境
缓存。一次性目录完整性与联合限制每次查询重新施加，不污染下次使用。
trace 统计引擎执行的 SQL 和变更行，以及应用层实际取得的记录。记录数
不包括 SQLite 内部检查的索引项，不能直接当作 I/O 字节或耗时。

本版按照 Python 默认十进制整数与 JSON 的处理范围读写。版本、事实及
区间端点用十进制文本，避免 SQL 整数溢出或浮点近似。区间索引显式按
整数比较，例如 10 在 9 之后，负数和跨 64 位的端点同样适用。
"""
import json
import sqlite3


def _integer_order(a, b):
    left, right = int(a), int(b)
    return (left > right) - (left < right)


def _decimal(n):
    return str(n) if n is not None else None


class Table:
    def __init__(self):
        self.db = sqlite3.connect(":memory:")
        self.db.row_factory = sqlite3.Row
        self.db.create_collation("integer_order", _integer_order)
        self.t = 0
        self.db.executescript("""
        CREATE TABLE records (
            id TEXT PRIMARY KEY, rev TEXT NOT NULL, kind TEXT NOT NULL,
            target TEXT NOT NULL, stage TEXT NOT NULL, aud TEXT NOT NULL,
            lo TEXT COLLATE integer_order, hi TEXT COLLATE integer_order,
            value TEXT, alternatives TEXT
        );
        CREATE INDEX by_scope ON records(target,kind,stage,aud);
        CREATE INDEX by_start ON records(lo);
        CREATE INDEX by_end ON records(hi);
        CREATE TABLE memo (
            k INTEGER PRIMARY KEY, target TEXT, stage TEXT, aud TEXT,
            stale INTEGER NOT NULL, body TEXT NOT NULL, UNIQUE(target,stage,aud)
        );
        CREATE TABLE watch (proof TEXT, k INTEGER, PRIMARY KEY(proof,k));
        CREATE INDEX by_cache ON watch(k);
        """)

    @staticmethod
    def _row(record):
        # 只保留契约规定的可观察列。改版即便数值不变也更新引用。
        kind = record["kind"]
        return dict(id=record["id"], rev=_decimal(record["rev"]), kind=kind,
                    target=record["target"], stage=record.get("stage", "*"),
                    aud=record.get("aud", "*"), lo=_decimal(record.get("lo")),
                    hi=_decimal(record.get("hi")),
                    value=_decimal(record["value"]) if kind == "fact" else None,
                    alternatives=json.dumps(record["groups"]) if kind == "rule" else None)

    @staticmethod
    def _active(r, t):
        return ((r["lo"] is None or int(r["lo"]) <= t)
                and (r["hi"] is None or t <= int(r["hi"])))

    @staticmethod
    def _ref(r):
        return f"{r['id']}@{r['rev']}"

    def _notify(self, row, why, trace):
        """依变更发生处的旧键和新键分别派发，旧读空的匹配范围仍受保护。"""
        if row["kind"] == "rumor":
            return
        scope = []
        args = []
        for c in ("target", "stage", "aud"):
            if row[c] != "*":
                scope.append("m." + c + "=?")
                args.append(row[c])
        if row["kind"] == "proof":
            scope.append("m.k IN (SELECT k FROM watch WHERE proof=?)")
            args.append(row["id"])
        query = "SELECT k,target,stage,aud FROM memo m WHERE m.stale=0"
        if scope:
            query += " AND " + " AND ".join(scope)
        dirty = self.db.execute(query, args).fetchall()
        for entry in dirty:
            self.db.execute("UPDATE memo SET stale=1 WHERE k=?", (entry["k"],))
            trace["invalidated"].append(dict(target=entry["target"], stage=entry["stage"],
                aud=entry["aud"], cause=why, source=self._ref(row)))

    def _update(self, step, trace):
        # 先对上一时点库存执行时钟边界通知。对同批变更最后的行再作覆盖。
        timer = self.db.execute(
            "SELECT * FROM records WHERE lo=? OR hi=?", (str(self.t), str(self.t - 1))).fetchall()
        trace["timer_rows"] = len(timer)
        for row in timer:
            if self._active(row, self.t) != self._active(row, self.t - 1):
                self._notify(row, "time", trace)
        writes = dict.fromkeys(step.get("drop", ()))
        for r in step.get("put", ()):
            writes[r["id"]] = self._row(r)
        for key, new in writes.items():
            old = self.db.execute("SELECT * FROM records WHERE id=?", (key,)).fetchone()
            trace["old_row_probes"] += 1
            trace["old_rows"] += int(old is not None)
            if (dict(old) if old is not None else None) == new:
                continue
            if old is not None:
                if self._active(old, self.t):
                    self._notify(old, "old", trace)
                self.db.execute("DELETE FROM records WHERE id=?", (key,))
            if new is not None:
                self.db.execute("""INSERT INTO records VALUES
                    (:id,:rev,:kind,:target,:stage,:aud,:lo,:hi,:value,:alternatives)""", new)
                if self._active(new, self.t):
                    self._notify(new, "new", trace)

    def _compute(self, key, trace):
        """匹配所有事实与指令，资格按首个完整组读取，缺失项也进入订阅表。"""
        scope = """target IN ('*', ?) AND stage IN ('*', ?) AND aud IN ('*', ?)
              AND (lo IS NULL OR lo<=?) AND (hi IS NULL OR hi>=?)"""
        args = (*key, str(self.t), str(self.t))
        rows = self.db.execute("""SELECT * FROM records WHERE
            kind IN ('fact','ban','permit','rule') AND """ + scope, args).fetchall()
        trace["base_rows"] += len(rows)
        facts = set()
        sources, rules, supports, issues = set(), set(), set(), set()
        probed = {}
        kinds = {r["kind"] for r in rows}
        for r in rows:
            if r["kind"] == "fact":
                facts.add(int(r["value"]))
                sources.add(self._ref(r))
                continue
            rules.add(self._ref(r))
            if r["kind"] != "rule":
                continue
            for group in json.loads(r["alternatives"]):
                for ident in group:
                    if ident not in probed:
                        p = self.db.execute("SELECT * FROM records WHERE kind='proof' "
                            "AND id=? AND " + scope, (ident, *args)).fetchone()
                        probed[ident] = self._ref(p) if p is not None else None
                if all(probed[ident] is not None for ident in group):
                    supports.update(probed[ident] for ident in group)
                    break
            else:
                issues.add("unsupported")
        trace["proof_probes"] += len(probed)
        trace["proof_rows"] += sum(x is not None for x in probed.values())
        if len(facts) != 1:
            issues.add("conflict" if facts else "missing")
        if "ban" in kinds:
            issues.add("policy_conflict" if "permit" in kinds else "banned")
        body = dict(value=next(iter(facts)) if len(facts) == 1 else None,
                    sources=sorted(sources), rules=sorted(rules),
                    supports=sorted(supports), issues=sorted(issues))
        return body, sorted(probed)

    def _lookup(self, key, trace):
        old = self.db.execute("SELECT * FROM memo WHERE target=? AND stage=? AND aud=?",
                              key).fetchone()
        if old is not None and not old["stale"]:
            trace["reused"].append(key[0])
            return json.loads(old["body"])
        trace["recomputed"].append(key[0])
        body, refs = self._compute(key, trace)
        payload = json.dumps(body, ensure_ascii=False)
        if old is None:
            k = self.db.execute("INSERT INTO memo(target,stage,aud,stale,body)"
                " VALUES(?,?,?,0,?)", (*key, payload)).lastrowid
        else:
            k = old["k"]
            self.db.execute("UPDATE memo SET stale=0,body=? WHERE k=?", (payload, k))
            self.db.execute("DELETE FROM watch WHERE k=?", (k,))
        self.db.executemany("INSERT INTO watch VALUES(?,?)", [(r, k) for r in refs])
        return body

    def step(self, step):
        trace = dict(recomputed=[], reused=[], invalidated=[], old_row_probes=0,
                     old_rows=0, base_rows=0, proof_probes=0, proof_rows=0,
                     sql_statements=0, covered=step.get("covered", True),
                     joint=step.get("joint", False))
        def count(_):
            trace["sql_statements"] += 1
        before = self.db.total_changes
        self.db.set_trace_callback(count)
        self.t += 1
        try:
            with self.db:
                self._update(step, trace)
                keys = [(target, step.get("stage", "draft"), step.get("aud", "public"))
                        for target in dict.fromkeys(step["ask"])]
                out = {k[0]: self._lookup(k, trace) for k in keys}
                for body in out.values():
                    if not trace["covered"]:
                        body["issues"].append("incomplete")
                must_stop = trace["joint"] and any(body["issues"] for body in out.values())
                for body in out.values():
                    if must_stop and not body["issues"]:
                        body["issues"].append("shared")
                    body["issues"].sort()
                    body["action"] = "HOLD" if body["issues"] else "GO"
        except BaseException:
            self.t -= 1
            raise
        finally:
            self.db.set_trace_callback(None)
        trace["changed_rows"] = self.db.total_changes - before
        trace["record_rows_returned"] = sum(trace[k] for k in
            ("timer_rows", "old_rows", "base_rows", "proof_rows"))
        return out, trace
