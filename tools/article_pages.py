#!/usr/bin/env python3
"""Build one static page per summarised news story and per match, plus sitemap.xml.

Match pages (SITE_DIR/m/<id>.html, id = hash of "home|away|date") are made for
every match in matchData and kept for KEEP_DAYS days (m/index.json tracks dates).

Usage: python3 article_pages.py SITE_DIR

For every item in the <script id="news"> block that has a summary in
news["sum"], writes SITE_DIR/n/<id>.html (id = the same djb2 hash of the URL
the home page uses), with its own title, description, canonical URL, Open
Graph tags and NewsArticle JSON-LD. Pages for stories no longer listed stay
online (they are linked from Facebook posts) until KEEP_DAYS after they were
last listed (n/index.json tracks dates). sitemap.xml lists the home page and
every story and match page still kept.
Club crests are found with the home page's own crest code (run with node).
"""
import datetime, html, json, os, re, subprocess, sys

BASE = "https://nabdmalaeb.com/"
KEEP_DAYS = 30  # old story/match pages stay this long so shared links keep working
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


def run_crests(page_html, jobs):
    """Run the home page's own crest code with node. jobs: ["t", title] ->
    crest keys found in a headline; ["c", team, ctx] -> one crest key or ""."""
    m = re.search(r'<script type="application/json" id="crestData">(.*?)</script>', page_html, re.S)
    code = page_html[page_html.index('const CREST='):page_html.index('const crestRow=')]
    js = ("const __c=" + json.dumps(m.group(1)) + ";const document={getElementById:()=>({textContent:__c})};\n"
          + code + "\nconst J=JSON.parse(require('fs').readFileSync(0,'utf8'));"
          "process.stdout.write(JSON.stringify(J.map(j=>j[0]==='t'?crestsIn(j[1]):(crestKey(j[1],j[2])||''))));")
    open('/tmp/_crests.js', 'w', encoding='utf-8').write(js)
    ok = lambda k: bool(re.fullmatch(r'[a-z0-9_]+', k or ''))
    try:
        r = subprocess.run(['node', '/tmp/_crests.js'], input=json.dumps(jobs).encode(), capture_output=True, timeout=60)
        out = json.loads(r.stdout)
        return [[k for k in v if ok(k)] if isinstance(v, list) else (v if ok(v) else '') for v in out]
    except Exception as ex:
        print('crests skipped:', ex)
        return [[] if j[0] == 't' else '' for j in jobs]


def crests(page_html, titles):
    return run_crests(page_html, [['t', t] for t in titles])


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


DAYS = ['الاثنين', 'الثلاثاء', 'الأربعاء', 'الخميس', 'الجمعة', 'السبت', 'الأحد']
MCSS = """.sb{display:grid;grid-template-columns:1fr auto 1fr;align-items:center;gap:10px;background:var(--card);border:1px solid var(--line);border-radius:14px;padding:18px 12px;margin:14px 0}
.tm{display:flex;flex-direction:column;align-items:center;gap:8px;text-align:center;font:800 17px/1.4 Cairo,sans-serif}
.tm .bd{width:56px;height:56px;border-radius:50%;background:#fff;display:grid;place-items:center;color:#0b0d10;font:900 24px Cairo,sans-serif;overflow:hidden}
.tm .bd img{width:46px;height:46px;object-fit:contain}
.sc{text-align:center}.sc b{display:block;font:900 34px/1.2 Cairo,sans-serif;direction:rtl;unicode-bidi:isolate}.sc span{font-size:13px;color:var(--mute)}.sc span.live{color:var(--red);font-weight:800}"""


def day_ar(d):
    y, m, dd = map(int, d.split('-'))
    return DAYS[datetime.date(y, m, dd).weekday()] + ' ' + f"{dd} {MONTHS[m - 1]} {y}"


def msum(h, a, comp, date, t, sc, phase):
    """phase: 'pre' (not started at the snapshot), 'in' (playing), 'post' (over)."""
    when_ = f"يوم {day_ar(date)}"
    mm = re.fullmatch(r'\s*(\d+)\s*-\s*(\d+)\s*', sc or '')
    if mm and phase == 'in':
        return f"تُلعب مباراة {h} و{a} ضمن {comp} {when_}، وكانت النتيجة {mm.group(1)}-{mm.group(2)} عند آخر تحديث، وتتحدث هنا مباشرة للمباريات المدعومة."
    if not mm and phase == 'post':
        return f"أقيمت مباراة {h} و{a} ضمن {comp} {when_} الساعة {t} بتوقيت القاهرة، والنتيجة النهائية متاحة في المصدر أدناه وتظهر هنا عند التحديث القادم."
    if mm:
        x, y = int(mm.group(1)), int(mm.group(2))
        if x == y:
            return f"تعادل {h} و{a} بنتيجة {x}-{y} في مباراتهما ضمن {comp} {when_}."
        w, l, s1, s2 = (h, a, x, y) if x > y else (a, h, y, x)
        return f"فاز {w} على {l} بنتيجة {s1}-{s2} في المباراة التي جمعتهما ضمن {comp} {when_}، وانطلقت الساعة {t} بتوقيت القاهرة."
    return f"يلتقي {h} مع {a} ضمن {comp} {when_}، وتنطلق المباراة الساعة {t} بتوقيت القاهرة. تتحدث النتيجة هنا مباشرة أثناء اللعب للمباريات المدعومة."


