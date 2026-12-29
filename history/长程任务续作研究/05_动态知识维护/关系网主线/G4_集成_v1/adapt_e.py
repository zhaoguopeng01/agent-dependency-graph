"""GCN adapter for G4-A. Field selection rules are from the E archive.
No evaluation tables, answers or domain identifiers are inputs here.
"""
from __future__ import annotations
from collections import defaultdict
import re
from core import Network

# Copy exactly four sealed helpers to keep the live model harness out of the process.
# checked against memory_e.py by checks/check_e.py
def topics(s):
 gw=re.findall(r'(?i)\bS(\d{6})([a-z]+)\b',s)
 ic=re.findall(r'(?i)\b(?:IceCube|IC)[\s_-]*(?:Cascade[\s_-]*)?(\d{6})([a-z])\b',s)
 return sorted({('gw','S'+a+b.lower())for a,b in gw}|{('ic',a+b.upper())for a,b in ic})
def lines(x):return [s.strip()for s in x['body'].splitlines()if s.strip()]
def home(x,project):
 b=' '.join(lines(x))[:340].lower()
 if project=='gw':
  return bool(re.search(r'the ligo scientific collaboration.{0,100}kagra collaboration report|^we identified the .{0,65}candidate s\d+',b))
 return bool(re.search(r'\bicecube collaboration.{0,72}reports?\b',b[:180]))
def extract(x,p):
 # Extractive, including uncertainty and citations, never give final action codes.
 b=lines(x); out={}
 if not home(x,p):
  out['external']=[x['title']]
  return out
 for s in b:
  key=None
  if p=='gw':
   if re.search(r'no longer considered|retract|low.significance candidate|reduced significance|we identified the|trigger is no longer',s,re.I):key='status'
   elif re.search(r'90\s*%.{0,25}credible.{0,180}(?:deg|area)',s,re.I):key='map'
   elif re.search(r'classification.{0,220}(?:BBH|BNS|NSBH|Terrestrial)',s,re.I):key='class'
  else:
   if re.search(r'detected a |alert stream|retract|no longer considered',s,re.I):key='status'
   elif re.search(r'^(?:ra|dec)\b|direction refined',s,re.I):key='pos'
   elif re.search(r'p.value|2 days of data|two days of data|2 day time',s,re.I):key='extra'
   elif re.search(r'additional (?:track|muon|neutrino)',s,re.I):key='search'
  if key:out.setdefault(key,[]).append(s)
 if not out:out['other:'+x['id']]=b[:2]
 return out


# Match the earlier E study's explicit, numbered GCN citations. This is an
# identifier-level link; the body of the cited edition may no longer be available.
GCN = re.compile(r'(?:GCN(?: Circular)?|Circular)\s*#?\s*(\d{4,6})\b', re.I)
DATES = ["2024-" + s for s in ("05-01", "05-16", "06-01", "06-16",
                                "07-01", "07-16", "08-01")]
PROJECT = {"gw": "LVK", "ic": "IceCube"}
FIELDS = {"gw": ("area", "kind"), "ic": ("stream", "pos", "p")}


def facts(doc, project, event):
    """Normalized E shift fields, anchored to text line numbers or title."""
    parts = extract(doc, project)
    lineno = {s.strip(): n for n, s in enumerate(doc["body"].splitlines(), 1)}
    out, anchors = {}, {}

    def match(field, fragment, pattern, parser=lambda m: m[1]):
        for sentence in parts.get(fragment, []):
            m = re.search(pattern, sentence, re.I)
            if m:
                out[field] = parser(m)
                anchors[field] = lineno[sentence]
                return True
        return False

    if "external" in parts:
        # Use external report number only. A catalog cross-match alone is
        # not an observation report (see original duty and adjudicator).
        if not re.search(r"NED Galaxies in the Localization Volume", doc["title"], re.I):
            out["external"] = doc["id"]
            anchors["external"] = "title"
    elif project == "gw":
        for pattern, action in (
            (r"trigger " + re.escape(event) + r" is no longer considered", "DROP"),
            (r"now find this event as a low.significance candidate", "LOW"),
            (r"we identified the .*?candidate " + re.escape(event) + r"\b", "KEEP")
        ):
            if match("action", "status", pattern, lambda m: action):
                break
        match("area", "map", r"90\s*%\s*credible region\b.*?\b(\d+)\s+deg2\b")
        match("kind", "class", r"descending probability,\s*is\s+(\w+)\s*\(")
    else:
        if match("action", "status", r"IceCube detected a track.like event", lambda m: "TRACK"):
            match("stream", "status", r"astrotrack_(gold|bronze)\b", lambda m: m[1].title())
        elif match("action", "status", r"no longer considered|retract", lambda m: "DROP"):
            pass
        else:
            match("action", "search", r"IceCube.Cascade\s+" + re.escape(event) + r"\b",
                  lambda m: "CASCADE")
        if (match("ra", "pos", r"^RA:\s*([+\-.\d]+).*J2000", lambda m: m[1].lstrip("+"))
                and match("dec", "pos", r"^Dec:\s*([+\-.\d]+).*J2000", lambda m: m[1].lstrip("+"))):
            out["pos"] = [out.pop("ra"), out.pop("dec")]
            anchors["pos"] = [anchors.pop("ra"), anchors.pop("dec")]
        if ("ra" in out) or ("dec" in out):
            raise ValueError(("partial position", doc["id"]))
        match("p", "extra", r"(?:2|two) days of data\b.*?\bp.value of (\d+\.\d+)")
    # Do not silently carry prior values across unparsed known field templates.
    if project == "gw" and any(a in parts and b not in out for a, b in
                              (("class", "kind"), ("map", "area"), ("status", "action"))):
        raise ValueError(("unknown field template", doc["id"]))
    return out, anchors


