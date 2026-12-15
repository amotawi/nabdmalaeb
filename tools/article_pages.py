#!/usr/bin/env python3
"""Build one static page per summarised news story, plus sitemap.xml.

Usage: python3 article_pages.py SITE_DIR

For every item in the <script id="news"> block that has a summary in
news["sum"], writes SITE_DIR/n/<id>.html (id = the same djb2 hash of the URL
the home page uses), with its own title, description, canonical URL, Open
Graph tags and NewsArticle JSON-LD. Pages for stories no longer listed are
deleted. sitemap.xml is rewritten with the home page and every story page.
Club crests are found with the home page's own crest code (run with node).
"""
import datetime, html, json, os, re, subprocess, sys

BASE = "https://nabdmalaeb.com/"
CN = {'egy': 'الكرة المصرية', 'eng': 'الدوري الإنجليزي', 'esp': 'الكرة الإسبانية', 'sau': 'الدوري السعودي',
      'arab': 'الكرة العربية', 'afr': 'الكرة الإفريقية', 'world': 'كرة عالمية', 'other': 'رياضات أخرى'}
SC = {'filgoal': '#0d5c2e', 'yallakora': '#7a1020', 'kooora': '#0b3d6b', 'btolat': '#5a2a8a', 'sky': '#123a5c',
      'aljazeera': '#6b4a0c', 'alarabiya': '#0f4c5c', 'bein': '#4b1f7a', 'goal': '#1a1a1a', 'masrawy': '#8a2a12', 'ahram': '#2a3f5c'}
MONTHS = ['يناير', 'فبراير', 'مارس', 'أبريل', 'مايو', 'يونيو', 'يوليو', 'أغسطس', 'سبتمبر', 'أكتوبر', 'نوفمبر', 'ديسمبر']
e = lambda s: html.escape(str(s), quote=True)


def hid(u):
    a = 5381
    for ch in u:
        a = (a * 33 + ord(ch)) & 0xFFFFFFFF
    d = '0123456789abcdefghijklmnopqrstuvwxyz'
    s = ''
    while True:
        a, r = divmod(a, 36); s = d[r] + s
        if not a:
            return s


def when(d):
    y, m, dd = d[:10].split('-')
    s = f"{int(dd)} {MONTHS[int(m) - 1]} {y}"
    return s + (' · ' + d[11:16] if len(d) > 10 else '')


def iso(d):
    return (d if len(d) > 10 else d + 'T12:00') + ':00+02:00'


def crests(page_html, titles):
    """Run the home page's crestsIn() on each title with node."""
    m = re.search(r'<script type="application/json" id="crestData">(.*?)</script>', page_html, re.S)
    a = page_html.index('const CREST=')
    b = page_html.index('const crestRow=')
    code = page_html[a:b]
    js = ("const __c=" + json.dumps(m.group(1)) + ";const document={getElementById:()=>({textContent:__c})};\n"
          + code + "\nconst T=JSON.parse(require('fs').readFileSync(0,'utf8'));"
          "process.stdout.write(JSON.stringify(T.map(t=>crestsIn(t))));")
    open('/tmp/_crests.js', 'w', encoding='utf-8').write(js)
    try:
        r = subprocess.run(['node', '/tmp/_crests.js'], input=json.dumps(titles).encode(), capture_output=True, timeout=60)
        out = json.loads(r.stdout)
        return [[k for k in ks if re.fullmatch(r'[a-z0-9_]+', k)] for ks in out]
    except Exception as ex:
        print('crests skipped:', ex)
        return [[] for _ in titles]


