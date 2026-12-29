"""Deterministic, offline reconstruction of public Go proposal evidence."""
import argparse
import csv
import hashlib
import io
import json
import re
from collections import Counter, defaultdict
from pathlib import Path

from capture import ROOT, SRC, JULY, API_DATES

OUT = ROOT / "tables"
PROTOCOL_SHA = "d7366c38dc9f436899e5c34986996cead1f51e644fe437e3bcd7fdb1a765cd04"
DIS = "Discussions (not yet proposals)"
STATES = ("Accepted","Declined","Likely Accept","Likely Decline","Active","Hold")
HEADINGS = (DIS,) + STATES


def require(test, diagnostic):
    if not test:
        raise ValueError(diagnostic)


def items(name):
    return [json.loads(line) for line in (SRC / name).read_text(encoding="utf-8").splitlines()]


def jsondata(name):
    return json.loads((SRC / name).read_text(encoding="utf-8"))


def as_csv(rows):
    require(rows,"empty table")
    buf = io.StringIO(newline="")
    writer = csv.DictWriter(buf, fieldnames=list(rows[0]), lineterminator="\n")
    writer.writeheader()
    for row in rows:
        require(set(row)==set(rows[0]), "inconsistent columns")
        writer.writerow(row)
    return buf.getvalue().encode("utf-8-sig")


def index_minutes():
    raw = items("minutes.jsonl")
    require(len(raw)==240 and len({v["url"] for v in raw})==240, "minutes snapshot")
    require([v["created_at"] for v in raw] == sorted(v["created_at"] for v in raw), "source order")
    meta, meetings = [], []
    for entry in raw:
        body = entry["body"]
        dates = re.findall(r"(?m)^(?:\*\*)?(20\d\d-\d\d-\d\d)",body)
        require(len(dates)<=1, entry["url"])
        date = dates[0] if dates else ""
        header = {"meeting":date,"posted_utc":entry["created_at"],"updated_utc":entry["updated_at"],
                  "type":"dated" if date else "notice_or_correction", "url":entry["url"]}
        meta.append(header)
        if not date:
            continue
        rows = []
        heading = "legacy"
        seen_headings = []
        lines = body.splitlines()
        for n, line in enumerate(lines):
            if line.startswith("**") and line.endswith("**") and line[2:-2] in HEADINGS:
                heading = line[2:-2]
                seen_headings.append(heading)
                continue
            if not line.startswith("- ") or line=="- none":
                continue
            m = re.search(r"\[#(\d+)\]\(https://[^\)]+\)|^- #(\d+)\b",line)
            require(m, (line, entry["url"]))
            number = int(m[1] or m[2])
            if date.startswith("2024"):
                new = re.fullmatch(r"- \*\*(.*?)\*\* \[#(\d+)\]\(https://go.dev/issue/(\d+)\)",line)
                require(new and new[2]==new[3] and number==int(new[2]),line)
                title = new[1]
                j = n+1
                notes = []
                while j<len(lines) and lines[j].startswith("  - "):
                    notes.append(lines[j][4:])
                    j+=1
                note = " | ".join(notes)
                require(bool(note)==(heading != DIS), (number,heading,note))
            else:
                title, note = "", ""
            rows.append({"meeting":date,"issue":number,"status":heading,"title":title,
                         "note":note,"posted_utc":entry["created_at"],"minutes":entry["url"],
                         "issue_url":"https://github.com/golang/go/issues/"+str(number)})
        if date.startswith("2024"):
            require(tuple(seen_headings)==HEADINGS, (date,seen_headings))
            require(len(rows)==len({v["issue"] for v in rows}), date+" duplicate id")
            require(len([l for l in lines if l.startswith("  - ")])==sum(len(v["note"].split(" | ")) for v in rows if v["status"]!=DIS),
                    date+" ambiguous continuation")
        meetings.append((date,rows))
    return meta,meetings


