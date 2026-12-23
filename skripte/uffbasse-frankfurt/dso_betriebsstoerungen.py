#!/usr/bin/env python3
"""DSO Forum 999-Betriebsstörungen direkt abrufen (kein Websearch-Ersatz).
Listet Threads mit letztem Beitrag <=120 Min, lädt sie, extrahiert frische Beiträge."""
import argparse, html, json, os, re, sys, urllib.request
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
TZ=ZoneInfo('Europe/Berlin'); BASE='https://www.drehscheibe-online.de/foren/'
# DS100/Ril-100-Kürzel -> Betriebsstellenname (Klaus 23.12.2026 18:29 CET: Namen ausschreiben).
# Quelle: DB-Betriebsstellenverzeichnis (DS100), Liste ds100_kuerzel.json neben diesem Skript;
# Primärquelle DB Open Data https://download-data.deutschebahn.com/static/datasets/betriebsstellen/DBNetz-Betriebsstellenverzeichnis-Stand2021-10.csv
# (CC BY 4.0, DB InfraGO), Fallback-Liste aus http://www.lokomotive-online.de/Eingang/Download/Betriebsstellenkuerzel.pdf
try:
 with open(os.path.join(os.path.dirname(os.path.abspath(__file__)),'ds100_kuerzel.json'),encoding='utf-8') as f: DS100=json.load(f)
except Exception: DS100={}
DS100_SKIP={'DB','ICE','IC','EC','RE','RB','S','BÜ','ESTW','DSTW','GSM','PZB','LZB','ETCS','SPNV','SPFV','SGV','DSO','Uhr','km','Vmax','Hbf','Bf','Hp','Abzw','Üst','NRW','BW','BY','HE','NI','RP','SH','MV','BB','SN','ST','TH','SL','HH','HB','BE','ÖBB','SBB','DBAG','EVU','EIU','Ril','DS100','VZ','VzG','Bahn','Zug','Gleis','Weiche','Signal'}
def ds100_expand(text):
 """Kürzel im Text als 'FF (Frankfurt (Main) Hbf)' ausschreiben, Treffer sammeln."""
 found={}
 def rep(m):
  code=m.group(0)
  if code in DS100_SKIP or code not in DS100: return code
  found[code]=DS100[code]; return f"{code} ({DS100[code]})"
 return re.sub(r'\b[A-Z][A-Z0-9]{1,5}\b',rep,text),found
def fetch(url):
 req=urllib.request.Request(url,headers={'User-Agent':'Mozilla/5.0 Uffbasse-Monitor'})
 with urllib.request.urlopen(req,timeout=30) as r: return r.read().decode('utf-8','replace')
def clean(s):
 s=re.sub(r'<br\s*/?>','\n',s,flags=re.I); s=re.sub(r'<[^>]+>',' ',s)
 return re.sub(r'[ \t]+',' ',html.unescape(s)).strip()
def parse_when(s,now):
 s=clean(s)
 m=re.match(r'Heute, (\d\d):(\d\d)',s)
 if m: return now.replace(hour=int(m.group(1)),minute=int(m.group(2)),second=0,microsecond=0)
 m=re.match(r'Gestern, (\d\d):(\d\d)',s)
 if m: return (now-timedelta(days=1)).replace(hour=int(m.group(1)),minute=int(m.group(2)),second=0,microsecond=0)
 m=re.match(r'(\d\d)\.(\d\d)\.(\d\d) (\d\d):(\d\d)',s)
 if m: return datetime(2000+int(m.group(3)),int(m.group(2)),int(m.group(1)),int(m.group(4)),int(m.group(5)),tzinfo=TZ)
 return None
def main():
 ap=argparse.ArgumentParser(); ap.add_argument('--max-age-min',type=int,default=120); ap.add_argument('--now'); a=ap.parse_args()
 now=datetime.fromisoformat(a.now) if a.now else datetime.now(TZ)
 if now.tzinfo is None: now=now.replace(tzinfo=TZ)
 out={'checked_at':now.isoformat(),'source':'DSO Forum 999-Betriebsstörungen','url':BASE+'list.php?109','threads':[],'errors':[]}
 try: lst=fetch(out['url'])
 except Exception as e: out['errors'].append(str(e)); print(json.dumps(out,ensure_ascii=False,indent=2)); return 1
 rows=re.findall(r'<tr[^>]*>(.*?)</tr>',lst,re.S)
 for row in rows:
  sm=re.search(r'class="subjectlink" href="([^"]+)">([^<]+)</a>',row)
  if not sm: continue
  dates=re.findall(r'>(Heute, [^<]+|Gestern, [^<]+|\d\d\.\d\d\.\d\d \d\d:\d\d)</a>',row)
  if not dates: continue
  when=parse_when(dates[-1],now)
  if not when or (now-when).total_seconds()>a.max_age_min*60 or when>now+timedelta(minutes=5): continue
  title=clean(sm.group(2)); url=html.unescape(sm.group(1))
  title_exp,ds100=ds100_expand(title)
  item={'title':title,'title_expanded':title_exp,'ds100':ds100,'url':url,'last_post_at':when.isoformat(),'age_min':round((now-when).total_seconds()/60),'bue':bool(re.search(r'\bBÜ\b|Bahnübergang',title,re.I)),'messages':[]}
  try:
   page=fetch(url)
   # Beiträge: Datum + Textblöcke grob, frische nur
   for dm in re.finditer(r'Datum:\s*((?:Heute|Gestern), \d\d:\d\d(?::\d\d)?|\d\d\.\d\d\.\d\d \d\d:\d\d)(.*?)(?=Datum:\s*(?:(?:Heute|Gestern),|\d\d\.\d\d\.\d\d)|This forum is powered|$)',page,re.S):
    mw=parse_when(dm.group(1),now)
    if mw and (now-mw).total_seconds()<=a.max_age_min*60:
     txt=clean(dm.group(2))[:2000]
     if txt:
      txt_exp,found=ds100_expand(txt); item['ds100'].update(found)
      item['messages'].append({'at':mw.isoformat(),'text':txt,'text_expanded':txt_exp})
  except Exception as e: item['error']=str(e)
  out['threads'].append(item)
 print(json.dumps(out,ensure_ascii=False,indent=2)); return 0
if __name__=='__main__': sys.exit(main())
