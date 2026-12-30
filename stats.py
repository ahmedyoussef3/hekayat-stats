#!/usr/bin/env python3
"""Daily stats digest for the حكايات ٣ الفجر YouTube channel.

Runs free on GitHub Actions: scrapes the public channel page, compares with the
previous snapshot committed in this repo, and writes
  data/latest.json   machine readable snapshot + day-over-day deltas
  data/history.csv   one row per video per run (append only)
  docs/index.html    RTL Arabic dashboard, served by GitHub Pages
  docs/digest.md     plain text digest
No API key, no account, no paid service.
"""
import csv, datetime, json, os, re, sys, urllib.request

CHANNEL = os.environ.get("CHANNEL_HANDLE", "@hekayat3elfagr")
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/124.0 Safari/537.36")
ROOT = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(ROOT, "data")
DOCS = os.path.join(ROOT, "docs")
TZ = datetime.timezone(datetime.timedelta(hours=2))  # Cairo


def fetch(url):
    req = urllib.request.Request(url, headers={
        "User-Agent": UA,
        "Accept-Language": "en-US,en;q=0.9",
    })
    with urllib.request.urlopen(req, timeout=45) as r:
        return r.read().decode("utf-8", "replace")


def yt_initial_data(html):
    m = re.search(r"var ytInitialData\s*=\s*(\{.*?\});\s*</script>", html, re.S)
    if not m:
        raise RuntimeError("ytInitialData not found in page")
    return json.loads(m.group(1))


def find_all(obj, key, out):
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k == key:
                out.append(v)
            find_all(v, key, out)
    elif isinstance(obj, list):
        for v in obj:
            find_all(v, key, out)
    return out


def all_strings(obj):
    out = []

    def rec(o):
        if isinstance(o, dict):
            for v in o.values():
                rec(v)
        elif isinstance(o, list):
            for v in o:
                rec(v)
        elif isinstance(o, str):
            out.append(o)

    rec(obj)
    return out


NUM = re.compile(r"([\d][\d.,]*)\s*([KMB])?", re.I)


def human_number(s):
    if not s:
        return None
    m = NUM.search(str(s).replace(",", ""))
    if not m:
        return None
    val = float(m.group(1))
    mult = {"K": 1_000, "M": 1_000_000, "B": 1_000_000_000}.get((m.group(2) or "").upper(), 1)
    return int(round(val * mult))


def parse_lockup(lv):
    vid = lv.get("contentId") or ""
    md = lv.get("metadata", {}).get("lockupMetadataViewModel", {})
    title = (md.get("title") or {}).get("content") or ""
    views = None
    age = None
    rows = (md.get("metadata", {})
              .get("contentMetadataViewModel", {})
              .get("metadataRows", []) or [])
    for row in rows:
        for p in row.get("metadataParts", []) or []:
            content = (p.get("text") or {}).get("content") or ""
            label = p.get("accessibilityLabel") or ""
            icon = ((p.get("leadingIcon") or {}).get("name") or "")
            if views is None and (icon == "PLAY_ARROW_OUTLINED" or "view" in label.lower()):
                views = human_number(content) if content else human_number(label)
            elif age is None and ("ago" in content.lower() or "ago" in label.lower()):
                age = content or label
    duration = None
    for badge in find_all(lv, "thumbnailBadgeViewModel", []):
        txt = badge.get("text") or ""
        if re.match(r"^\d+(:\d+)+$", txt):
            duration = txt
            break
    return {"id": vid, "title": title, "views": views, "age": age,
            "duration": duration, "url": f"https://youtu.be/{vid}" if vid else ""}


def scrape(handle):
    html = fetch(f"https://www.youtube.com/{handle}/videos")
    d = yt_initial_data(html)

    subs = vids = None
    for s in all_strings(d):
        m = re.search(r"([\d.,]+\s*[KMB]?)\s*subscribers?,\s*([\d.,]+\s*[KMB]?)\s*videos?", s, re.I)
        if m:
            subs, vids = human_number(m.group(1)), human_number(m.group(2))
            break
    if subs is None:
        for s in all_strings(d):
            m = re.search(r"([\d.,]+\s*[KMB]?)\s*subscribers?\b", s, re.I)
            if m:
                subs = human_number(m.group(1))
                break
    if vids is None:
        for s in all_strings(d):
            m = re.search(r"([\d.,]+\s*[KMB]?)\s*videos?\b", s, re.I)
            if m:
                vids = human_number(m.group(1))
                break

    videos, seen = [], set()
    for lv in find_all(d, "lockupViewModel", []):
        v = parse_lockup(lv)
        if v["id"] and v["id"] not in seen:
            seen.add(v["id"])
            videos.append(v)

    name = None
    for c in find_all(d, "channelMetadataRenderer", []):
        if c.get("title"):
            name = c["title"]
            break
    return {"name": name or handle, "subs": subs, "video_count": vids, "videos": videos}


