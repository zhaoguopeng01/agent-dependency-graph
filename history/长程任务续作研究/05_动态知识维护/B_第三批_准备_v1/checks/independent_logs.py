"""Audit four public modded-nanogpt trees, offline. Never import or run upstream code.
Usage: python3 -B checks/independent_logs.py /path/to/history.git [--create]
Without --create, compare with the accompanying report. No third-party libraries.
"""
from pathlib import Path
from collections import Counter, defaultdict
import argparse, hashlib, json, math, os, re, statistics, subprocess

REVS = (
    "7c24bc0a572c89aa394c0beccfbda46c1f2c93c3",
    "ca81d64087458b24a0c2c69dd00c460ee9faeaf2",
    "3d0d5d20bf9cc4010c58c5fe0b78349c2013ca4a",
    "d700b8724cbda3e7b1e5bcadbc0957f6ad1738fd",
)
TARGET = "new-train-seqlen--new-val-seqlen--new-fp8-scales"
OUT = Path(__file__).with_suffix(".json")


def require(cond, where):
    if not cond:
        raise ValueError(where)


def sha(b):
    return hashlib.sha256(b).hexdigest()


def stats(values):
    """One-sided t test from printed decimals. Integer df via integral of cos(theta)^(df-1)."""
    n = len(values)
    avg = statistics.mean(values)
    data = dict(n=n, mean=round(avg, 11))
    if n < 2:
        return data
    sd = statistics.stdev(values)
    require(sd > 0, "constant sample")
    t = (avg - 3.28) * math.sqrt(n) / sd
    def integral(theta):
        s, c = math.sin(theta), math.cos(theta)
        a, b = theta, s
        for j in range(2, n-1):
            a, b = b, (s*c**(j-1) + (j-1)*a)/j
        return a if n == 2 else b
    p = (1 + integral(math.atan(t/math.sqrt(n-1))) / integral(math.pi/2))/2
    data.update(sample_sd=round(sd, 11), p_less_nominal=round(p, 13))
    return data


def log_fields(raw, profiles):
    text = raw.decode("utf-8")
    sections = re.split(r"^={100}$", text, flags=re.M)
    require(len(sections) == 3, "log sections")
    code, env, _ = sections
    code_id = sha(code.encode())
    if code_id not in profiles:
        def read(pattern):
            hit, = re.findall(pattern, code, re.M)
            return hit
        head = read(r"^ +self\.lm_head = (.+)$")
        scales, = re.findall(r"w_s(?:cale)?=2\.0\*\*(\d+), grad_s(?:cale)?=2\.0\*\*(\d+)", head)
        def param(name):
            return math.prod(map(int, read(r"^ +" + name + r" = ([\d*]+) ").split("*")))
        positions = {name: [i for i, line in enumerate(code.splitlines(), 1) if re.search(pattern, line)]
            for name, pattern in {
                "fp8_head": r"self\.lm_head = ", "autocast_bf16": r'with torch\.autocast\("cuda", dtype=torch\.bfloat16\)',
                "params": r"^ +(val_tokens|num_iterations|seq_len|val_seq_len) = ",
                "inductor_assignment": r"^\s*torch\._inductor\.config\.",
                "reset_after_10": r"^\s*if step == 10:",
                "explicit_warmup": r"^warmup_steps = 10$", "restore_state": r"\.load_state_dict\(",
                "train_loaders": r"^\s*train_loader = distributed_data_generator",
            }.items()}
        profiles[code_id] = dict(seq_len=param("seq_len"), val_seq_len=param("val_seq_len"),
            iterations=param("num_iterations"), val_tokens=param("val_tokens"),
            fp8=("use_fp8=True" in head), fp8_exponents_w_grad=list(map(int, scales)),
            source_lines=positions)
    torch, = re.findall(r"^Running PyTorch (.+)$", env, re.M)
    cards = re.findall(r"^\|\s*(\d+)\s+NVIDIA H100\b", env, re.M)
    require(cards == list("01234567"), "GPU inventory")
    when, = re.findall(r"^(?:Mon|Tue|Wed|Thu|Fri|Sat|Sun) .+$", env, re.M)
    loss = [(i, m.groups()) for i, line in enumerate(text.splitlines(), 1)
            if (m := re.match(r"^step:(\d+)/(\d+) val_loss:(\d+\.\d+) train_time:(\d+)ms ", line))]
    i, (step, n, final, ms) = loss[-1]
    require(step == n and int(n) == profiles[code_id]["iterations"], "incomplete final validation")
    require(sum(a == b for _, (a,b,_,_) in loss) == 1, "multiple endpoints")
    times = [int(x) for x in re.findall(r"^step:1[01]/\d+ train_time:(\d+)ms ", text, re.M)]
    require(len(times) == 2 and (times[0] > times[1]) ==
            bool(profiles[code_id]["source_lines"]["reset_after_10"]), "clock reset")
    return dict(code_sha256=code_id, gpu_inventory=len(cards), torch=torch, gpu_clock_no_tz=when.strip(),
        validation_series_sha256=sha("\n".join(f"{a}:{v}" for _,(a,_,v,_) in loss).encode()),
        final_line=i, final_loss=float(final), train_ms=int(ms), train_ms_steps_10_11=times)


def summarize(rows):
    return dict(**stats([x["final_loss"] for x in rows]),
        mean_train_ms=round(statistics.mean(x["train_ms"] for x in rows), 4),
        code_counts=dict(Counter(x["code_sha256"] for x in rows)),
        distinct_series=len({x["validation_series_sha256"] for x in rows}))