def history(meetings):
    latest = {}
    prior = {}
    resolutions = Counter()
    annual, discussion, irregular, transitions = [],[],[],Counter()
    for idx,(date,rows) in enumerate(meetings):
        now = {}
        for row in rows:
            key = row["issue"]
            status = row["status"]
            if status == DIS:
                if date.startswith("2024"):
                    discussion.append(row)
                continue
            if date.startswith("2024"):
                last_idx, last = latest.get(key,(None,{}))
                if key in prior:
                    origin = "prior_meeting"
                elif last:
                    origin = "earlier_meeting"
                else:
                    origin = "first_observed"
                prev = prior.get(key,{}).get("status","absent")
                last_status = last.get("status","")
                transitions[prev,status]+=1
                note = row["note"]
                special = []
                if status in ("Accepted","Declined") and resolutions[key]:
                    special.append("repeated_decision_id")
                if (last_status in ("Accepted","Declined") and status not in ("Accepted","Declined")) or "un-accepted" in note:
                    special.append("returned_after_decision")
                if last_status.startswith("Likely ") and status in ("Active","Hold"):
                    special.append("returned_after_likely")
                if "accidentally dropped" in note:
                    special.append("known_omission")
                if "removed from proposal process" in note or note=="approve":
                    special.append("status_note_exception")
                if "accepted previously" in note:
                    special.append("prior_decision_amended")
                full = dict(row,previous_meeting=meetings[idx-1][0], prior_status=prev,
                            observed_in=origin, last_seen=last.get("meeting",""),
                            last_seen_status=last_status,
                            intervening_records=idx-last_idx-1 if last else "",
                            last_seen_url=last.get("minutes",""),
                            note_repeated_from_prior=int(key in prior and prior[key]["note"]==note and prev==status),
                            flags="|".join(special))
                annual.append(full)
                if special:
                    irregular.append(full)
            if status in ("Accepted","Declined"):
                resolutions[key] += 1
            now[key] = row
        latest.update({k:(idx,v) for k,v in now.items()})
        prior = now
    return annual,discussion,irregular,[dict(previous=a,current=b,n=n) for (a,b),n in sorted(transitions.items())]


def release_lines():
    all_rows = []
    editions = jsondata("editions.json")
    for n,tag in sorted(editions.items()):
        body = (SRC/("go1."+n+".txt")).read_bytes()
        sha = hashlib.sha1(("blob %d\0" % len(body)).encode()+body).hexdigest()
        require(sha == tag["sha"], "Git blob hash "+n)
        require(tag["released"] == API_DATES[n], "release calendar")
        for pos,line in enumerate(body.decode().splitlines(),1):
            m = re.search(r"#(\d+)\s*$", line)
            all_rows.append({"issue":int(m[1]) if m else "","version":"go1."+n+".0",
                             "release_date":tag["released"], "line":pos,"declaration":line,
                             "url":tag["url"]+"#L"+str(pos)})
    return all_rows


def crosswalk(annual, api):
    accepted = [r for r in annual if r["status"]=="Accepted"]
    issued = defaultdict(list)
    for row in accepted:
        issued[row["issue"]].append(row)
    decisions, joined, distinct = [], [], []
    for row in accepted:
        hits = [line for line in api if line["issue"]==row["issue"]]
        cutoff = row["posted_utc"][:10]
        eligible = [line for line in hits if line["release_date"] > cutoff]
        values = {n:sum(line["version"]=="go1."+n+".0" for line in eligible) for n in API_DATES}
        decisions.append(dict(meeting=row["meeting"], issue=row["issue"], title=row["title"], note=row["note"],
                              posted_utc=row["posted_utc"], prior_status=row["prior_status"],
                              n_123=values["23"],n_124=values["24"],n_125_extension=values["25"],
                              primary_hit=int(bool(values["23"]+values["24"])),
                              through_125_hit=int(bool(eligible)),
                              pre_or_same_date_lines=len(hits)-len(eligible),
                              minutes=row["minutes"],issue_url=row["issue_url"]))
    for issue,rows in issued.items():
        last = rows[-1]
        lookup = [v for v in decisions if v["issue"]==issue][-1]
        distinct.append(dict(issue=issue, n_accepted_rows=len(rows), first_accepted=rows[0]["meeting"],
                             last_accepted=last["meeting"], last_title=last["title"],
                             last_posted_utc=last["posted_utc"],
                             **{key:lookup[key] for key in ("n_123","n_124","n_125_extension",
                               "primary_hit","through_125_hit","pre_or_same_date_lines","minutes","issue_url")}))
    for line in api:
        matched = issued.get(line["issue"])
        if not matched:
            continue
        last = matched[-1]
        timing = "after" if line["release_date"]>last["posted_utc"][:10] else "pre_or_same_day"
        joined.append(dict(line, last_accepted=last["meeting"], last_posted_utc=last["posted_utc"],
                           timing=timing, minutes=last["minutes"]))
    return decisions,distinct,joined