CSS = """:root{color-scheme:dark;--bg:#0b0d10;--ink:#eef1f4;--mute:#9aa3ad;--line:#23272d;--red:#c6ff3d;--on:#0b0d10;--card:#14181d}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:17px/1.8 Tajawal,"Segoe UI",Tahoma,sans-serif}
a{color:inherit}.wrap{max-width:760px;margin:0 auto;padding:0 16px}
header{border-bottom:1px solid var(--line);padding:12px 0}header .wrap{display:flex;justify-content:space-between;align-items:center;gap:10px}
.logo{display:flex;align-items:center;gap:8px;font:900 22px Cairo,sans-serif;text-decoration:none}.logo img{width:30px;height:30px}
.home{font-size:14px;color:var(--mute);text-decoration:none;border:1px solid var(--line);border-radius:8px;padding:4px 10px}
nav.bc{font-size:14px;color:var(--mute);margin:16px 0 6px}nav.bc a{text-decoration:none;color:var(--red)}
h1{font:800 clamp(22px,5vw,30px)/1.5 Cairo,sans-serif;margin:0 0 10px}
.meta{display:flex;flex-wrap:wrap;gap:6px 14px;align-items:center;color:var(--mute);font-size:14px;margin-bottom:14px}
.cr{display:inline-flex;gap:6px}.cr img{width:24px;height:24px;border-radius:50%;background:#fff;padding:2px;object-fit:contain}
.ph{aspect-ratio:16/9;border-radius:12px;overflow:hidden;background:var(--sc,#1d2229);margin-bottom:16px}.ph img{width:100%;height:100%;object-fit:cover;display:block}
.lbl{display:inline-block;font-size:12px;color:var(--mute);border:1px solid var(--line);border-radius:6px;padding:1px 8px}
.sum{font-size:19px;line-height:2;margin:8px 0 20px}
.srcb{border-top:1px solid var(--line);border-bottom:1px solid var(--line);padding:14px 0;display:flex;flex-wrap:wrap;gap:10px;align-items:center;justify-content:space-between}
.btn{background:var(--red);color:var(--on);font-weight:800;text-decoration:none;padding:10px 16px;border-radius:10px}
h2{font:800 20px Cairo,sans-serif;margin:26px 0 8px}ul.more{list-style:none;padding:0;margin:0}
ul.more li{border-bottom:1px solid var(--line);padding:10px 0}ul.more a{text-decoration:none;font-weight:700}ul.more span{display:block;color:var(--mute);font-size:13px}
footer{color:var(--mute);font-size:13px;padding:24px 0 40px}"""


def page(x, sources, sm, ks, more):
    src = sources.get(x['s'], {}).get('n', x['s'])
    pid = hid(x['u'])
    url = f"{BASE}n/{pid}.html"
    img = f"../img/{x['im']}" if x['im'] else ''
    abs_img = f"{BASE}img/{x['im']}" if x['im'] else f"{BASE}og-image.png"
    desc = sm if len(sm) <= 158 else sm[:155].rsplit(' ', 1)[0] + '…'
    cat = CN.get(x['c'], '')
    ld = {"@context": "https://schema.org", "@type": "NewsArticle", "headline": x['t'][:110], "description": desc,
          "inLanguage": "ar", "datePublished": iso(x['d']), "image": [abs_img], "mainEntityOfPage": url,
          "articleSection": cat, "isBasedOn": x['u'],
          "author": {"@type": "Organization", "name": "نبض الملاعب", "url": BASE},
          "publisher": {"@type": "NewsMediaOrganization", "name": "نبض الملاعب", "url": BASE,
                        "logo": {"@type": "ImageObject", "url": BASE + "icon-512.png"}}}
    crest_html = ''.join(f'<img src="../crests/{k}.webp" alt="" width="24" height="24">' for k in ks)
    more_html = ''.join(f'<li><a href="{hid(y["u"])}.html">{e(y["t"])}</a><span>{e(sources.get(y["s"], {}).get("n", ""))} · {e(when(y["d"]))}</span></li>' for y in more)
    t = x['t']
    return f"""<!DOCTYPE html>
<html lang="ar" dir="rtl">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{e(t)} | نبض الملاعب</title>
<meta name="description" content="{e(desc)}">
<link rel="canonical" href="{url}">
<meta name="robots" content="index,follow,max-image-preview:large">
<link rel="icon" href="../favicon.svg" type="image/svg+xml"><link rel="apple-touch-icon" href="../apple-touch-icon.png">
<meta name="theme-color" content="#0b0d10">
<meta property="og:type" content="article"><meta property="og:site_name" content="نبض الملاعب"><meta property="og:locale" content="ar_AR">
<meta property="og:url" content="{url}"><meta property="og:title" content="{e(t)}"><meta property="og:description" content="{e(desc)}">
<meta property="og:image" content="{abs_img}"><meta property="article:published_time" content="{iso(x['d'])}"><meta property="article:section" content="{e(cat)}">
<meta name="twitter:card" content="summary_large_image"><meta name="twitter:title" content="{e(t)}"><meta name="twitter:description" content="{e(desc)}"><meta name="twitter:image" content="{abs_img}">
<script type="application/ld+json">{json.dumps(ld, ensure_ascii=False).replace('</', '<\\/')}</script>
<link rel="preconnect" href="https://fonts.googleapis.com"><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Cairo:wght@700;800;900&family=Tajawal:wght@400;700&display=swap" rel="stylesheet">
<style>{CSS}</style>
</head>
<body>
<header><div class="wrap"><a class="logo" href="../"><img src="../favicon.svg" alt="">نبض الملاعب</a><a class="home" href="../">كل الأخبار ←</a></div></header>
<main class="wrap">
<nav class="bc"><a href="../">الرئيسية</a> › {e(cat)}</nav>
<article>
<h1>{e(t)}</h1>
<div class="meta">{f'<span class="cr">{crest_html}</span>' if crest_html else ''}<span>{e(src)}</span><time datetime="{iso(x['d'])}">{e(when(x['d']))}</time></div>
{f'<div class="ph" style="--sc:{SC.get(x["s"], "#1d2229")}"><img src="{img}" alt="{e(t)}" width="480" height="270"></div>' if img else ''}
<span class="lbl">ملخص نبض الملاعب</span>
<p class="sum">{e(sm)}</p>
<div class="srcb"><span>المصدر: {e(src)}</span><a class="btn" href="{e(x['u'])}" target="_blank" rel="noopener">اقرأ الخبر كاملًا على {e(src)} ↗</a></div>
</article>
{f'<h2>أخبار أخرى في {e(cat)}</h2><ul class="more">{more_html}</ul>' if more_html else ''}
</main>
<footer class="wrap">نبض الملاعب يلخص أهم الأخبار الرياضية بكلماته ويحيل دائمًا إلى المصدر الأصلي. <a href="../">العودة إلى الصفحة الرئيسية</a></footer>
</body>
</html>
"""


