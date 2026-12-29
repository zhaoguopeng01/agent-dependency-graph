"""Task-conditioned readout on a time-limited Desk. Only visible files are indexed."""
import re
import sys
from collections import defaultdict, deque
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "G4_rc8_S240422ed_v1"))
if sys.version_info[:2] == (3, 12):
    sys.path.insert(0, "/private/tmp/p2_django_meter_1219")
    import tiktoken
from retrieval_s import fmt, sha, tokens, match, names, numbers, recent

_LOC = re.compile(r"T([1-9]\d*)\Z")
_VALUE = re.compile(r"(?<![\d.])\d+\.\d+(?![\d.])")
_CJK = re.compile(r"[\u3400-\u9fff]+")
_WORD = re.compile(r"[a-z0-9]+(?:[-_.][a-z0-9]+)*", re.I)
_KIND = ("逐字", "数值候选", "引用", "提及")


def _terms(text):
    """Chinese bigrams and identifiers, including project terms outside the S adapter."""
    return {w.lower() for w in _WORD.findall(text) if len(w) >= 2} | {
        run[i:i+2] for run in _CJK.findall(text) for i in range(len(run)-1)}


def _has(line, term):
    if _CJK.search(term):
        return term in line
    return bool(re.search(r"(?<![a-z0-9])" + re.escape(term) + r"(?![a-z0-9])", line, re.I))


def _signature(row):
    return sha(fmt([row.get(f) for f in ("key", "text", "scope", "state", "use", "pins")]))


def _informative(line):
    return any(ch.isalnum() for ch in line)


def _match(line, key, row):
    """Never infer validity or actual adoption from a string match."""
    text, scope = row["text"], row["scope"]
    referenced = bool(set(row["pins"]) & numbers(line))
    obj = key.split("/")[0]
    named = _has(line, obj) or match(line, names(obj))
    if not (referenced or named):
        return None
    if (text and text in line and scope and scope in line and row["pins"]
            and set(row["pins"]) <= numbers(line) and named):
        return 0
    if named and set(_VALUE.findall(text)) & set(_VALUE.findall(line)):
        return 1
    return 2 if referenced else 3


def _ranges(ns):
    """Losslessly encode a sorted set of physical line numbers."""
    spans = []
    for n in sorted(set(ns)):
        if spans and spans[-1][-1] + 1 == n:
            spans[-1] = [spans[-1][0], n]
        else:
            spans.append([n])
    return ",".join("-".join(map(str, s)) for s in spans)