def scope(text):
    """Strip fixed moderation boilerplate only. Preserve references and all details."""
    lines = text.strip().replace("\r\n","\n").splitlines()
    require(lines, "empty comment")
    if lines[0].startswith("No change in consensus, so **[accepted]"):
        require(lines[1].startswith("This issue now tracks"),lines[:2])
        lines = lines[2:]
    elif lines[0].startswith("Based on the discussion above, this proposal seems like a **[likely accept]"):
        lines = lines[1:]
    else:
        raise ValueError("Unexpected template: "+lines[0][:80])
    if lines and lines[0].endswith("for the proposal review group"):
        lines = lines[1:]
    return "\n".join(lines).strip()


def july_cases(decisions,joined,meetings):
    selected = [v for v in decisions if v["meeting"].startswith("2024-07")]
    require([v["issue"] for v in selected] == JULY, "July rule")
    opened = {o["number"]:o for hour in ("16","17") for o in jsondata("opened_2024-06-04-"+hour+".json")}
    require(set(opened)=={67812,67813,67814,67819}, "GH Archive events")
    for event in opened.values():
        require(event["body_sha256"]==hashlib.sha256(event["body"].encode()).hexdigest(),event["url"])
    require(len(re.findall(r"(?m)^- .+", opened[67819]["body"]))==20,"type list")
    require("type Protocol uint64" in opened[67814]["body"],"old protocol proposal")
    comments = items("issues.jsonl")
    before_approval = jsondata("july_index.json")
    require(len(before_approval)==len({v["comment"] for v in before_approval})==193, "July comment index")
    commits = {c["issue"]:c for c in jsondata("commits.json")}
    coding = {int(k):v for k,v in jsondata("july_coding.json").items()}
    require(set(coding)==set(JULY), "check manual rows")
    dates = [d for d,_ in meetings]
    rows, references, outcomes = [],[],[]
    for decision in selected:
        number = decision["issue"]
        packet = [e for e in comments if f"/issues/{number}#" in e["url"]]
        previous, = [e for e in packet if "likely accept]" in e["body"]]
        accepted, = [e for e in packet if e["body"].lstrip().startswith("No change in consensus, so")]
        idx = dates.index(decision["meeting"])
        prior_date, prior_rows = meetings[idx-1]
        before_date, before_rows = meetings[idx-2]
        require(any(x["issue"]==number and x["status"]=="Likely Accept" for x in prior_rows), "prior state")
        require(prior_date<=previous["created_at"][:10]<decision["meeting"], "prior timing")
        require(decision["meeting"]<=accepted["created_at"][:10] and
                accepted["created_at"]<=decision["posted_utc"], "decision timing")
        require(previous["created_at"]==previous["updated_at"] and
                accepted["created_at"]==accepted["updated_at"], "edited official record")
        prev = scope(previous["body"])
        curr = scope(accepted["body"])
        if prev!=curr:
            require(number==67057 and prev.replace("over from the standard","using the standard")==curr,
                    "scope change needs review")
        current_packet = [e for e in packet if previous["created_at"]<e["created_at"]<=accepted["created_at"]]
        brief = [e for e in before_approval if e["issue"]==number]
        require(brief[-1]["at"]==accepted["created_at"], "cutoff index")
        recent = [e["comment"] for e in brief if previous["created_at"]<e["at"]]
        require(recent==[int(v["url"].split("-")[-1]) for v in current_packet],"missing current post")
        prior_posts = [e["comment"] for e in brief if before_rows[0]["posted_utc"]<e["at"]<=previous["created_at"]]
        meta = coding[number]
        terms = meta["required"]
        req = lambda t: all(x in t for x in terms)
        require(not req(decision["title"]), "title may be sufficient")
        origin,origin_url,when = "current","",""
        if req(curr):
            origin = "current"
        elif req(curr+"\n"+prev):
            origin = "previous"
        else:
            event = opened[number]
            url = event["url"]+"#issue-"+str(event["issue_id"])
            require(url in curr and url in prev,"missing or changed dereference path")
            require(prior_posts==[int(previous["url"].split("-")[-1])], "more evidence in prior window")
            require(len(current_packet)==1,"more evidence in current window")
            require(event["created_at"]<before_date,"cannot classify as earlier")
            require(req(event["body"]) and all(k in curr for k in meta.get("override",[])),"unresolved field")
            require(not any(req(e["body"]) for e in current_packet), "recent material overlooked")
            origin,origin_url,when = "earlier",url,event["created_at"]
        rows.append(dict(issue=number, meeting=decision["meeting"], title=decision["title"],
                         title_gap=meta["gap"], two_meetings_back=before_date, prior_meeting=prior_date,
                         preceding_notice_utc=previous["created_at"], acceptance_utc=accepted["created_at"],
                         minutes_posted_utc=decision["posted_utc"],
                         prior_window_post_count=len(prior_posts), count_new_posts_including_acceptance=len(current_packet),
                         same_notice_body=int(prev==curr), minimal_window=origin,
                         scope_at_approval=meta["scope"], history_effect=meta["history"], change_note=meta["change"],
                         required_text=" | ".join(terms), override_text=" | ".join(meta.get("override",[])),
                         old_target_utc=when, old_target=origin_url, prior_notice=previous["url"],
                         acceptance=accepted["url"], minutes=decision["minutes"]))
        for e in packet:
            if e["created_at"] < previous["created_at"]:
                role="earlier_context"
            elif e["created_at"] == previous["created_at"]:
                role="previous_notice"
            elif e["created_at"]<accepted["created_at"]:
                role="intervening"
            elif e["created_at"]==accepted["created_at"]:
                role="acceptance"
            else:
                role="post_acceptance"
            references.append(dict(issue=number,role=role,posted=e["created_at"],edited=e["updated_at"],
                                   url=e["url"],text=e["body"].strip()))
        com = commits.get(number,{})
        if com:
            require(com["committed"]>accepted["created_at"] and com["committed"][:10]<="2025-08-12",com)
            require("#"+str(number) in com["reference"] and com["url"].endswith(com["sha"]),com)
            require(all(k in "\n".join(com["added_declarations"]) for k in meta["verified"]), "unverified declaration")
        else:
            require(not meta["verified"],"missing commit")
        declarations = [v["declaration"] for v in joined if v["issue"]==number and v["version"]=="go1.24.0"]
        if declarations:
            require(sorted(declarations)==sorted(com["added_declarations"]), "release differs from commit")
        if number==67813:
            require(not any("StrictMaxConcurrentRequests" in l for l in declarations), "deferred field")
        if number==67814:
            require(not any("HTTP3" in l for l in declarations),"unexpected HTTP3")
        outcomes.append(dict(issue=number,accepted_utc=accepted["created_at"],commit_utc=com.get("committed",""),
                             repo=com.get("repo",""),commit=com.get("url",""),source_file=com.get("filename",""),
                             checked_declarations=" | ".join(meta["verified"]),n_123=decision["n_123"],
                             n_124=decision["n_124"],n_125_extension=decision["n_125_extension"],
                             observation=meta["audit"]))
    return rows,references,outcomes