AR_UNITS = {
    "m": ("دقيقة", "دقيقتين", "دقايق"),
    "h": ("ساعة", "ساعتين", "ساعات"),
    "d": ("يوم", "يومين", "أيام"),
    "w": ("أسبوع", "أسبوعين", "أسابيع"),
    "mo": ("شهر", "شهرين", "شهور"),
    "y": ("سنة", "سنتين", "سنين"),
}


def age_ar(txt):
    """'2h ago' -> 'قبل ساعتين' (Egyptian Arabic)."""
    if not txt:
        return ""
    m = re.match(r"^(\d+)\s*(mo|m|h|d|w|y)\s*ago$", txt.strip(), re.I)
    if not m:
        return txt
    n, unit = int(m.group(1)), m.group(2).lower()
    one, two, many = AR_UNITS.get(unit, ("", "", ""))
    if n == 1:
        word = one
    elif n == 2:
        word = two
    elif 3 <= n <= 10:
        word = f"{n} {many}"
    else:
        word = f"{n} {one}"
    return f"قبل {word}"


def fmt(n):
    if n is None:
        return "—"
    if n >= 1_000_000:
        return f"{n/1_000_000:.1f}M"
    if n >= 1_000:
        return f"{n/1_000:.1f}K"
    return str(n)


def signed(n):
    if n is None:
        return ""
    return f"+{n}" if n > 0 else (str(n) if n < 0 else "0")