def main(site):
    ph = open(os.path.join(site, 'index.html'), encoding='utf-8').read()
    m = re.search(r'<script type="application/json" id="news">\n?(.*?)\n?</script>', ph, re.S)
    data = json.loads(m.group(1))
    sums = data.get('sum', {})
    items = []
    for i, it in enumerate(data['items']):
        s, c, t, u, d = it[:5]
        im = it[5] if len(it) > 5 and re.fullmatch(r'[0-9a-f]{14}\.jpg', it[5] or '') else ''
        items.append({'s': s, 'c': c, 't': t, 'u': u, 'd': d, 'im': im, 'k': d if len(d) > 10 else d + 'T00:00', 'i': i})
    items.sort(key=lambda x: (x['k'], -x['i']), reverse=True)
    withs = [x for x in items if isinstance(sums.get(x['u']), str) and sums[x['u']].strip()]
    ks = crests(ph, [x['t'] for x in withs])
    out = os.path.join(site, 'n')
    os.makedirs(out, exist_ok=True)
    keep = set()
    for x, k in zip(withs, ks):
        more = [y for y in withs if y is not x and y['c'] == x['c']][:6] or [y for y in withs if y is not x][:6]
        name = hid(x['u']) + '.html'
        keep.add(name)
        open(os.path.join(out, name), 'w', encoding='utf-8').write(page(x, data['sources'], sums[x['u']].strip(), k, more))
    removed = 0
    for f in os.listdir(out):
        if f.endswith('.html') and f not in keep:
            os.remove(os.path.join(out, f)); removed += 1
    today = datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(hours=2)
    urls = [f'  <url><loc>{BASE}</loc><lastmod>{today:%Y-%m-%d}</lastmod><changefreq>hourly</changefreq><priority>1.0</priority></url>']
    for x in withs:
        urls.append(f'  <url><loc>{BASE}n/{hid(x["u"])}.html</loc><lastmod>{x["d"][:10]}</lastmod><changefreq>weekly</changefreq><priority>0.7</priority></url>')
    open(os.path.join(site, 'sitemap.xml'), 'w', encoding='utf-8').write(
        '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' + '\n'.join(urls) + '\n</urlset>\n')
    print(f'pages={len(keep)} removed={removed} with_crests={sum(1 for k in ks if k)} sitemap_urls={len(urls)}')


if __name__ == '__main__':
    main(sys.argv[1] if len(sys.argv) > 1 else '.')