class Desk:
    """Dispatch each visible document once. The G4 core owns authoritative state."""
    def __init__(self):
        self.net = {p: Network(name, mode="A") for p, name in PROJECT.items()}
        self.anchors = {}
        self.latest = None
        self.targets = defaultdict(set)

    def receive(self, doc):
        key, utc = doc["id"], doc["utc"]
        if self.latest is not None and utc <= self.latest:
            raise ValueError(("visibility not increasing", key))
        self.latest = utc
        affected = []
        for p, ev in topics(doc["title"]):
            g = self.net[p]
            updates, pins = facts(doc, p, ev)
            self.anchors[(p, ev, key)] = pins
            g.begin(key, utc)
            g.arrive(ev, key)
            for prior in sorted(set(GCN.findall(doc["body"])) - {key}):
                g.cite(ev, key, prior)
            if "external" in updates:
                g.put((ev, "external"), key, [key], scope="external-report-only")
            # Authority and provenance are separate. External observers can never
            # grant permission to promote a candidate or to use a localization.
            previous = g.record((ev, "action"))
            if "action" in updates:
                g.put((ev, "action"), updates["action"], [key], scope="collaboration")
            elif g.record((ev, "action")) is None:
                g.put((ev, "action"), "CHECK", [], status="pending", scope="no-authority")
            action = g.get((ev, "action"), "CHECK")
            for field in FIELDS[p]:
                before = g.record((ev, field))
                if action == "DROP":
                    if before and before["status"] == "valid":
                        g.put((ev, field), None, [key], scope="official-withdrawal")
                    continue
                if action == "CHECK":
                    continue
                if field in updates:
                    value, original = updates[field], key
                elif field == "area" and "action" in updates and before and before["status"] == "valid":
                    origins = set(before["sources"])
                    if len(origins) > 1:
                        origins -= set(previous["sources"])
                    original, = origins
                    value = before["value"]
                else:
                    continue
                scope, sources = "official", [original]
                if field == "area" and action == "LOW":
                    scope = "historical-only"
                    decision = g.record((ev, "action"))["sources"][0]
                    if decision != original:
                        sources.append(decision)
                g.put((ev, field), value, sources, scope=scope)
            edits = g.commit()
            if utc >= DATES[0]:
                self.targets[p].add(ev)
            affected.append((p, ev, edits))
        return affected

    def shift(self, period):
        rows = []
        for p, g in self.net.items():
            for obj in sorted(self.targets[p]):
                def value(field, default="-"):
                    return g.get((obj, field), default)

                def origin(field):
                    state = g.record((obj, field))
                    if state and state["status"] == "valid":
                        ids = set(state["sources"])
                        if field == "area" and len(ids) > 1:
                            ids -= set(g.record((obj, "action"))["sources"])
                        original, = ids
                        return original
                    return "-"

                row = dict(project=p, period=str(period), event=obj,
                           action=value("action", "CHECK"), authority=origin("action"),
                           external=value("external"))
                if p == "gw":
                    row.update(map=origin("area"), area=value("area"),
                               kind=value("kind"), kindref=origin("kind"))
                else:
                    ra, dec = value("pos", ("-", "-"))
                    row.update(stream=value("stream"), ra=ra, dec=dec, position=origin("pos"),
                               p=value("p"), search=origin("p"))
                rows.append(row)
        self.targets.clear()
        return rows