MJS = r"""(()=>{const E=document.body.dataset.espn,D=document.body.dataset.date;if(!/^[a-z0-9._]+:\d+$/.test(E||''))return;const [lg,id]=E.split(':');
const H=document.body.dataset.h,A=document.body.dataset.a,C=document.body.dataset.c;
async function go(){try{const r=await fetch('https://site.api.espn.com/apis/site/v2/sports/soccer/'+lg+'/scoreboard?dates='+D.replace(/-/g,''),{cache:'no-store'});if(!r.ok)return;const j=await r.json();const ev=(j.events||[]).find(e=>e.id===id);if(!ev)return;
const cp=ev.competitions[0].competitors,hm=cp.find(x=>x.homeAway==='home'),aw=cp.find(x=>x.homeAway==='away'),st=ev.status.type.state;if(st==='pre')return;
const s1=+hm.score,s2=+aw.score;document.getElementById('sc').textContent=s1+' - '+s2;const L=document.getElementById('st');
if(st==='in'){const d=ev.status.type.shortDetail||'';L.textContent='مباشر · '+(/half/i.test(d)||d==='HT'?'استراحة':(ev.status.displayClock||''));L.className='live';setTimeout(go,30000)}
else{L.textContent='انتهت';L.className='';const S=document.getElementById('sum');S.textContent=s1===s2?`تعادل ${H} و${A} بنتيجة ${s1}-${s2} في مباراتهما ضمن ${C}.`:`فاز ${s1>s2?H:A} على ${s1>s2?A:H} بنتيجة ${Math.max(s1,s2)}-${Math.min(s1,s2)} في المباراة التي جمعتهما ضمن ${C}.`}}catch(e){}}
go()})();"""


def badge_html(name, key):
    ini = e((name.replace('ال', '', 1) if name.startswith('ال') else name)[:1] or '?')
    return f'<span class="bd">{f"<img src=../crests/{key}.webp alt=>" if key else ini}</span>'


