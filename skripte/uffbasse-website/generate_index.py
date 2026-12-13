#!/usr/bin/env python3
"""Erzeugt index.html (Inhaltsverzeichnis) aus gesamtpaket txt. Selbstständig aktualisierbar."""
import html, re, pathlib
src = pathlib.Path.home()/"workspace/instagram/uffbasse-frankfurt/gesamtpaket-alle-gruppen-2026-12-12.txt"
out = pathlib.Path(__file__).parent/"index.html"
sections=[]; cur=None
for line in src.read_text(encoding="utf-8").splitlines():
    line=line.strip()
    if not line: continue
    m=re.match(r"^(.+?):\s+((?:https?://|bit\.ly/|kutt\.it/)\S+)$", line)
    if m:
        if cur is None: cur=("Gruppen",[]); sections.append(cur)
        url=m.group(2)
        if not url.startswith("http"): url="https://"+url
        cur[1].append((m.group(1),url))
    elif line[0] in "🏠🗺🏙📍📩📘📱" or line.isupper():
        if "Sichtungen" in line or "UFFBASSE /" in line: continue
        cur=(re.sub(r"^[^\w]+","",line).title(),[]); sections.append(cur)
body=""
for title,items in sections:
    if not items: continue
    body+=f"<h2>{html.escape(title)}</h2><ul>"
    for name,url in items:
        label=name if any(x in name for x in ("Facebook","Instagram","Threads","Mastodon")) else f"Blitzer {name} – Telegram Gruppe/Kanal"
        body+=f'<li><a href="{html.escape(url)}" rel="noopener">{html.escape(label)}</a></li>'
    body+="</ul>"
page=f"""<!DOCTYPE html><html lang="de"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Uffbasse Blitzer – Alle Telegram Gruppen & Kanäle | Blitzerwarnung Deutschland</title>
<meta name="description" content="Blitzer, Kontrollen, Rotlicht und Verkehrswarnungen: Alle Uffbasse Telegram Gruppen und Kanäle, Facebook Gruppen und Seiten, Instagram, Threads und Mastodon nach Bundesland, Ballungsraum und Rhein-Main. Frankfurt, Berlin, München, Köln, Hamburg, Stuttgart und ganz Deutschland.">
<meta name="keywords" content="Blitzer,Blitzerwarnung,Kontrolle,Rotlicht,Telegram,Frankfurt,Berlin,München,Köln,Hamburg,Autobahn,Uffbasse">
<meta property="og:title" content="Uffbasse Blitzer – Alle Gruppen"><meta property="og:type" content="website">
<style>body{{font-family:system-ui,sans-serif;background:#111;color:#eee;max-width:800px;margin:auto;padding:20px}}a{{color:#ffd400}}input{{width:100%;padding:12px;font-size:18px;border-radius:8px}}li{{margin:8px 0}}</style>
<script type="application/ld+json">{{"@context":"https://schema.org","@type":"WebSite","name":"Uffbasse Blitzer","description":"Blitzerwarnungen Telegram Gruppen Deutschland"}}</script>
</head><body><h1>📸 Uffbasse / Blitzer – Alle Gruppen & Kanäle</h1>
<p>Blitzer, Polizeikontrollen, Rotlicht, Sperrungen und Verkehr in deiner Region. Wähle Bundesland oder Ballungsraum. Sichtungen per DM an @Uffbasse_bot.</p>
<input id="q" placeholder="Region suchen, z. B. Frankfurt, Bayern, Dresden…" oninput="document.querySelectorAll('li').forEach(e=>e.style.display=e.textContent.toLowerCase().includes(this.value.toLowerCase())?'':'none')">
{body}
<footer><p>#blitzer #kontrolle #verkehr #uffbasse</p></footer></body></html>"""
out.write_text(page,encoding="utf-8")
print(out, len(page))