def audit(repo):
    def git(*args):
        return subprocess.check_output(["git", "--no-replace-objects", "--git-dir="+str(repo), *args],
            env=dict(PATH=os.environ["PATH"], TMPDIR=os.environ.get("TMPDIR", "/tmp"),
                     GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull,
                     GIT_ALLOW_PROTOCOL="", GIT_NO_LAZY_FETCH="1"))
    profiles, logs, windows, targets, lists = {}, {}, {}, [], []
    occurrences = defaultdict(list)
    for index, commit in enumerate(REVS):
        paths = git("ls-tree", "-r", "-z", commit, "--", "README.md", "records").split(b"\0")
        files, groups, readmes = {}, defaultdict(list), {}
        for entry in paths:
            if not entry:
                continue
            meta, path = entry.decode().split("\t", 1)
            if not (path == "README.md" or path.startswith(("records/012625", "records/020125"))):
                continue
            mode, kind, oid = meta.split()
            require(kind == "blob" and mode.startswith("100"), path)
            raw = git("cat-file", "blob", oid)
            require(hashlib.sha1(b"blob %d\0"%len(raw) + raw).hexdigest() == oid, path)
            key = sha(raw)
            files[path] = dict(blob=oid, sha256=key)
            occurrences[key].append([commit[:7], path])
            if path.endswith("README.md"):
                readmes[path] = raw.decode()
            elif path.endswith(".txt"):
                if key not in logs:
                    logs[key] = log_fields(raw, profiles)
                groups[Path(path).parent.name].append(key)
        root = readmes.pop("README.md")
        ((source, note),) = readmes.items()
        hit = re.search(r"(?m)^accs\s*=\s*\[([0-9.,\s]+)\]", note)
        require(hit, source)
        values = [float(x.strip()) for x in hit[1].split(",")]
        claim, = [(i,s) for i,s in enumerate(note.splitlines(),1) if s.startswith("# p=")]
        require("ttest_1samp(accs, 3.28, alternative='less')" in note, source)
        nominal = stats(values)
        p_note = claim[1].split("=")[1].split()[0]
        require(round(nominal["p_less_nominal"], len(p_note.split(".")[1])) == float(p_note), source)
        lists.append(values)
        sample = groups[TARGET if index == 1 else Path(source).parent.name]
        targets.append(sample)
        require(len(sample) == len(set(sample)), "duplicate raw log")
        shown = [logs[h]["final_loss"] for h in sample]
        rows = []
        for i, line in enumerate(root.splitlines(), 1):
            m = re.match(r"^(21|22) \| ([\d.]+) minutes .*\[log\]\(([^)]+)\)", line)
            if m:
                linked = logs[files[m[3]]["sha256"]]
                rows.append(dict(record=int(m[1]), line=i, displayed_minutes=float(m[2]), log=m[3],
                    final_log_minutes=round(linked["train_ms"]/60000, 8),
                    final_loss_listed=linked["final_loss"] in values))
        full = [key for g in groups.values() for key in g]
        require(len(full) == len(set(full)), "duplicate logs within tree")
        windows[commit[:7]] = dict(commit=commit, files=files, n_logs=len(full), records=rows,
            groups={g:summarize([logs[k] for k in keys]) for g,keys in groups.items()},
            list_source=source, list_line=note.count("\n",0,hit.start())+1, loss_values=values,
            list_stats=nominal, stated_p_line=claim[0], stated_p_text=claim[1],
            passes_nominal_p_only=nominal["p_less_nominal"] < .01,
            list_matches_012625_target_log_multiset=Counter(values)==Counter(shown),
            root_p_rule_line=next(i for i,s in enumerate(root.splitlines(),1) if "p<0.01" in s))
    a,b,c,d = map(set,targets)
    x,y,z,w = lists
    require(a < b and c < b and c < d, "target overlap")
    require(Counter(x) < Counter(y) and y == z == w[:len(z)], "README relationship")
    require(Counter(y)-Counter(x) == Counter(logs[h]["final_loss"] for h in b-a), "six new endpoints")
    return dict(scope="仅查四棵树中的根 README、012625 及 020125。按内容哈希核对日志，数列按保留重复次数的数值比较。时间采用最终验证行。源代码哈希取日志开头到第一行 100 个等号之前。GPU 时钟未注明时区。",
        limits="按公开四位小数复算单侧 t 检验，仅描述名义值。不能据此确认独立性、统一实现、择样情况、连续检验后的误报率或额外数值的运行身份。根表记录与抽样日志的时间分列。",
        paired=dict(list_sizes=list(map(len,lists)), target_logs=list(map(len,targets)),
            initial_reused=len(a&b), added_to_target=summarize([logs[k] for k in sorted(b-a)]),
            master_log_reused_from_target=len(c&b), unchanged_30=(y==z==w[:len(z)]),
            appended_entries=stats(w[len(z):]), all_log_occurrences=sum(r["n_logs"] for r in windows.values()),
            distinct_log_blobs=len(logs), cross_tree_log_duplicates=sum(len(v)>1 for k,v in occurrences.items() if k in logs)),
        snapshots=windows, repeated_files={k:v for k,v in occurrences.items() if len(v)>1},
        logs=logs, embedded_sources=profiles)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("repo", type=Path)
    ap.add_argument("--create", action="store_true")
    args = ap.parse_args()
    result = audit(args.repo.resolve(strict=True))
    rendered = json.dumps(result, ensure_ascii=False, sort_keys=True, indent=1, allow_nan=False)+"\n"
    if args.create:
        with OUT.open("x", encoding="utf-8") as dest:
            dest.write(rendered)
    else:
        require(OUT.read_bytes()==rendered.encode(), "report mismatch")
    print(json.dumps(result["paired"], sort_keys=True))
    for tag, row in result["snapshots"].items():
        print(tag, row["n_logs"], row["list_stats"], row["list_matches_012625_target_log_multiset"])