def notices(annual,meetings):
    """Post-exploration structure audit. No assumption that a link is needed."""
    from datetime import datetime
    def diff_seconds(a,b):
        return (datetime.fromisoformat(a.replace("Z","+00:00"))-
                datetime.fromisoformat(b.replace("Z","+00:00"))).total_seconds()
    raw = items("annual_notices.jsonl")
    require(len({r["url"] for r in raw})==len(raw), "duplicate issue comment")
    originals = {r["url"]:r for r in items("notices_as_posted.jsonl")}
    require(set(originals)=={x["url"] for x in raw if x["created_at"]!=x["updated_at"]}, "unverified edit")
    for r in raw:
        if r["url"] in originals:
            base = originals[r["url"]]
            require(scope(base["body"])==scope(r["body"]), r["url"]+" amended approval")
            require(base["created_at"]==r["created_at"], "creation date mismatch")
    raw = [originals.get(r["url"],r) for r in raw]
    targets = {row["issue"]:row for row in jsondata("target_dates.json")}
    dates = [d for d,_ in meetings]
    paired, audit, used, matched_targets = [],[],set(),set()
    for v in annual:
        if v["status"]!="Accepted":
            continue
        key, date = v["issue"],v["meeting"]
        idx = dates.index(date)
        joint = [c for c in raw if f"/issues/{key}#" in c["url"]]
        matched = [c for c in joint if c["body"].lstrip().startswith("No change in consensus, so")
                   and abs(diff_seconds(c["created_at"],v["posted_utc"]))<=86400]
        require(len(matched)<=1, "multiple acceptance matches")
        cols = dict(meeting=date,issue=key,minutes=v["minutes"],minutes_posted_utc=v["posted_utc"],
                    prior_status=v["prior_status"])
        if not matched:
            paired.append(dict(cols, notice_utc="",notice_url="",notice_recovered=0,
                               prior_notice="",prior_notice_utc="",repeat_text="not_paired",
                               form="no_new_template",reference="",target_kind="",target_created_utc="",
                               target_origin="",target_edited_after="", scope_words=""))
            continue
        end, = matched
        require(end["url"] not in used,"reused acceptance")
        used.add(end["url"])
        text = scope(end["body"])
        previous_meeting = meetings[idx-1][1][0]["posted_utc"]
        previous2 = meetings[idx-2][1][0]["posted_utc"]
        likely = [c for c in joint if c["body"].lstrip().startswith("Based on the discussion above,")
                  and abs(diff_seconds(c["created_at"],previous_meeting))<=86400
                  and c["created_at"]<end["created_at"] and v["prior_status"]=="Likely Accept"]
        require(len(likely)<=1,"multiple prior notices")
        prev = likely[0] if likely else {}
        if prev:
            same = "same" if scope(prev["body"])==text else "different"
        else:
            same = "not_paired"
        links = re.findall(rf"https://github.com/golang/go/issues/{key}#issue(?:comment)?-\d+", text)
        pointer = 'details are in the top comment' in text.lower()
        target = {}
        target_period = ""
        changed_after = ""
        if links or pointer:
            require(len(links)+int(pointer)==1, "ambiguous reference")
            target = targets[key]
            matched_targets.add(key)
            if links:
                require(links[0]==target["url"],"target mismatch")
            else:
                require(target["kind"]=="top_text","text pointer")
            stamp = target["created_at"]
            upper = prev["created_at"] if prev else previous_meeting
            require(stamp<=end["created_at"],"future reference")
            target_period = "current" if stamp>upper else "prior" if stamp>previous2 else "earlier"
            if target["comment_last_edit"]:
                changed_after = int(target["comment_last_edit"]>end["created_at"])
            else:
                changed_after = "opening_archived" if key in {67813,67819,67143} else "issue_body_history_not_tested"
            if pointer:
                form = "top_by_words"
            elif re.search(r', (?:plus |but using |except using )', text):
                form = "pointer_with_change"
            elif re.search(r'API given in',text):
                form = "named_feature_with_pointer"
            else:
                form = "pointer"
            audit.append(dict(issue=key, notice=end["url"],origin=target_period,
                              target_utc=stamp, previous2_minutes_utc=previous2,
                              prior_cutoff_utc=upper, prior_cutoff_source="issue" if prev else "minutes",
                              approval_utc=end["created_at"],target=target["url"],
                              target_edited_after=changed_after,form=form,scope_text=text))
        else:
            form = "no_same_issue_pointer"
        paired.append(dict(cols,notice_utc=end["created_at"],notice_url=end["url"],
                           notice_recovered=int(end["url"] in originals),prior_notice=prev.get("url",""),
                           prior_notice_utc=prev.get("created_at",""),repeat_text=same,
                           form=form,reference=target.get("url",""),target_kind=target.get("kind",""),
                           target_created_utc=target.get("created_at",""),target_origin=target_period,
                           target_edited_after=changed_after,scope_words=len(text.split())))
    require(matched_targets==set(targets), "unmatched targets")
    require(used=={c["url"] for c in raw if c["created_at"]>="2024" and c["body"].lstrip().startswith("No change")}, "orphan rows")
    return paired,audit