def match_page(c, mt, date, ck, others, snap):
    h, a, t, u = mt[:4]
    sc = mt[4] if len(mt) > 4 else ''
    espn = mt[5] if len(mt) > 5 and re.fullmatch(r'[a-z0-9._]+:\d+', mt[5] or '') else ''
    comp = c['n']
    pid = hid(f"{h}|{a}|{date}")
    url = f"{BASE}m/{pid}.html"
    has = bool(re.fullmatch(r'\s*\d+\s*-\s*\d+\s*', sc or ''))
    ko = int(t[:2]) * 60 + int(t[3:5])
    if snap[:10] > date:
        phase = 'post'
    elif snap[:10] < date:
        phase = 'pre'
    else:
        dm = int(snap[11:13]) * 60 + int(snap[14:16]) - ko
        phase = 'pre' if dm < 0 else ('in' if dm <= 115 else 'post')
    title = f"{h} {sc.replace('-', ' - ') if has else 'ضد'} {a} | {comp}"
    sm = msum(h, a, comp, date, t, sc, phase)
    desc = sm[:158]
    src_dom = re.sub(r'^www\.', '', re.sub(r'^https?://([^/]+).*$', r'\1', u)) if u.startswith('https://') else ''
    srcname = {'filgoal.com': 'في الجول', 'yallakora.com': 'يلا كورة', 'btolat.com': 'بطولات', 'kooora.com': 'كووورة'}.get(src_dom, src_dom)
    end = (datetime.datetime.fromisoformat(f"{date}T{t}:00") + datetime.timedelta(hours=2)).strftime('%Y-%m-%dT%H:%M:00+02:00')
    teams = [{"@type": "SportsTeam", "name": h}, {"@type": "SportsTeam", "name": a}]
    # No nested superEvent: Google validates it as its own Event (needs startDate/location).
    ld = {"@context": "https://schema.org", "@type": "SportsEvent", "name": f"{h} ضد {a}", "sport": "Soccer",
          "startDate": f"{date}T{t}:00+02:00", "endDate": end, "eventStatus": "https://schema.org/EventScheduled",
          "eventAttendanceMode": "https://schema.org/OfflineEventAttendanceMode", "description": sm,
          "image": [f"{BASE}og-image.png"], "location": {"@type": "Place", "name": comp},
          "homeTeam": teams[0], "awayTeam": teams[1], "competitor": teams, "performer": teams,
          "url": url, "organizer": {"@type": "Organization", "name": comp}}
    more = ''.join(f'<li><a href="{hid(o[0] + "|" + o[1] + "|" + date)}.html">{e(o[0])} × {e(o[1])}</a><span>{e(o[2])}{" · " + e(o[4]) if len(o) > 4 and o[4] else ""}</span></li>' for o in others)
    status = {'post': 'انتهت', 'in': 'جارية عند آخر تحديث'}.get(phase, f'الساعة {e(t)} بتوقيت القاهرة')
    return f"""<!DOCTYPE html>
<html lang="ar" dir="rtl">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{e(title)} | نبض الملاعب</title>
<meta name="description" content="{e(desc)}">
<link rel="canonical" href="{url}">
<meta name="robots" content="index,follow,max-image-preview:large">
<link rel="icon" href="../favicon.svg" type="image/svg+xml"><link rel="apple-touch-icon" href="../apple-touch-icon.png">
<meta name="theme-color" content="#0b0d10">
<meta property="og:type" content="article"><meta property="og:site_name" content="نبض الملاعب"><meta property="og:locale" content="ar_AR">
<meta property="og:url" content="{url}"><meta property="og:title" content="{e(title)}"><meta property="og:description" content="{e(desc)}"><meta property="og:image" content="{BASE}og-image.png">
<meta name="twitter:card" content="summary_large_image"><meta name="twitter:title" content="{e(title)}"><meta name="twitter:description" content="{e(desc)}"><meta name="twitter:image" content="{BASE}og-image.png">
<script type="application/ld+json">{json.dumps(ld, ensure_ascii=False).replace('</', '<\\/')}</script>
<link rel="preconnect" href="https://fonts.googleapis.com"><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Cairo:wght@700;800;900&family=Tajawal:wght@400;700&display=swap" rel="stylesheet">
<style>{CSS}
{MCSS}</style>
</head>
<body data-espn="{e(espn)}" data-date="{e(date)}" data-h="{e(h)}" data-a="{e(a)}" data-c="{e(comp)}">
<header><div class="wrap"><a class="logo" href="../"><img src="../favicon.svg" alt="">نبض الملاعب</a><a class="home" href="../#matches">كل المباريات ←</a></div></header>
<main class="wrap">
<nav class="bc"><a href="../#matches">مباريات اليوم</a> › {e(comp)}</nav>
<article>
<h1>{e(h)} × {e(a)}</h1>
<div class="meta"><span>{e(comp)}</span><time datetime="{date}T{t}:00+02:00">{e(day_ar(date))} · {e(t)}</time></div>
<div class="sb"><div class="tm">{badge_html(h, ck.get(h, ''))}<span>{e(h)}</span></div><div class="sc"><b id="sc">{e(sc.replace('-', ' - ')) if has else e(t)}</b><span id="st">{status}</span></div><div class="tm">{badge_html(a, ck.get(a, ''))}<span>{e(a)}</span></div></div>
<span class="lbl">ملخص نبض الملاعب</span>
<p class="sum" id="sum">{e(sm)}</p>
{f'<div class="srcb"><span>المصدر: {e(srcname)}</span><a class="btn" href="{e(u)}" target="_blank" rel="noopener">تفاصيل المباراة على {e(srcname)} ↗</a></div>' if src_dom else ''}
</article>
{f'<h2>مباريات أخرى في {e(comp)}</h2><ul class="more">{more}</ul>' if more else ''}
</main>
<footer class="wrap">نبض الملاعب يعرض مواعيد ونتائج المباريات ويحيل دائمًا إلى المصدر. <a href="../">العودة إلى الصفحة الرئيسية</a></footer>
<script>{MJS}</script>
</body>
</html>
"""