def main():
    now = datetime.datetime.now(TZ)
    cur = scrape(CHANNEL)
    prev = None
    p = os.path.join(DATA, "latest.json")
    if os.path.exists(p):
        with open(p, encoding="utf-8") as f:
            prev = json.load(f)

    prev_videos = {v["id"]: v for v in (prev or {}).get("videos", [])}
    for v in cur["videos"]:
        old = prev_videos.get(v["id"])
        if old and v["views"] is not None and old.get("views") is not None:
            if v["views"] < old["views"]:
                # views are monotonic: a lower reading is YouTube rounding ("1.4K")
                # or a page that has not caught up, so keep the higher number
                v["views"] = old["views"]
            v["views_delta"] = v["views"] - old["views"]
        else:
            v["views_delta"] = None
    new_ids = [v["id"] for v in cur["videos"] if prev and v["id"] not in prev_videos]
    subs_delta = (cur["subs"] - prev["subs"]) if (prev and cur["subs"] is not None
                                                  and prev.get("subs") is not None) else None
    total_views = sum(v["views"] or 0 for v in cur["videos"])
    prev_total = sum((v.get("views") or 0) for v in (prev or {}).get("videos", []))
    views_delta_total = (total_views - prev_total) if prev else None
    if views_delta_total is not None and views_delta_total < 0:
        views_delta_total = 0

    snap = {
        "generated_at": now.isoformat(timespec="seconds"),
        "channel": CHANNEL,
        "name": cur["name"],
        "subs": cur["subs"],
        "subs_delta": subs_delta,
        "video_count": cur["video_count"],
        "total_views_recent": total_views,
        "views_delta_total": views_delta_total,
        "new_video_ids": new_ids,
        "videos": cur["videos"],
        "previous_snapshot_at": (prev or {}).get("generated_at"),
    }

    os.makedirs(DATA, exist_ok=True)
    os.makedirs(DOCS, exist_ok=True)
    with open(p, "w", encoding="utf-8") as f:
        json.dump(snap, f, ensure_ascii=False, indent=1)

    hist = os.path.join(DATA, "history.csv")
    new_file = not os.path.exists(hist)
    with open(hist, "a", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        if new_file:
            w.writerow(["run_at", "video_id", "views", "subs", "title"])
        for v in cur["videos"]:
            w.writerow([snap["generated_at"], v["id"], v["views"], cur["subs"], v["title"]])

    lines = [f"# {cur['name']} — تقرير {now.strftime('%Y-%m-%d %H:%M')} (القاهرة)", ""]
    lines.append(f"- المشتركون: **{fmt(cur['subs'])}** ({signed(subs_delta)})")
    lines.append(f"- عدد الفيديوهات: **{fmt(cur['video_count'])}**")
    lines.append(f"- مشاهدات آخر {len(cur['videos'])} فيديو: **{fmt(total_views)}** ({signed(views_delta_total)})")
    if new_ids:
        lines.append(f"- فيديوهات جديدة من آخر تقرير: **{len(new_ids)}**")
    lines.append("")
    lines.append("| الفيديو | مشاهدات | التغيير | العمر |")
    lines.append("|---|---|---|---|")
    for v in cur["videos"]:
        lines.append(f"| [{v['title']}]({v['url']}) | {fmt(v['views'])} | "
                     f"{signed(v.get('views_delta')) or '—'} | {age_ar(v.get('age'))} |")
    md = "\n".join(lines) + "\n"
    with open(os.path.join(DOCS, "digest.md"), "w", encoding="utf-8") as f:
        f.write(md)

    rows = []
    for v in cur["videos"]:
        d = v.get("views_delta")
        cls = "up" if (d or 0) > 0 else ""
        rows.append(
            "<tr>"
            f'<td class="t"><a href="{v["url"]}" target="_blank">{v["title"]}</a>'
            f'<span class="dur">{v.get("duration") or ""}</span></td>'
            f'<td class="n">{fmt(v["views"])}</td>'
            f'<td class="n {cls}">{signed(d) or "—"}</td>'
            f'<td class="age">{age_ar(v.get("age"))}</td>'
            "</tr>")
    cmp_note = (f"مقارنة بتقرير {prev['generated_at'][:16].replace('T', ' ')}"
                if prev else "أول تقرير — مفيش مقارنة لسه")
    html = f"""<!doctype html>
<html lang="ar" dir="rtl"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex">
<title>{cur['name']} — تقرير يومي</title>
<style>
:root{{color-scheme:dark}}
body{{margin:0;background:#0b0d12;color:#e8e8ea;font:16px/1.6 system-ui,"Segoe UI",Tahoma,sans-serif}}
main{{max-width:900px;margin:0 auto;padding:24px 16px 48px}}
h1{{font-size:22px;margin:0 0 4px}}
.sub{{color:#8b93a7;font-size:13px;margin-bottom:20px}}
.cards{{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:12px;margin-bottom:24px}}
.card{{background:#141822;border:1px solid #1f2532;border-radius:12px;padding:14px}}
.card b{{display:block;font-size:26px;line-height:1.2}}
.card span{{color:#8b93a7;font-size:12px}}
.delta{{font-style:normal;font-size:13px;color:#4ade80}}
table{{width:100%;border-collapse:collapse;font-size:14px}}
th,td{{padding:9px 6px;border-bottom:1px solid #1f2532;text-align:right}}
th{{color:#8b93a7;font-weight:500;font-size:12px}}
td.n{{font-variant-numeric:tabular-nums;white-space:nowrap}}
td.up{{color:#4ade80}}
.dur{{color:#5b6478;font-size:11px;margin-inline-start:6px}}
.age{{color:#8b93a7;font-size:12px;white-space:nowrap}}
a{{color:#e8e8ea;text-decoration:none}}
a:hover{{text-decoration:underline}}
footer{{margin-top:24px;color:#5b6478;font-size:12px}}
</style></head><body><main>
<h1>{cur['name']}</h1>
<div class="sub">تقرير تلقائي — {now.strftime('%Y-%m-%d %H:%M')} بتوقيت القاهرة — {cmp_note}</div>
<div class="cards">
  <div class="card"><b>{fmt(cur['subs'])}</b><span>مشتركين <em class="delta">{signed(subs_delta)}</em></span></div>
  <div class="card"><b>{fmt(cur['video_count'])}</b><span>فيديو على القناة</span></div>
  <div class="card"><b>{fmt(total_views)}</b><span>مشاهدات آخر {len(cur['videos'])} فيديو <em class="delta">{signed(views_delta_total)}</em></span></div>
  <div class="card"><b>{len(new_ids)}</b><span>فيديو جديد من آخر تقرير</span></div>
</div>
<table><thead><tr><th>الفيديو</th><th>مشاهدات</th><th>التغيير</th><th>العمر</th></tr></thead>
<tbody>{''.join(rows)}</tbody></table>
<footer>بيتحدّث أوتوماتيك كل يوم الساعة ٦ الصبح بتوقيت القاهرة من غير أي تدخل. المصدر: صفحة القناة العامة على يوتيوب.</footer>
</main></body></html>
"""
    with open(os.path.join(DOCS, "index.html"), "w", encoding="utf-8") as f:
        f.write(html)

    print(md)
    print(f"[ok] snapshot written at {snap['generated_at']}")


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        print(f"[error] {e}", file=sys.stderr)
        sys.exit(1)