def supplement(pairs, joined):
    """Checks chosen after the July population was frozen. Keep their counts apart."""
    by_comment = {int(v["url"].split("-")[-1]):v for v in items("issues.jsonl")}
    commits = {v["issue"]:v for v in jsondata("commits.json")}
    alias, = jsondata("opened_2024-05-02-17.json")
    require(alias["body_sha256"]==hashlib.sha256(alias["body"].encode()).hexdigest(), "Alias event")
    require({r["issue"] for r in pairs if r["target_origin"]=="prior"}=={53367,67143}, "two prior targets")
    def approval(issue):
        return next(v for v in pairs if v["issue"]==issue and v["notice_utc"])
    def lines(issue):
        return [x for x in joined if x["issue"]==issue]
    def target(issue):
        return approval(issue)["reference"]
    def link(comment):
        return by_comment[comment]["url"]
    names = ["TypeParams","TypeArgs","SetTypeParams","Origin"]
    require(all(") "+name+"(" in alias["body"] and any(") "+name+"(" in v["declaration"] for v in lines(67143))
                for name in names), "Alias method names")
    require(target(67143)==alias["url"]+"#issue-"+str(alias["issue_id"]),"Alias reference")
    require(len(lines(67143))==4, "Alias coverage")
    require("Kind BlockKind" in by_comment[1932635714]["body"] and
            "Kind  BlockKind" in "\n".join(commits[53367]["added_declarations"]), "BlockKind")
    require(target(53367)==link(1932635714),"field reference")
    require("EmbeddedTypes() func(func(Type) bool)" in by_comment[2037717088]["body"] and
            any("EmbeddedTypes() iter.Seq[Type]" in x["declaration"] for x in lines(66626)),"iterator override")
    require("Duplicate of #61777" in by_comment[2161321951]["body"], "duplicate target")
    require("WriteComparable" not in by_comment[2187122376]["body"] and
            "WriteComparable" in by_comment[2274408142]["body"] and
            len(lines(54670))==2, "reapproval")
    require("[active column]" in by_comment[2194662521]["body"], "return to active")
    require("MarshalJSON" in by_comment[1984999987]["body"] and "ExpiresIn" in by_comment[2289493342]["body"],
            "proposal correction")
    examples = [
        (53367,"上期评论",link(1932635714),approval(53367)["notice_url"],commits[53367]["url"],
         "2 月 7 日字段提议经链接继续有效，2 月 22 日扩展仓合入 Kind BlockKind。"),
        (67143,"上期原帖",target(67143),approval(67143)["notice_url"],lines(67143)[0]["url"],
         "5 月 2 日原帖列四个方法，5 月 15 日仅引用，1.23 清单中可逐项对应。"),
        (66626,"更早清单加当期覆盖",target(66626),approval(66626)["notice_url"],lines(66626)[0]["url"],
         "原清单写显式函数类型，正式通知要求使用 iter.Seq，1.24 清单证实。"),
        (67811,"同一工作有两个号",link(2161321951),approval(67813)["notice_url"],commits[61777]["url"],
         "原帖提到的写超时依赖已改为 #61777。不可把旧号关闭当作取消该功能。"),
        (54670,"接受后退回再接受",link(2187122376),link(2274408142),commits[54670]["url"],
         "最初接受一个函数，退回后新增 WriteComparable，最终提交两个函数。"),
        (65238,"接受后改签名",approval(65238)["notice_url"],link(2000380727),lines(65238)[0]["url"],
         "3 月 27 日纪要回顾先前接受并更新签名，不能重复计算交付。"),
        (61417,"提案人反对后重议",link(1984999987),link(1985132458),link(2289493342),
         "3 月对序列化行为有分歧，8 月改为新增 ExpiresIn 字段。此例只核到审批。")
    ]
    return [dict(issue=i,scenario=reason,earlier=early,decision_or_correction=change,check=proof,note=detail)
            for i,reason,early,change,proof,detail in examples]