def build_matches(site, ph):
    m = re.search(r'<script type="application/json" id="matchData">\n?(.*?)\n?</script>', ph, re.S)
    md = json.loads(m.group(1))
    date = md['date']
    out = os.path.join(site, 'm')
    os.makedirs(out, exist_ok=True)
    idx_path = os.path.join(out, 'index.json')
    try:
        idx = json.load(open(idx_path, encoding='utf-8'))
    except Exception:
        idx = {}
    keys = [(c['n'], team) for c in md['comps'] for mt in c['m'] for team in mt[:2]]
    # each competition's country context, with the page's own ctxOf()
    try:
        cx = subprocess.run(['node', '-e', ph[ph.index('const CTX'):ph.index('const crestKey')] +
                             "\nconst J=JSON.parse(require('fs').readFileSync(0,'utf8'));process.stdout.write(JSON.stringify(J.map(ctxOf)))"],
                            input=json.dumps([c['n'] for c in md['comps']]).encode(), capture_output=True, timeout=60)
        ctxs = dict(zip([c['n'] for c in md['comps']], json.loads(cx.stdout)))
    except Exception:
        ctxs = {}
    res = run_crests(ph, [['c', team, ctxs.get(comp, '')] for (comp, team) in keys]) if keys else []
    ck = {}
    for (comp, team), k in zip(keys, res):
        ck.setdefault(comp, {})[team] = k
    n = 0
    for c in md['comps']:
        for mt in c['m']:
            others = [o for o in c['m'] if o is not mt]
            pid = hid(f"{mt[0]}|{mt[1]}|{date}")
            open(os.path.join(out, pid + '.html'), 'w', encoding='utf-8').write(match_page(c, mt, date, ck.get(c['n'], {}), others, md.get('snap', date + 'T00:00')))
            idx[pid] = date; n += 1
    cutoff = (datetime.date.fromisoformat(date) - datetime.timedelta(days=KEEP_DAYS)).isoformat()
    removed = 0
    for pid, d in list(idx.items()):
        if d < cutoff:
            idx.pop(pid)
            fp = os.path.join(out, pid + '.html')
            if os.path.exists(fp):
                os.remove(fp); removed += 1
    for f in os.listdir(out):
        if f.endswith('.html') and f[:-5] not in idx:
            os.remove(os.path.join(out, f)); removed += 1
    json.dump(idx, open(idx_path, 'w', encoding='utf-8'), ensure_ascii=False, indent=0, sort_keys=True)
    print(f'match_pages={n} kept_total={len(idx)} removed={removed} with_crests={sum(1 for v in ck.values() for k in v.values() if k)}')
    return idx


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
    today = datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(hours=2)
    nidx_path = os.path.join(out, 'index.json')
    try:
        nidx = json.load(open(nidx_path, encoding='utf-8'))
    except Exception:
        nidx = {}
    for x in withs:
        nidx[hid(x['u'])] = max(nidx.get(hid(x['u']), ''), f'{today:%Y-%m-%d}')
    for f in os.listdir(out):  # pages already on disk but not yet tracked: start their clock today
        if f.endswith('.html') and f[:-5] not in nidx:
            nidx[f[:-5]] = f'{today:%Y-%m-%d}'
    cutoff = (today.date() - datetime.timedelta(days=KEEP_DAYS)).isoformat()
    removed = 0
    for pid, d in list(nidx.items()):
        if d < cutoff:
            nidx.pop(pid)
            fp = os.path.join(out, pid + '.html')
            if os.path.exists(fp):
                os.remove(fp); removed += 1
    for pid in list(nidx):
        if not os.path.exists(os.path.join(out, pid + '.html')):
            nidx.pop(pid)
    json.dump(nidx, open(nidx_path, 'w', encoding='utf-8'), ensure_ascii=False, indent=0, sort_keys=True)
    midx = build_matches(site, ph)
    urls = [f'  <url><loc>{BASE}</loc><lastmod>{today:%Y-%m-%d}</lastmod><changefreq>hourly</changefreq><priority>1.0</priority></url>']
    listed = set()
    for x in withs:
        listed.add(hid(x['u']))
        urls.append(f'  <url><loc>{BASE}n/{hid(x["u"])}.html</loc><lastmod>{x["d"][:10]}</lastmod><changefreq>weekly</changefreq><priority>0.7</priority></url>')
    for pid, d in sorted(nidx.items(), key=lambda kv: kv[1], reverse=True):
        if pid not in listed:
            urls.append(f'  <url><loc>{BASE}n/{pid}.html</loc><lastmod>{d}</lastmod><changefreq>monthly</changefreq><priority>0.5</priority></url>')
    for pid, d in sorted(midx.items(), key=lambda kv: kv[1], reverse=True):
        urls.append(f'  <url><loc>{BASE}m/{pid}.html</loc><lastmod>{d}</lastmod><changefreq>hourly</changefreq><priority>0.6</priority></url>')
    open(os.path.join(site, 'sitemap.xml'), 'w', encoding='utf-8').write(
        '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' + '\n'.join(urls) + '\n</urlset>\n')
    print(f'pages={len(keep)} archived={len(nidx) - len(keep)} removed={removed} with_crests={sum(1 for k in ks if k)} sitemap_urls={len(urls)}')


if __name__ == '__main__':
    main(sys.argv[1] if len(sys.argv) > 1 else '.')