class Delivery9:
    """One instance per branch. Keep candidate locations, not extra file copies."""
    def __init__(self):
        self.files = {}
        self.posts = defaultdict(list)

    def bind(self, tag, files, table):
        if not files:
            return
        if not _LOC.fullmatch(tag) or any(not re.fullmatch(r"[\w.-]+", f) for f in files):
            raise ValueError("invalid history tag or file")
        ident = sha(fmt(files))
        if tag in self.files:
            if self.files[tag] != ident:
                raise ValueError("committed draft changed")
            return
        posts = []
        for fn, body in sorted(files.items()):
            for n, line in enumerate(body.splitlines(), 1):
                if not _informative(line):
                    continue
                for k, r in table.items():
                    kind = _match(line, k, r)
                    if kind is not None:
                        # Personal notes are only pointers, never public evidence.
                        if fn == "notes.md":
                            kind = max(kind, 2)
                        posts.append((k, (tag, fn, n, kind, _signature(r))))
        self.files[tag] = ident
        for k, post in posts:
            self.posts[k].append(post)

    def _visible(self, z, table):
        for t, files in z.history.items():
            if not _LOC.fullmatch(t) or int(t[1:]) >= z.t:
                raise ValueError("future draft")
            if t in self.files and self.files[t] != sha(fmt(files)):
                raise ValueError("wrong version of committed draft")
        if any(doc["utc"] > z.epoch for doc in z.db.values()):
            raise ValueError("future original")
        lines = {sid: doc["body"].splitlines() for sid, doc in z.db.items()}
        for k, r in table.items():
            if r.get("time", "") > z.epoch or r["key"] != k:
                raise ValueError("invalid ledger snapshot")
            for sid, ns in r["pins"].items():
                if sid not in z.db or not ns or not all(
                        type(n) is int and 1 <= n <= len(lines[sid]) for n in ns):
                    raise ValueError("unavailable original or invalid physical line")
        last = recent(z.history)[0]
        pointers, carry, lost = {}, {}, set()
        for k, r in table.items():
            sig = _signature(r)
            links, latest = [], []
            for t, fn, n, kind, stamp in self.posts.get(k, ()):
                if t not in z.history:
                    continue
                loc = f"{t}/{fn}#{n}"
                links.append((kind, -int(t[1:]), fn != "record.md", loc))
                if t == last and stamp == sig:
                    latest.append(kind)
            if links:
                kind, _, _, loc = min(links)
                pointers[k] = (loc, _KIND[kind])
            carry[k] = _KIND[min(latest)] if latest else "无同版"
            if min(latest, default=4) > 1 and any(
                    t in z.history and kind <= 1 and stamp == sig
                    for t, fn, n, kind, stamp in self.posts.get(k, ())):
                lost.add(k)
        return pointers, carry, lost, lines

    def query(self, z, table, rules, changed, task, limit=16384, resolve=None):
        return self._read(z, table, rules, changed, task, limit, resolve, True)

    def lookup(self, z, table, rules, changed, task, limit=4096, resolve=None):
        """Follow-up query. Do not charge for, or re-send, the entire latest draft."""
        return self._read(z, table, rules, changed, task, limit, resolve, False)

    def enable(self, z, table, rules, changed, resolve=None):
        """Add ASK to a private task desk. All other commands retain the old semantics."""
        base = z.s
        if isinstance(base, _Ask):
            base = base.base
        z.s = _Ask(base, lambda q: self.lookup(z, table, rules, changed, q, resolve=resolve))
        return "ASK 问题或事项键 按当前档案检索依据与历史指针。"

    def _read(self, z, table, rules, changed, task, limit, resolve, opening):
        if type(limit) is not int or limit < 128 or not task.strip():
            raise ValueError("invalid material budget or task")
        pointers, carry, lost, source_lines = self._visible(z, table)
        changes = set(changed) & table.keys()
        raw_first = bool(opening and z.now and not changes)
        terms, objects = _terms(task), names(task)
        citations = numbers(task) & z.db.keys()
        explicit, lexical, related, by_key = set(), {}, set(), set()
        for k, r in table.items():
            obj = k.split("/")[0]
            if _has(task, k):
                by_key.add(k)
            if (match(task, names(obj)) or
                    (objects and names(obj) & objects) or citations & r["pins"].keys()):
                explicit.add(k)
            profile = k + " " + r["scope"] + " " + r["text"] + " " + r["use"]
            lexical[k] = (5 * int(_has(task, obj)) + len(_terms(k) & terms) * 3
                          + len(_terms(profile) & terms))
            if set(r["pins"]) & z.links or names(obj) & z.watched:
                related.add(k)
        narrow = bool(explicit or by_key) or not opening or task.strip() != z.words.strip()
        if narrow:
            roots = by_key or explicit or {k for k in table if lexical[k] > 0}
        else:
            roots = changes | related | {k for k, r in table.items()
                    if lexical[k] or r["state"] != "valid" or k in pointers}
        # Keep AND/OR structure intact. Always include pending/revoked links as such.
        def priority(k):
            if narrow:
                return (-lexical[k], table[k]["state"] != "revoked", k)
            return (k not in changes, table[k]["state"] != "revoked",
                    k not in lost, not bool(rules.get(k)), k not in related, -lexical[k], k)
        ordered, seen, missing = [], set(), set()
        for seed in sorted(roots, key=priority):
            queue = deque([seed])
            while queue:
                k = queue.popleft()
                if k in seen:
                    continue
                seen.add(k)
                if k not in table:
                    missing.add(k)
                    continue
                ordered.append(k)
                for group in rules.get(k, ()):
                    queue.extend(group)

        # Records are provisional. A historical pointer never acquires current authority.
        notice = "仅按当次范围使用 valid。pending、revoked、future 及旧稿仅供核查，不能作为当前依据。"
        prefix = [notice]
        if raw_first:
            prefix.append("有新档但无已登记变化，优先直查新档，旧结论待对照。")
        if opening:
            if tokens(z.index) + 128 < limit:
                prefix.append("本班目录\n" + z.index)
            else:
                prefix.append("目录过长，见 INDEX。")
            left = limit - tokens("\n".join(prefix)) - 110
            prefix.append(z.work(max(0, left)) if left > 48 else "旧稿另查 HISTORY。")
        prefix.append("登记 [事项,状态,范围,内容,用途,原件行,前提组合,旧稿候选]。组内同时、组间任选，候选不证明采用。")
        header = "\n".join(prefix)
        if tokens(header) > limit-55:
            header = notice + " 目录和旧稿另查 INDEX、HISTORY。"
        row_space = max(0, int((limit - tokens(header) - 100) * (0.54 if narrow else 0.46)))
        if raw_first:
            row_space = 0
        # Bare-table callers may supply dangling or cyclic proofs. No gain of
        # authority on this boundary; delegated graph resolution may narrow it.
        permitted = {k for k in ordered if table[k]["state"] == "valid" and table[k]["pins"]
                     and ("purposes" not in table[k] or task in table[k]["purposes"])}
        ready = {k for k in permitted if not rules.get(k)}
        while True:
            extra = {k for k in permitted-ready
                     if any(group and set(group) <= ready for group in rules[k])}
            if not extra:
                break
            ready.update(extra)
        records, sent, history, hits = [], [], [], []
        def version(sid):
            doc = z.db[sid]
            return sha(fmt([doc["title"], doc["body"]]))

        for k in ordered:
            r = table[k]
            # Defer routine unchanged rows to raw retrieval. A reference alone never
            # counts as a complete substitute, even if its target remains unchanged.
            if (not narrow and k not in changes and r["state"] == "valid" and
                    carry[k] == "逐字" and not rules.get(k)):
                continue
            pin = {sid: _ranges(ns) for sid, ns in sorted(r["pins"].items())}
            link = pointers.get(k)
            state = "pending" if r["state"] == "valid" and k not in ready else r["state"]
            rec = [k, state, r["scope"], r["text"],
                   r["use"] if state == "valid" else "", pin, rules.get(k, []), link]
            if tokens(fmt(rec)) + 10 > row_space:
                continue
            if resolve:
                answer = resolve(k, task)
                if answer.get("key", k) != k:
                    raise ValueError("resolver returned a different claim")
                for proof in answer.get("proof", ()):
                    if any(i not in z.db or version(i) != v for i, v in proof["versions"].items()):
                        raise ValueError("mismatched version in support proof")
                if answer["state"] != state and answer["state"] == "valid":
                    raise ValueError("query tried to promote an unverified claim")
                rec[1], rec[4] = answer["state"], answer["use"] if answer["state"] == "valid" else ""
                if answer["hit"]:
                    hits.append(k)
            encoded = fmt(rec)
            row_space -= tokens(encoded) + 1
            if row_space < 0:
                raise ValueError("unexpected resolver expansion")
            records.append(encoded)
            sent.append(k)
            if link:
                history.append(link[0])
        gaps = sorted(missing | {p for k in sent for g in rules.get(k, []) for p in g if p not in sent})
        prefix = [header] + records
        prefix.append(f"按需选送 {len(sent)}/{len(ordered)} 项，未附前提 {len(gaps)} 项。缺件回查 READ、HISTORY，不能据缺失推定无。")
        header = "\n".join(prefix)
        if tokens(header) > limit:
            raise ValueError("insufficient budget for notice")
        # Anchor selection is independent from summary visibility. Previous claims
        # still need their raw lines when a new file is only a pointer or a paraphrase.
        anchors = defaultdict(set)
        for k in ordered:
            r = table[k]
            if not narrow and k not in changes and carry[k] == "逐字" and k not in related:
                continue
            for sid, ns in r["pins"].items():
                lines = source_lines[sid]
                anchors[sid].update(n for n in ns if _informative(lines[n-1]))
        anchors = {sid: ns for sid, ns in anchors.items() if ns}
        relevant = z.s.rank(task) if narrow else z.ranking()
        # Keep a quarter of remaining copy space available to newly arrived
        # material even when only the old sources were successfully annotated.
        if opening and z.now and not narrow and not raw_first:
            reserve = max(0, (limit - tokens(header) - 100) // 4)
            current = [sid for sid in anchors if sid in z.now]
            used = sum(tokens(z.s.render(i, sorted(anchors[i]))) for i in current)
            if used < reserve:
                new = list(dict.fromkeys([i for i in relevant if i in z.now] + list(z.new)))
                seeds = z.assemble([i for i in new if i not in current], {}, reserve - used)
                for sid, ns in seeds.items():
                    lines = source_lines[sid]
                    seq = ns if ns is not None else range(1, len(lines)+1)
                    keep = {n for n in seq if _informative(lines[n-1])}
                    if keep:
                        anchors[sid] = keep
        if raw_first:
            anchors = {}
            relevant = [i for i in relevant if i in z.now] + [*z.new, *relevant]
        order = list(dict.fromkeys([*sorted(citations), *anchors, *relevant]))
        shown = z.assemble(order, anchors, max(0, limit-tokens(header)-100))
        for sid, ns in list(shown.items()):
            text = source_lines[sid]
            if not any(_informative(text[i-1]) for i in (ns if ns is not None else range(1, len(text)+1))):
                del shown[sid]
        # Source IDs are immutable. The short digest disambiguates displayed versions.
        versions = {sid: version(sid) for sid in shown}
        def complete(pins):
            for sid, ns in pins.items():
                needed = {n for n in ns if _informative(source_lines[sid][n-1])}
                if (not needed or sid not in shown or
                        (shown[sid] is not None and not needed.issubset(shown[sid]))):
                    return False
            return bool(pins)

        while True:
            covered, partial = [], []
            for k in ordered:
                (covered if complete(table[k]["pins"]) else partial).append(k)
            risk = (set(partial) & (changes | lost)) - set(sent)
            summary = f"原件定位未齐 {len(partial)} 项，含未附摘要的变更或旧稿缺口 {len(risk)} 项。"
            if raw_first:
                summary += "有新档未登记变更，查原文。"
            packet = header + "\n" + summary + "".join(
                "\n版本 " + versions[sid][:12] + "\n" + z.render({sid: ns}) for sid, ns in shown.items())
            if tokens(packet) <= limit:
                break
            if not shown:
                if sent:
                    raise ValueError("insufficient budget for notice")
                packet = "材料超出预算。查 INDEX、HISTORY、READ；不得按旧稿直接行动。"
                break
            versions.pop(shown.popitem()[0])
        return dict(packet=packet, shown=shown, history=list(dict.fromkeys(history)), keys=sent,
                    coverage=carry, lost_cues=sorted(lost), exact_source_coverage=covered, unresolved_coverage=partial,
                    coverage_risk=sorted(risk), archive_fallback=raw_first,
                    hits=hits, missing=gaps, versions=versions, tokens=tokens(packet))


class _Ask:
    def __init__(self, base, lookup):
        self.base, self.lookup = base, lookup

    def __getattr__(self, name):
        return getattr(self.base, name)

    def run(self, ops):
        out = []
        for op in ops:
            if isinstance(op, str) and len(op.strip().splitlines()) == 1 and op.strip().upper().startswith("ASK "):
                out.append(self.lookup(op.strip().split(maxsplit=1)[1])["packet"])
            else:
                out.append(self.base.run([op]))
        return "\n".join(out)