def compute():
    require(hashlib.sha256((ROOT/"PROTOCOL.md").read_bytes()).hexdigest()==PROTOCOL_SHA,"protocol changed")
    index, meetings = index_minutes()
    annual, discussion, irregular, transitions = history(meetings)
    api = release_lines()
    decisions, distinct, joined = crosswalk(annual, api)
    pairs, links = notices(annual,meetings)
    cases, references, outcomes = july_cases(decisions,joined,meetings)
    special = supplement(pairs,joined)
    pair_lookup={(v["issue"],v["meeting"]):v for v in pairs}
    for row in distinct:
        paired=pair_lookup[row["issue"],row["last_accepted"]]
        for k in ("notice_url","form","repeat_text","target_origin"):
            row[k]=paired[k]
    calendar = []
    for date,rows in meetings:
        if date.startswith("2024"):
            counts = Counter(x["status"] for x in rows)
            calendar.append(dict(meeting=date, posted_utc=rows[0]["posted_utc"],
                                 proposals=len(rows)-counts[DIS], nonproposal=counts[DIS],
                                 **{state:counts[state] for state in STATES}, minutes=rows[0]["minutes"]))
    stats = {
        "comments_through_2024":len(index), "comments_2024":sum(v["posted_utc"].startswith("2024") for v in index),
        "dated_2024":len(calendar), "excluded_discussion_rows":len(discussion),
        "proposal_periods":len(annual), "proposal_ids":len({v["issue"] for v in annual}),
        "by_state":Counter(r["status"] for r in annual),
        "document_presence":Counter(v["observed_in"] for v in annual),
        "same_status_and_notes":sum(r["note_repeated_from_prior"] for r in annual),
        "active_ongoing_rows":sum(r["status"]=="Active" and r["note"]=="discussion ongoing" for r in annual),
        "multi_note_rows":sum(" | " in v["note"] for v in annual),
        "decision_entries":sum(v["status"] in STATES[:2] for v in annual),
        "decision_ids":len({v["issue"] for v in annual if v["status"] in STATES[:2]}),
        "prior_likely_matched":sum((v["status"],v["prior_status"]) in
                                   (("Accepted","Likely Accept"),("Declined","Likely Decline")) for v in annual),
        "accepted_rows":len(decisions), "accepted_ids":len(distinct),
        "notices_paired":sum(bool(v["notice_url"]) for v in pairs),
        "notice_ids":len({v["issue"] for v in pairs if v["notice_url"]}),
        "notice_format":Counter(v["form"] for v in pairs),
        "comparison_to_prior_notice":Counter(v["repeat_text"] for v in pairs),
        "reference_target_first_posted":Counter(v["origin"] for v in links),
        "source_edits":Counter(str(v["target_edited_after"]) for v in links),
        "release_lines_inspected":len(api),
        "later_api_lines":Counter(v["version"] for v in joined if v["timing"]=="after"),
        "matched_before_or_same_day":sum(v["timing"]!="after" for v in joined),
        "per_release_ids":{k:sum(v[k]>0 for v in distinct) for k in ("n_123","n_124","n_125_extension")},
        "primary_hit_rows":sum(v["primary_hit"] for v in decisions),
        "primary_hit_ids":sum(v["primary_hit"] for v in distinct),
        "primary_id_target_origin":Counter((v["target_origin"] or v["form"]) for v in distinct if v["primary_hit"]),
        "through_125_hit_ids":sum(v["through_125_hit"] for v in distinct),
        "july_cases":len(cases), "july_minimal_window":Counter(v["minimal_window"] for v in cases),
        "july_same_body":sum(v["same_notice_body"] for v in cases),
        "july_commit":sum(bool(v["commit"]) for v in outcomes),
        "july_124_ids":sum(v["n_124"]>0 for v in outcomes),
        "july_with_commit_by_window":Counter(v["minimal_window"] for v,r in zip(cases,outcomes) if r["commit"])
    }
    require(len(annual)==1379 and len({(v["meeting"],v["issue"]) for v in annual})==1379,"proposal population")
    require(sum(v["proposals"] for v in calendar)==len(annual) and len(calendar)==40,"calendar")
    require(len(distinct)==149 and len(decisions)==len(pairs)==151,"acceptance population")
    require(len(cases)==10 and len(outcomes)==10 and len(joined)==316,"joined outcomes")
    require(stats["primary_hit_ids"]==54 and stats["through_125_hit_ids"]==57,"release coverage")
    require(stats["comparison_to_prior_notice"]=={"same":140,"different":2,"not_paired":9},"notice pairing")
    require(stats["reference_target_first_posted"]=={"earlier":38,"prior":2},"target times")
    require(stats["july_minimal_window"]=={"current":8,"earlier":2},"July coding")
    sets = dict(minutes_index=index, calendar_2024=calendar, proposal_periods=annual, discussions_excluded=discussion,
                transitions=transitions, exceptions=irregular, accepted_periods=decisions, accepted_ids=distinct,
                api_matches=joined, acceptance_notices=pairs, notice_targets=links, july_scope=cases,
                july_evidence=references, july_outcomes=outcomes, supplementary_cases=special)
    result = {key+".csv":as_csv(rows) for key,rows in sets.items()}
    result["summary.json"]=(json.dumps(stats,ensure_ascii=False,indent=2,sort_keys=True)+"\n").encode()
    return result


