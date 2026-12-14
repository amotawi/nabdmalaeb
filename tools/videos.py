#!/usr/bin/env python3
"""Refresh the two video sections of نبض الملاعب from YouTube RSS feeds.

Usage: python3 videos.py SITE_DIR
  Rewrites only the videoData and creatorData JSON blocks in SITE_DIR/index.html,
  keeps only embeddable videos (oEmbed check), skips Shorts and upcoming/live
  streams, downloads missing thumbnails to SITE_DIR/thumbs/<id>.jpg and deletes
  thumbnails no longer used. Runs entirely from the shell (no browser needed).
  Prints a one-line summary.
"""
import concurrent.futures as cf
import datetime as dt, json, os, re, subprocess, sys, urllib.parse
import xml.etree.ElementTree as ET

CAIRO = dt.timezone(dt.timedelta(hours=2))
NS = {"a": "http://www.w3.org/2005/Atom", "yt": "http://www.youtube.com/xml/schemas/2015",
      "media": "http://search.yahoo.com/mrss/"}

# key -> (handle, channel id, how many)
BROADCASTERS = {
    "bein": ("@beinsports", "UCJUCcJUeh0Cz2xyKwkw5Q1w", 10),
    "thmanyah": ("@thmanyahsports", "UCj-2hfXdYPPNcLqcBeW3y8g", 10),
    "on": ("@ONSporteg", "UCo2TvjBHS1BtyIkeGGTMe6w", 10),
    "koraplus": ("@koraplusegy", "UCoTREVo1yJwXXDY0TbTA4EQ", 10),
}
CREATORS = {
    "adnan": ("@mohdadnan23", "UCxUPU7lI249SW_j5WgByJRA", 6),
    "bashar": ("@BasharIbnArabi", "UCqnqH8s3rPbYyKzm8HBRUNg", 6),
    "mamdouh": ("@MamdouhNasrAllah", "UC9c89meMU-ES5hb3CVAgIjQ", 6),
    "talha": ("@TalhaAhmad81", "UC_j8JjshK56_Ds5FCfsin8A", 6),
    "muatsim": ("@muatsim1", "UCgSZIIwTXwMbPj5YaDPu4Qg", 6),
    "selfie": ("@selfiesport", "UCrMd6lrIFEniqb_J1_p_Q7g", 6),
}
EMOJI = re.compile("[\U0001F000-\U0001FAFF\u2600-\u27BF\uFE0F\u200d\U000E0000-\U000E007F]")


def curl(url, out=None, timeout=25):
    args = ["curl", "-s", "-L", "--max-time", str(timeout), "-H", "Accept-Language: ar,en;q=0.8"]
    if out:
        args += ["-f", "-o", out]
    r = subprocess.run(args + ["-w", "\n%{http_code}", url], capture_output=True)
    body, _, code = r.stdout.rpartition(b"\n")
    return code.decode().strip(), body


def channel_id(handle, known):
    if known:
        return known
    code, body = curl("https://www.youtube.com/" + handle)
    m = re.search(rb'"externalId":"(UC[\w-]+)"', body) or re.search(rb'/channel/(UC[\w-]+)', body)
    return m.group(1).decode() if m else None


def is_short(vid):
    # /shorts/<id> answers 200 for Shorts and redirects to /watch for normal videos
    r = subprocess.run(["curl", "-s", "-o", "/dev/null", "--max-time", "15", "-w", "%{http_code}",
                        "https://www.youtube.com/shorts/" + vid], capture_output=True)
    return r.stdout.decode() == "200"


def embeddable(vid):
    code, _ = curl("https://www.youtube.com/oembed?format=json&url=" +
                   urllib.parse.quote("https://www.youtube.com/watch?v=" + vid, safe=""), timeout=15)
    return code == "200"


def latest(key, handle, known, n):
    cid = channel_id(handle, known)
    if not cid:
        return key, None, 0
    code, body = curl("https://www.youtube.com/feeds/videos.xml?channel_id=" + cid)
    if code != "200":
        return key, None, 0
    root = ET.fromstring(body)
    out, skipped = [], 0
    for e in root.findall("a:entry", NS):
        if len(out) >= n:
            break
        vid = e.findtext("yt:videoId", namespaces=NS)
        title = EMOJI.sub("", e.findtext("a:title", namespaces=NS) or "").strip()
        title = re.sub(r"\s+", " ", title)
        pub = dt.datetime.fromisoformat(e.findtext("a:published", namespaces=NS)).astimezone(CAIRO)
        views = e.find("media:group/media:community/media:statistics", NS)
        if views is not None and views.get("views") == "0":
            continue  # upcoming premiere / live not started
        if is_short(vid):
            continue
        if not embeddable(vid):
            skipped += 1
            continue
        age = dt.datetime.now(CAIRO) - pub
        stamp = pub.strftime("%Y-%m-%dT%H:%M") if age < dt.timedelta(days=2) else pub.strftime("%Y-%m-%d")
        out.append([key, vid, title, stamp])
    return key, out, skipped


def block(html, name):
    m = re.search(r'(<script type="application/json" id="%s">)(.*?)(</script>)' % name, html, re.S)
    return m, json.loads(m.group(2))


def main(site):
    path = os.path.join(site, "index.html")
    html = open(path, encoding="utf-8").read()
    now = dt.datetime.now(CAIRO).strftime("%Y-%m-%dT%H:%M")
    jobs = [(k, *v) for k, v in {**BROADCASTERS, **CREATORS}.items()]
    with cf.ThreadPoolExecutor(6) as ex:
        res = {k: (items, sk) for k, items, sk in ex.map(lambda j: latest(*j), jobs)}
    summary, skipped_total, ids = [], 0, set()
    for name, group in (("videoData", BROADCASTERS), ("creatorData", CREATORS)):
        m, data = block(html, name)
        old = data.get("items", [])
        items = []
        for k in group:
            new, sk = res[k]
            skipped_total += sk
            if new:
                items += new
            else:  # channel failed: keep its previous items
                items += [i for i in old if i[0] == k]
                summary.append(k + " failed")
        data["items"] = items
        data["updated"] = now
        ids |= {i[1] for i in items}
        text = json.dumps(data, ensure_ascii=False, indent=0)
        html = html[:m.start(2)] + "\n" + text + "\n" + html[m.end(2):]
        summary.insert(0, f"{name}: {len(items)}")
    open(path, "w", encoding="utf-8").write(html)
    tdir = os.path.join(site, "thumbs")
    os.makedirs(tdir, exist_ok=True)
    new_thumbs = 0
    for vid in ids:
        p = os.path.join(tdir, vid + ".jpg")
        if not os.path.exists(p):
            code, _ = curl(f"https://i.ytimg.com/vi/{vid}/mqdefault.jpg", out=p)
            new_thumbs += code == "200"
    removed = 0
    for f in os.listdir(tdir):
        if f.endswith(".jpg") and f[:-4] not in ids:
            os.remove(os.path.join(tdir, f))
            removed += 1
    print("; ".join(summary) + f"; not embeddable: {skipped_total}; new thumbs: {new_thumbs}; removed: {removed}")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else ".")
