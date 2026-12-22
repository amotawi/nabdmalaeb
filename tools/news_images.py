#!/usr/bin/env python3
"""Add preview photos to the news items of نبض الملاعب.

Usage: python3 news_images.py SITE_DIR
  SITE_DIR holds index.html; images are written to SITE_DIR/img/<key>.jpg.

For every item in the <script id="news"> JSON block that has no image yet,
the script reads the article page, takes its og:image / twitter:image,
downloads it, shrinks it to 480px wide JPEG, and appends "<key>.jpg" as the
6th field of the item. Items whose image can't be fetched keep 5 fields.
Images no longer used by any item are deleted. Prints a short summary.
"""
import concurrent.futures as cf
import hashlib, html, io, json, os, re, subprocess, sys, urllib.parse

from PIL import Image

# An honest, identifiable client name. Sites that refuse it simply get no
# photo; do not try other user agents or tricks to get past a refusal.
UA = "Mozilla/5.0 (compatible; NabdMalaebPreview/1.0; +https://nabdmalaeb.com)"
META = re.compile(r'<meta\b[^>]*>', re.I)


def get(url, limit):
    # curl (not urllib): some sites refuse Python's client. Arabic letters in
    # links are percent-encoded first.
    url = urllib.parse.quote(url, safe=":/?#[]@!$&'()*+,;=%~-._")
    r = subprocess.run(
        ["curl", "-s", "-L", "--max-time", "20", "--max-filesize", str(limit),
         "-A", UA, "-H", "Accept-Language: ar,en;q=0.8", "-w", "\n%{http_code} %{url_effective}", url],
        capture_output=True)
    body, _, tail = r.stdout.rpartition(b"\n")
    code, _, final = tail.decode().partition(" ")
    if r.returncode or not code.startswith("2"):
        raise IOError(f"{code} {url}")
    return body, final


def og_image(page_url):
    raw, final = get(page_url, 600_000)
    text = raw.decode("utf-8", "ignore")
    found = {}
    for tag in META.findall(text):
        k = re.search(r'(?:property|name)\s*=\s*["\']([^"\']+)', tag, re.I)
        v = re.search(r'content\s*=\s*["\']([^"\']+)', tag, re.I)
        if k and v:
            found.setdefault(k.group(1).lower(), html.unescape(v.group(1)).strip())
    for k in ("og:image:secure_url", "og:image", "og:image:url", "twitter:image", "twitter:image:src"):
        if found.get(k):
            return urllib.parse.urljoin(final, found[k])
    return None


def make_thumb(item, out_dir):
    url = item[3]
    key = hashlib.sha1(url.encode()).hexdigest()[:14]
    path = os.path.join(out_dir, key + ".jpg")
    if os.path.exists(path):
        return key + ".jpg"
    img_url = og_image(url)
    if not img_url:
        return None
    data, _ = get(img_url, 8_000_000)
    im = Image.open(io.BytesIO(data))
    im = im.convert("RGB")
    if im.width < 120:
        return None
    im.thumbnail((480, 480 * 3))
    if im.height > im.width:  # keep a landscape crop for portrait images
        top = (im.height - int(im.width * 9 / 16)) // 3
        im = im.crop((0, top, im.width, top + int(im.width * 9 / 16)))
    im.save(path, "JPEG", quality=72, optimize=False, progressive=True)
    return key + ".jpg"


def main(site):
    page = os.path.join(site, "index.html")
    out_dir = os.path.join(site, "img")
    os.makedirs(out_dir, exist_ok=True)
    h = open(page, encoding="utf-8").read()
    m = re.search(r'(<script type="application/json" id="news">\n?)(.*?)(\n?</script>)', h, re.S)
    data = json.loads(m.group(2))
    items = data["items"]
    todo = [i for i, it in enumerate(items) if len(it) < 6 or not it[5] or not os.path.exists(os.path.join(out_dir, it[5]))]
    ok = fail = 0
    with cf.ThreadPoolExecutor(12) as ex:
        futs = {ex.submit(make_thumb, items[i], out_dir): i for i in todo}
        for f in cf.as_completed(futs):
            i = futs[f]
            try:
                name = f.result()
            except Exception:
                name = None
            items[i] = items[i][:5] + ([name] if name else [])
            ok += bool(name)
            fail += not name
    used = {it[5] for it in items if len(it) > 5}
    # keep images still shown by archived story pages (n/*.html), whose links live on in Facebook posts
    ndir = os.path.join(os.path.dirname(out_dir.rstrip('/')) or '.', 'n')
    if os.path.isdir(ndir):
        for f in os.listdir(ndir):
            if f.endswith('.html'):
                used.update(re.findall(r'img/([0-9a-f]{14}\.jpg)', open(os.path.join(ndir, f), encoding='utf-8').read()))
    removed = 0
    for n in os.listdir(out_dir):
        if n.endswith(".jpg") and n not in used:
            os.remove(os.path.join(out_dir, n)); removed += 1
    s = json.dumps(data, ensure_ascii=False, indent=0)
    h = h[:m.start(2)] + s + h[m.end(2):]
    open(page, "w", encoding="utf-8").write(h)
    with_img = sum(1 for it in items if len(it) > 5)
    print(f"items={len(items)} with_image={with_img} new={ok} failed={fail} removed_unused={removed}")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else ".")
