#!/usr/bin/env python3
"""DSO Forum 999-Betriebsstörungen direkt abrufen (kein Websearch-Ersatz).
Listet Threads mit letztem Beitrag <=120 Min, lädt sie, extrahiert frische Beiträge."""
import argparse, hashlib, html, json, os, re, sys, urllib.request
from urllib.parse import urljoin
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

ENDED_RE=re.compile(r'\b(beendet|behoben|aufgehoben|entstört|wieder frei|strecke frei|normalbetrieb|läuft wieder|verkehr läuft|störung vorbei|wieder aufgenommen|freigegeben)\b',re.I)
UPDATE_RE=re.compile(r'\b(update|weiterhin|noch immer|voraussichtlich|verlängert|ersatzverkehr|umleitung|teilausfall|ausfall|verspätung|gesperrt|sperrung|bis \d|ab \d)\b',re.I)
IMG_SKIP=re.compile(r'(smiley|emoticon|/templates/|/images/icons?/|avatar|button|logo|spacer|blank\.|pixel)',re.I)
def classify(text):
 if ENDED_RE.search(text): return 'ended'
 if UPDATE_RE.search(text): return 'update'
 return 'report'
def extract_author(segment_before, segment):
 # Phorum header variants: "geschrieben von: <a..>user</a>" / "von <b>user</b>" / profile link
 for pat in [r'geschrieben von:?\s*(?:<[^>]+>\s*)*([^<\n]{2,60})',
             r'profile\.php\?[^"\']*["\'][^>]*>([^<]{2,60})</a>',
             r'class="[^"]*author[^"]*"[^>]*>(?:<[^>]+>\s*)*([^<\n]{2,60})',
             r'\bvon:?\s*<b>([^<]{2,60})</b>']:
  m=re.search(pat,segment_before,re.I|re.S)
  if m:
   a=clean(m.group(1)).strip(' :')
   if a and a.lower() not in ('datum','thema','beitrag'): return a
 return None
def extract_photos(segment, thread_url, author):
 photos=[]; seen=set()
 # cut navigation/footer
 seg=re.split(r'navigieren:|Optionen:|This forum is powered',segment,flags=re.I)[0]
 for m in re.finditer(r'<img[^>]+>',seg,re.I):
  tag=m.group(0)
  src=re.search(r'\bsrc=["\']([^"\']+)',tag,re.I)
  if not src: continue
  url=urljoin(thread_url,html.unescape(src.group(1)))
  if IMG_SKIP.search(url): continue
  if not re.search(r'\.(jpe?g|png|webp)(\?|$)',url,re.I): continue
  w=re.search(r'\bwidth=["\']?(\d+)',tag,re.I)
  if w and int(w.group(1))<200: continue
  if url in seen: continue
  seen.add(url)
  alt=re.search(r'\balt=["\']([^"\']*)',tag,re.I)
  photos.append({'url':url,'alt':clean(alt.group(1)) if alt else '',
    'author':author,'source':'DSO (Drehscheibe Online)','thread_url':thread_url,
    'attribution':f"📸 Foto: {author or 'DSO-User'} via DSO (Drehscheibe Online) – {thread_url}",
    'rights_note':'Nur mit dieser Quellen-/User-Nennung und Link zum DSO-Beitrag verwenden, Wasserzeichen/Copyright-Hinweise nicht entfernen, bei Widerspruch des Urhebers sofort entfernen.'})
 return photos
def parse_messages(page,now,max_age_min,thread_url):
 msgs=[]; dates=list(re.finditer(r'Datum:\s*((?:Heute|Gestern), \d\d:\d\d(?::\d\d)?|\d\d\.\d\d\.\d\d \d\d:\d\d)',page))
 for i,dm in enumerate(dates):
  start=dm.end(); end=dates[i+1].start() if i+1<len(dates) else len(page)
  seg=page[start:end]
  # body ends at navigation
  body=re.split(r'navigieren:|Optionen:|This forum is powered',seg,flags=re.I)[0]
  txt=clean(body)[:2000]
  mw=parse_when(dm.group(1),now)
  if not mw or not txt: continue
  hdr_start=max(0,page.rfind('navigieren:',0,dm.start()),dm.start()-2500)
  author=extract_author(page[hdr_start:dm.start()],seg)
  txt_exp,found=ds100_expand(txt)
  status=classify(txt)
  msgs.append({'at':mw.isoformat(),'author':author,'text':txt,'text_expanded':txt_exp,
   'ds100':found,'status':status,'is_reply':i>0,
   'dedup_key':hashlib.sha1(f"{thread_url}|{mw.isoformat()}|{author}|{txt[:120]}".encode()).hexdigest()[:16],
   'photos':extract_photos(seg,thread_url,author),
   'fresh':(now-mw).total_seconds()<=max_age_min*60})
 return msgs
def main():
 ap=argparse.ArgumentParser(); ap.add_argument('--max-age-min',type=int,default=120); ap.add_argument('--now'); ap.add_argument('--selftest',action='store_true'); a=ap.parse_args()
 if a.selftest:
  now=datetime(2026,12,23,18,40,tzinfo=TZ)
  sample='geschrieben von: <a href="profile.php?1">FotoUser</a> Datum: Heute, 18:30 <br>Störung FF behoben, Verkehr läuft wieder <img src="https://example.org/foto.jpg" width="800" alt="Stellwerk"> navigieren: x Datum: Heute, 18:35 <br>Update: weiterhin Ersatzverkehr <img src="/templates/smiley.gif">'
  ms=parse_messages(sample,now,120,'https://www.drehscheibe-online.de/foren/read.php?109,1')
  assert ms[0]['author']=='FotoUser' and ms[0]['status']=='ended' and ms[0]['photos'] and 'FotoUser via DSO' in ms[0]['photos'][0]['attribution'],ms
  assert ms[1]['status']=='update' and ms[1]['is_reply'] and not ms[1]['photos'],ms
  print(json.dumps({'selftest':'ok','messages':ms},ensure_ascii=False,indent=2)); return 0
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
  item={'title':title,'title_expanded':title_exp,'ds100':ds100,'url':url,'last_post_at':when.isoformat(),'age_min':round((now-when).total_seconds()/60),'bue':bool(re.search(r'\bBÜ\b|Bahnübergang',title,re.I)),'messages':[],'photos':[],'status':'report','has_new_reply':False}
  try:
   page=fetch(url)
   all_msgs=parse_messages(page,now,a.max_age_min,url)
   fresh=[m for m in all_msgs if m['fresh']]
   item['messages']=fresh
   item['messages_total']=len(all_msgs)
   item['has_new_reply']=any(m['is_reply'] for m in fresh)
   item['status']=fresh[-1]['status'] if fresh else 'report'
   item['photos']=[ph for m in fresh for ph in m['photos']]
   for m in fresh: item['ds100'].update(m.pop('ds100',{}))
  except Exception as e: item['error']=str(e)
  out['threads'].append(item)
 print(json.dumps(out,ensure_ascii=False,indent=2)); return 0
if __name__=='__main__': sys.exit(main())