def files_to_check():
    return sorted(p for p in ROOT.rglob("*") if p.is_file() and not p.is_symlink()
                  and p.name not in {"SHA256SUMS",".DS_Store"} and "__pycache__" not in p.parts)


def checksum_manifest():
    return "".join(hashlib.sha256(path.read_bytes()).hexdigest()+"  "+path.relative_to(ROOT).as_posix()+"\n"
                   for path in files_to_check())


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    g=parser.add_mutually_exclusive_group()
    g.add_argument("--build",action="store_true",help="regenerate tables from archived source without altering checksums")
    g.add_argument("--verify",action="store_true",help="default, no writes")
    args=parser.parse_args()
    outputs=compute()
    if args.build:
        OUT.mkdir(exist_ok=True)
        for name,data in outputs.items():
            (OUT/name).write_bytes(data)
        print("Rebuilt",len(outputs),"tables and summary files from local data.")
    else:
        for name,data in outputs.items():
            require((OUT/name).read_bytes()==data,"reconstruction failed: "+name)
        require((ROOT/"SHA256SUMS").read_text(encoding="utf-8")==checksum_manifest(),"snapshot hash mismatch")
        print("PASS. Offline. All sources, repeated decisions, dates, Git blobs, 15 CSV files, summary and checksums verified.")


if __name__=="__main__":
    main()
