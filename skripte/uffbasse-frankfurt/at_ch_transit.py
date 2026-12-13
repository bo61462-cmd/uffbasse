#!/usr/bin/env python3
"""AT/CH Grenz- und Transitachsen fuer Transit-Gruppe + Autobahn-Gruppe D/A/CH.
AT: ASFINAG Public RSS (frei, kein Key) statt verkehrjetzt.at (Test 5 Tage, dann Tarif).
CH: opentransportdata.swiss DATEX II, kostenloser Key noetig (Env OPENTRANSPORTDATA_API_KEY);
ohne Key freier Gotthard-Fallback gotthard.jubr.app (ASTRA-Daten, Attribution Pflicht),
nur A2 Gotthard Stau ab +10 Min./Tunnelsperrung. Keine freie Vollquelle A1/A3/A4/A13.
Nur Transitachsen, keine Wien-/Inland-Flut. Ausgabe JSON."""
import json, os, re, sys, urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone, timedelta

AT_ROADS={"A1","A8","A9","A10","A12","A13","A14"}
CH_ROADS={"A1","A2","A3","A4","A13"}
BORDER=["Walserberg","Kiefersfelden","Kufstein","Brenner","Suben","Passau","Lindau","Hoerbranz","Hörbranz","Feldkirch","Basel","Weil am Rhein","Rheinfelden","Konstanz","Kreuzlingen","Schaffhausen","Thayngen","St. Margrethen","Diepoldsau","Chiasso","Gotthard","San Bernardino"]
SEVERE=["Vollsperr","gesperrt","Geisterfahrer","Unfall","Stau","Blockabfertigung","Kettenpflicht","Schneefall","Glatteis"]
def fetch(url, data=None, headers=None):
    req=urllib.request.Request(url,data=data,headers={"User-Agent":"Uffbasse/1.0",**(headers or {})})
    with urllib.request.urlopen(req,timeout=25) as r: return r.read()
def road_of(text):
    m=re.search(r"\bA\s?(\d{1,2})\b",text); return "A"+m.group(1) if m else None
def at():
    root=ET.fromstring(fetch("https://publiccontent.asfinag.at/rss/feed/de/trafficmessages"))
    ns={"a":"http://www.w3.org/2005/Atom"}; out=[]; cutoff=datetime.now(timezone.utc)-timedelta(hours=3)
    for e in root.findall("a:entry",ns):
        title=e.findtext("a:title","",ns); content=e.findtext("a:content","",ns); upd=e.findtext("a:updated","",ns)
        road=road_of(content)
        if road not in AT_ROADS and not any(b.lower() in content.lower() for b in BORDER): continue
        if "Wien" in content and not any(b.lower() in content.lower() for b in BORDER): continue
        try: fresh=datetime.fromisoformat(upd.replace("Z","+00:00"))>=cutoff
        except Exception: fresh=False
        severe=any(s.lower() in (title+content).lower() for s in SEVERE)
        out.append({"id":"at-"+e.findtext("a:id","",ns),"country":"AT","road":road,"title":title,"text":content,"updated":upd,"fresh_3h":fresh,"severe":severe,"source":"ASFINAG"})
    return out
def ch_gotthard_free():
    """Freie Alternative ohne Key: gotthard.jubr.app republished ASTRA DATEX II
    (alle ~3 Min.), Endpoints ausdruecklich frei, Attribution+Zeit Pflicht.
    Nur schwere Lage: Tunnel gesperrt oder Stau/Wartezeit >=10 Min. je Portal."""
    data=json.loads(fetch("https://gotthard.jubr.app/api/gotthard.php").decode("utf-8","replace"))
    upd=data.get("updated")
    try: fresh=datetime.fromisoformat(upd.replace("Z","+00:00"))>=datetime.now(timezone.utc)-timedelta(minutes=20)
    except Exception: fresh=False
    if not fresh: return [],"gotthard_free_stale_gt20min"
    tunnel=data.get("tunnel") or {}; out=[]
    if tunnel.get("status") not in (None,"open"):
        reason=tunnel.get("closureReason") or tunnel.get("status")
        out.append({"id":f"ch-gotthard-closed-{upd}","country":"CH","road":"A2","title":"Gotthard-Tunnel gesperrt","text":f"A2 Gotthard-Tunnel gesperrt ({reason}), Stand {upd}. Quelle: ASTRA via gotthard.jubr.app","updated":upd,"fresh_3h":True,"severe":True,"source":"ASTRA via gotthard.jubr.app"})
    for side,label in (("north","Nordportal Göschenen Richtung Süden"),("south","Südportal Airolo Richtung Norden")):
        p=tunnel.get(side) or {}; km=p.get("queueKm"); wait=p.get("waitMinutes")
        if (wait or 0)>=10 or (km or 0)>=1:
            cause=f", Ursache: {p['cause']}" if p.get("cause") else ""
            out.append({"id":f"ch-gotthard-{side}-{km}-{wait}","country":"CH","road":"A2","title":"Stau Gotthard-Tunnel","text":f"A2 Gotthard-Tunnel {label}: {km} km Stau, ca. {wait} Min. Wartezeit{cause}, Stand {upd}. Quelle: ASTRA via gotthard.jubr.app","updated":upd,"fresh_3h":True,"severe":True,"source":"ASTRA via gotthard.jubr.app"})
    return out,"ok_gotthard_free_no_key_a2_only"
def ch():
    key=os.environ.get("OPENTRANSPORTDATA_API_KEY","").strip()
    if not key: return ch_gotthard_free()
    body=b"""<?xml version="1.0"?><soap:Envelope xmlns:soap="http://schemas.xmlsoap.org/soap/envelope/"><soap:Body><pullTrafficMessages xmlns="http://opentransportdata.swiss/TDP/Soap_Datex2/Pull/v1"/></soap:Body></soap:Envelope>"""
    raw=fetch("https://api.opentransportdata.swiss/TDP/Soap_Datex2/TrafficSituations/Pull",data=body,headers={"Authorization":"Bearer "+key,"SOAPAction":"http://opentransportdata.swiss/TDP/Soap_Datex2/Pull/v1/pullTrafficMessages","Content-Type":"text/xml"})
    text=raw.decode("utf-8","replace"); out=[]
    # DATEX-Textbloecke grob extrahieren, streng Transit filtern
    for chunk in re.split(r"<[^>]*situationRecord",text)[1:]:
        plain=re.sub(r"<[^>]+>"," ",chunk); plain=re.sub(r"\s+"," ",plain).strip()
        road=road_of(plain)
        if road in CH_ROADS or any(b.lower() in plain.lower() for b in BORDER):
            out.append({"id":"ch-"+str(abs(hash(plain[:200]))),"country":"CH","road":road,"title":"Verkehrsmeldung","text":plain[:600],"updated":None,"fresh_3h":True,"severe":any(s.lower() in plain.lower() for s in SEVERE),"source":"ASTRA/opentransportdata.swiss"})
    return out,"ok"
if __name__=="__main__":
    try: a=at(); ae="ok"
    except Exception as ex: a=[]; ae=str(ex)
    try: c,ce=ch()
    except Exception as ex: c=[]; ce=str(ex)
    print(json.dumps({"at_status":ae,"ch_status":ce,"items":a+c},ensure_ascii=False,indent=1))
