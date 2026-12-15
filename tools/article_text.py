#!/usr/bin/env python3
"""Collect the opening text of news articles so they can be summarised.

Usage:
  python3 article_text.py SITE_DIR OUT.json [MAX_CHARS]
      For every news item whose URL has no summary yet in news["sum"],
      read the article and write {url: {"t": headline, "src": source,
      "text": opening text}} to OUT.json. Articles that can't be read are
      listed with text "" (summarise them from the headline only, or skip).
  python3 article_text.py SITE_DIR --apply SUMMARIES.json
      Merge {url: summary} into news["sum"] and drop summaries whose URL is
      no longer in the news list.

The opening text is only working material for writing a short summary in
our own words; it is never published.
"""
import concurrent.futures as cf
import html, json, os, re, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from news_images import get  # same honest user agent; refusals are accepted

BLOCK = re.compile(r'(<script type="application/json" id="news">\n?)(.*?)(\n?</script>)', re.S)
SKIP = re.compile(r'(اقرأ أيضا|اقرأ ايضا|تابعونا|حقوق|اشترك|تطبيق|Cookie|cookie|©|تابع أيضا|شاهد أيضا)')


def load(site):
    page = os.path.join(site, "index.html")
    h = open(page, encoding="utf-8").read()
    m = BLOCK.search(h)
    return page, h, m, json.loads(m.group(2))


def clean(s):
    s = re.sub(r'<[^>]+>', ' ', s)
    return re.sub(r'\s+', ' ', html.unescape(s)).strip()


def opening(url, limit):
    raw, _ = get(url, 1_500_000)
    t = raw.decode("utf-8", "ignore")
    t = re.sub(r'<(script|style|noscript|nav|header|footer|aside)\b.*?</\1>', ' ', t, flags=re.S | re.I)
    desc = ""
    for tag in re.findall(r'<meta\b[^>]*>', t, re.I):
        if re.search(r'(?:property|name)\s*=\s*["\'](?:og:description|description)["\']', tag, re.I):
            v = re.search(r'content\s*=\s*["\']([^"\']+)', tag, re.I)
            if v:
                desc = clean(v.group(1)); break
    out = []
    for p in re.findall(r'<p\b[^>]*>(.*?)</p>', t, re.S | re.I):
        p = clean(p)
        if len(p) > 40 and re.search(r'[؀-ۿ]', p) and not SKIP.search(p):
            out.append(p)
        if sum(map(len, out)) > limit:
            break
    body = " ".join(out)[:limit]
    return body if len(body) > len(desc) else desc


def collect(site, out, limit):
    _, _, _, data = load(site)
    have = data.get("sum", {})
    todo = [it for it in data["items"] if not have.get(it[3])]
    res = {}
    with cf.ThreadPoolExecutor(10) as ex:
        futs = {ex.submit(opening, it[3], limit): it for it in todo}
        for f in cf.as_completed(futs):
            it = futs[f]
            try:
                txt = f.result()
            except Exception:
                txt = ""
            res[it[3]] = {"t": it[2], "src": it[0], "text": txt}
    json.dump(res, open(out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"to_summarise={len(res)} readable={sum(1 for v in res.values() if v['text'])}")


def apply(site, path):
    page, h, m, data = load(site)
    new = json.load(open(path, encoding="utf-8"))
    urls = {it[3] for it in data["items"]}
    s = {u: v for u, v in data.get("sum", {}).items() if u in urls}
    s.update({u: v.strip() for u, v in new.items() if u in urls and v and v.strip()})
    data["sum"] = s
    txt = json.dumps(data, ensure_ascii=False, indent=0)
    open(page, "w", encoding="utf-8").write(h[:m.start(2)] + txt + h[m.end(2):])
    print(f"summaries={len(s)} of {len(urls)} items")


if __name__ == "__main__":
    site = sys.argv[1]
    if len(sys.argv) > 3 and sys.argv[2] == "--apply":
        apply(site, sys.argv[3])
    else:
        collect(site, sys.argv[2], int(sys.argv[3]) if len(sys.argv) > 3 else 700)
