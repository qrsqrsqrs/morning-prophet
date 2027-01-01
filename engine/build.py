#!/usr/bin/env python3
"""Builds the newspaper: python3 build.py issue.json -o gazeta.html
Only Python 3.8+ is required. Photos and videos on disk are embedded into the HTML."""
import argparse, base64, json, mimetypes, re, sys
from datetime import date
from pathlib import Path

HERE = Path(__file__).resolve().parent
WPM = 200  # words per minute, relaxed reading
MAX_EMBED = 20 * 1024 * 1024
KINDS = {"image/jpeg", "image/png", "image/webp", "image/gif", "video/mp4", "video/webm"}
errors, warnings = [], []


def size(body):
    return len(" ".join(body) if isinstance(body, list) else str(body or ""))


def words(d):
    """Words in everything the reader reads: stories, captions, briefs, charts, notices."""
    skip = {"src", "poster", "focus", "url", "style", "art", "emblem", "type", "date", "reading", "values"}

    def walk(x):
        if isinstance(x, dict):
            return sum(walk(v) for k, v in x.items() if k not in skip)
        if isinstance(x, list):
            return sum(map(walk, x))
        return len(re.findall(r"\w+", x)) if isinstance(x, str) else 0

    return walk(d)


def embed(src, base, where):
    if re.match(r"(https?://|data:(image|video)/)", src, re.I):
        if src.lower().startswith("http"):
            warnings.append(f"{where}: file is a remote link and will not show offline. Download it instead")
        return src
    root, path = base.resolve(), (base / src).resolve()
    if root not in path.parents:
        errors.append(f"{where}: file must sit next to issue.json or in a subfolder: {src}")
        return ""
    if not path.is_file():
        errors.append(f"{where}: file not found: {src}")
        return ""
    kind = mimetypes.guess_type(path.name)[0]
    if kind not in KINDS:
        errors.append(f"{where}: unsupported format ({path.name}). Use jpg, png, webp, gif, mp4 or webm")
        return ""
    if path.stat().st_size > MAX_EMBED:
        errors.append(f"{where}: {path.name} is larger than 20 MB, compress it")
        return ""
    return f"data:{kind};base64," + base64.b64encode(path.read_bytes()).decode()


def check_chart(c, where):
    if c.get("type") not in ("line", "columns", "bars"):
        errors.append(f"{where}: type must be line, columns or bars")
    labels = c.get("labels") or []
    rows = [s.get("values") or [] for s in c["series"]] if c.get("series") else [c.get("values") or []]
    if len(rows) > 1 and c.get("type") != "line":
        errors.append(f"{where}: only line charts support several series")
    if len(rows) > 3:
        errors.append(f"{where}: at most 3 series")
    for v in rows:
        if len(v) < 2 or len(v) != len(labels):
            errors.append(f"{where}: labels and values must have the same length, at least 2")
        if any(isinstance(x, bool) or not isinstance(x, (int, float)) for x in v):
            errors.append(f"{where}: values must contain numbers only")
        elif c.get("type") == "bars" and any(x < 0 for x in v):
            errors.append(f"{where}: bars only works for values of 0 or more; use columns for negative values")
    if not c.get("source"):
        warnings.append(f"{where}: source is missing")


def prepare(d, base):
    paper = d.setdefault("paper", {})
    if not paper.get("title"):
        errors.append("paper.title: the newspaper needs a title")
    paper.setdefault("date", date.today().isoformat())
    try:
        date.fromisoformat(paper["date"])
    except (TypeError, ValueError):
        errors.append("paper.date: use the format YYYY-MM-DD")
    lead, stories = d.get("lead") or {}, d.get("stories") or []
    head = lead.get("headline")
    if not isinstance(head, list) or not 1 <= len(head) <= 3:
        errors.append("lead.headline: must be a list of 1-3 lines")
    if not lead.get("media"):
        warnings.append("lead.media: without a lead photo the paper looks weaker")
    if not 2 <= len(stories) <= 8:
        errors.append(f"stories: need 2 to 8 stories, found {len(stories)}")
    for key, top in (("briefs", 7), ("charts", 4), ("notices", 4), ("footer", 8)):
        if len(d.get(key) or []) > top:
            errors.append(f"{key}: at most {top}")
    for where, s in [("lead", lead)] + [(f"stories[{i}]", s) for i, s in enumerate(stories)]:
        if not s.get("headline"):
            errors.append(f"{where}: headline is missing")
        if not size(s.get("body")):
            errors.append(f"{where}: body is missing")
        if s.get("url") and not re.match(r"https?://", s["url"]):
            errors.append(f"{where}.url: link must start with https://")
        if not (s.get("source") or s.get("url")):
            warnings.append(f"{where}: source or url is missing")
        m = s.get("media")
        if isinstance(m, str):
            m = s["media"] = {"src": m}
        if m:
            for k in ("src", "poster"):
                if m.get(k):
                    m[k] = embed(m[k], base, f"{where}.media")
        if s.get("chart"):
            check_chart(s["chart"], f"{where}.chart")
    plan = [("lead", lead, 1300, 2200)]
    for i, s in enumerate(stories):
        extra = bool(s.get("media") or s.get("chart"))
        plan.append((f"stories[{i}]", s) + (((250, 600) if extra else (400, 700)) if i < 4 else (180, 350) if extra else (300, 550)))
    for where, s, lo, hi in plan:
        n = size(s.get("body"))
        if n and not lo <= n <= hi:
            warnings.append(f"{where}.body: {n} characters, ideally {lo}-{hi}")
    n = words(d)
    minutes = max(1, round(n / WPM))
    if n > WPM * 10:
        errors.append(f"the paper takes {n / WPM:.1f} min to read, target is 5-10. Cut about {n - WPM * 9} words")
    elif n < WPM * 5:
        warnings.append(f"the paper takes {n / WPM:.1f} min to read, target is 5-10. You may add about {WPM * 5 - n} words")
    paper["reading"] = f"{minutes} min"
    if len(stories) < 6:
        warnings.append("stories: the sheet looks full with 6-8 stories")
    for i, c in enumerate(d.get("charts") or []):
        check_chart(c, f"charts[{i}]")
    return d


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("issue")
    ap.add_argument("-o", "--out", default="gazeta.html")
    a = ap.parse_args()
    path = Path(a.issue)
    try:
        d = prepare(json.loads(path.read_text(encoding="utf-8")), path.parent)
    except json.JSONDecodeError as e:
        sys.exit(f"ERROR: cannot read issue.json: {e}")
    for w in warnings:
        print("warning:", w)
    if errors:
        sys.exit("\n".join("ERROR: " + e for e in errors))
    raw = json.dumps(d, ensure_ascii=False).replace("<", "\\u003c")
    html = (HERE / "template.html").read_text(encoding="utf-8").replace("/*ISSUE_JSON*/", raw, 1)
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(html, encoding="utf-8")
    print(f"done: {out} ({out.stat().st_size / 1e6:.1f} MB, reading time: {d['paper']['reading']})")


if __name__ == "__main__":
    main()
