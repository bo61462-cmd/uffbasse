#!/usr/bin/env python3
import subprocess, json, os, sys, re, datetime
BASE=os.path.expanduser("~/workspace/goals/mehr-buchungen-f-r-meinen-fahrdienst/hidden_files/uffbasse/")
TP=os.path.expanduser("~/workspace/instagram/uffbasse-frankfurt/telegram_post.py")
RESULT=BASE+"presse-kw53-wochenposts-2026-12-25.json"
NRW=-1001224108137; AUTOBAHN=-1001385426530; NDS=-1001455639122
# slug, behoerde, source_url, targets, overview_text, [(date, ort)]
SRC=[
 ("trier","Polizeipräsidium Trier","https://mail.freenet.de/polizeimeldungen/rheinland-pfalz/pol-pptr-geschwindigkeitsmessungen-der-polizei-in-der-53.-kalenderwoche_6415571-40522446.html",
  [-1005721111827,-1001118821233,AUTOBAHN],
  "📷 Geschwindigkeitsmessungen Polizeipräsidium Trier – 53. KW, 28.–30.12.2026\nMo 28.12.: Echternacherbrück; B50n Zeltingen-Rachtig; B53 Kröv\nDi 29.12.: A64 Langsur; B49 Wittlich; A602 Kenn\nMi 30.12.: B53 Traben-Trarbach; B53 Kröv\nPlanung kann sich kurzfristig ändern, weitere Messungen möglich.\nQuelle: Polizeipräsidium Trier https://mail.freenet.de/polizeimeldungen/rheinland-pfalz/pol-pptr-geschwindigkeitsmessungen-der-polizei-in-der-53.-kalenderwoche_6415571-40522446.html\n#Trier #Wittlich #Kröv #TrabenTrarbach #Blitzer #RheinlandPfalz",
  [("2026-12-28","PP Trier: Echternacherbrück/B50n Zeltingen-Rachtig/B53 Kröv"),("2026-12-29","PP Trier: A64 Langsur/B49 Wittlich/A602 Kenn"),("2026-12-30","PP Trier: B53 Traben-Trarbach/B53 Kröv")]),
 ("saarland","Landespolizeidirektion Saarland","https://mail.freenet.de/polizeimeldungen/saarland/pol-sl-geschwindigkeitskontrollen-im-saarland-ankuendigung-der-kontrolloertlichkeiten-und-zeiten-53.-kw-2026_6414692-40522442.html",
  [-1001417285324,AUTOBAHN],
  "📷 Geschwindigkeitskontrollen Saarland – 53. KW, 28.12.2026–03.01.2027\nMo 28.12.: B41 St. Wendel–Neunkirchen; L108 St. Ingbert–Fechingen; B406 Nennig–Oberleuken\nDi 29.12.: L165 Völklingen–Lauterbach; A620 Saarbrücken–Saarlouis; B268 Wadern-Nunkirchen–Landesgrenze RLP\nMi 30.12.: A1 Eppelborn–Riegelsberg; L158 Mettlach–Losheim; B51 Saarhölzbach–Merzig\nDo 31.12.: A62 Nonnweiler–Landesgrenze RLP; A8 Saarlouis–Landesgrenze Luxemburg; B41 Johannisbrücke\nFr 01.01.: B420 Ottweiler–Landesgrenze RLP; B269 Saarlouis–Lebach; A623 Saarbrücken-Herrensohr–Friedrichsthal\nSa 02.01.: A6 Fechingen–Landesgrenze Frankreich; B51 Güdingen–Landesgrenze Frankreich\nSo 03.01.: L241 Spiesen-Elversberg–Rohrbach; L157 Weiskirchen–Losheim am See\nPlanung kann sich kurzfristig ändern, weitere Kontrollen möglich.\nQuelle: Landespolizeidirektion Saarland https://mail.freenet.de/polizeimeldungen/saarland/pol-sl-geschwindigkeitskontrollen-im-saarland-ankuendigung-der-kontrolloertlichkeiten-und-zeiten-53.-kw-2026_6414692-40522442.html\n#Saarland #Saarbrücken #Neunkirchen #Saarlouis #Blitzer",
  [("2026-12-28","Saarland B41/L108/B406"),("2026-12-29","Saarland L165/A620/B268"),("2026-12-30","Saarland A1/L158/B51"),("2026-12-31","Saarland A62/A8/B41 Johannisbrücke"),("2027-01-01","Saarland B420/B269/A623"),("2027-01-02","Saarland A6/B51 Güdingen"),("2027-01-03","Saarland L241/L157")]),
 ("ennepe-ruhr","Ennepe-Ruhr-Kreis","https://www.herdecke.de/portal/meldungen/verkehrssicherheit-hier-blitzt-der-kreis-900002073-37460.html",
  [-1001357453124,NRW],
  "📷 Geschwindigkeitsmessungen Ennepe-Ruhr-Kreis – 29.12.2026\nDi 29.12.: Gevelsberg (Haßlinghauser Str., Eichholzstr., Schwelmer Str.)\nPlanung kann sich kurzfristig ändern, weitere Kontrollen möglich.\nQuelle: Ennepe-Ruhr-Kreis https://www.herdecke.de/portal/meldungen/verkehrssicherheit-hier-blitzt-der-kreis-900002073-37460.html\n#Gevelsberg #EnnepeRuhr #Blitzer #NRW",
  [("2026-12-29","Ennepe-Ruhr: Gevelsberg Haßlinghauser/Eichholz/Schwelmer")]),
 ("gelsenkirchen","Stadt Gelsenkirchen","https://www.gelsenkirchen.de/de/_meta/aktuelles/artikel/73829-blitzer-vom-28-dezember-bis-4-januar-2027",
  [-1005650102312,NRW],
  "📷 Blitzer Stadt Gelsenkirchen – 28.12.2026–04.01.2027\nMo 28.12.: Wilhelmine-Victoria-Straße, Rheinische Straße, Horster Straße, Springbachgasse, Trinenkamp, Brößweg\nDi 29.12.: Fürstinnenstraße, Warendorfer Straße, Gabelskamp, Märkische Straße, Gewerkenstraße, Gräftenhof\nMi 30.12.: Dessauerstraße, Peterstraße, Obererle, Theodor-Otte-Straße, Hüttweg, Breddestraße\nDo 31.12.: Lehrhovebruch, Recklinghauser Straße, Alfred-Zingler-Straße, Kirchhellenstraße\nMo 04.01.: Mentzelstraße, Ewaldstraße, Weberstraße, Hochkampstraße, Neuhüller Straße, Gecksheide\nPlanung kann sich kurzfristig ändern.\nQuelle: Stadt Gelsenkirchen https://www.gelsenkirchen.de/de/_meta/aktuelles/artikel/73829-blitzer-vom-28-dezember-bis-4-januar-2027\n#Gelsenkirchen #Blitzer #NRW",
  [("2026-12-28","Gelsenkirchen Wilhelmine-Victoria/Rheinische/Horster/Springbachgasse/Trinenkamp/Brößweg"),("2026-12-29","Gelsenkirchen Fürstinnen/Warendorfer/Gabelskamp/Märkische/Gewerken/Gräftenhof"),("2026-12-30","Gelsenkirchen Dessauer/Peter/Obererle/Theodor-Otte/Hüttweg/Bredde"),("2026-12-31","Gelsenkirchen Lehrhovebruch/Recklinghauser/Alfred-Zingler/Kirchhellen"),("2027-01-04","Gelsenkirchen Mentzel/Ewald/Weber/Hochkamp/Neuhüller/Gecksheide")]),
 ("marl","Stadt Marl","https://marl.de/rathaus-service/aktuelles/news-detailansicht/geschwindigkeitsmessungen-in-marl-zum-jahresende",
  [-1005861079065,NRW],
  "📷 Geschwindigkeitsmessungen Stadt Marl – 28.–30.12.2026\nMo 28.12.: Bachstr., Martin-Luther-Str., Triftstr., Lippramsdorfer Str., Nonnenbusch\nDi 29.12.: Schillerstr., Hervester Str., Lipper Weg, Halterner Str., Bahnhofstr.\nMi 30.12.: In den Kämpen, Falkenstr., Ringerottstr., Hülsbergstr., Buerer Str.\nPlanung kann sich kurzfristig ändern, weitere Kontrollen im Stadtgebiet möglich.\nQuelle: Stadt Marl https://marl.de/rathaus-service/aktuelles/news-detailansicht/geschwindigkeitsmessungen-in-marl-zum-jahresende\n#Marl #Blitzer #NRW",
  [("2026-12-28","Marl Bach/Martin-Luther/Trift/Lippramsdorfer/Nonnenbusch"),("2026-12-29","Marl Schiller/Hervester/Lipper Weg/Halterner/Bahnhof"),("2026-12-30","Marl In den Kämpen/Falken/Ringerott/Hülsberg/Buerer")]),
 ("hochsauerland","Hochsauerlandkreis","https://www.hochsauerlandkreis.de/aktuelle-themen/details/blitzerstandorte-28-bis-30-dezember",
  [-1005933602709,NRW],
  "📷 Blitzerstandorte Hochsauerlandkreis – 28.–30.12.2026\nMo 28.12.: Sundern-Reigern B229; Arnsberg-Neheim B7\nDi 29.12.: Arnsberg, Im Seufzertal; Winterberg-Siedlinghausen L740\nMi 30.12.: Meschede-Berge, Oberberger Straße; Brilon B251\nPlanung kann sich kurzfristig ändern, weitere Messungen möglich.\nQuelle: Hochsauerlandkreis https://www.hochsauerlandkreis.de/aktuelle-themen/details/blitzerstandorte-28-bis-30-dezember\n#Hochsauerland #Arnsberg #Sundern #Winterberg #Meschede #Brilon #Blitzer #NRW",
  [("2026-12-28","Hochsauerland Sundern-Reigern B229/Arnsberg-Neheim B7"),("2026-12-29","Hochsauerland Arnsberg Im Seufzertal/Winterberg-Siedlinghausen L740"),("2026-12-30","Hochsauerland Meschede-Berge Oberberger/Brilon B251")]),
 ("verden","Landkreis Verden","https://www.landkreis-verden.de/downloads/datei/NjJjYmU3MmU4NWU0YmQ5MUxHVUo4NVExMll6UUNUemhWVnRzcFhQdCtFeitCVldpRzZmMkRHUll1NWp6TGdYYTlYaFJGYnQvNFFEV0FKRnM4WFBKV3ZGaXg2ejJwb21WM3NpSk5jdFVoTU5HMGdGanl1ZWNhSGlVYzMvSWNpaStJU3ZsanVMTE5MUEIzdVND",
  [-1005724629415,NDS],
  "📷 Geschwindigkeitsmessungen Landkreis Verden – 53. KW, 28.–30.12.2026\nMo 28.12.: Stadt Achim, Flecken Langwedel\nDi 29.12.: Stadt Verden, Flecken Ottersberg\nMi 30.12.: Gemeinde Dörverden, Gemeinde Kirchlinteln\nPlanung kann sich kurzfristig ändern.\nQuelle: Landkreis Verden https://www.landkreis-verden.de/downloads/datei/NjJjYmU3MmU4NWU0YmQ5MUxHVUo4NVExMll6UUNUemhWVnRzcFhQdCtFeitCVldpRzZmMkRHUll1NWp6TGdYYTlYaFJGYnQvNFFEV0FKRnM4WFBKV3ZGaXg2ejJwb21WM3NpSk5jdFVoTU5HMGdGanl1ZWNhSGlVYzMvSWNpaStJU3ZsanVMTE5MUEIzdVND\n#Verden #Achim #Langwedel #Ottersberg #Blitzer #Niedersachsen",
  [("2026-12-28","LK Verden Achim/Langwedel"),("2026-12-29","LK Verden Verden/Ottersberg"),("2026-12-30","LK Verden Dörverden/Kirchlinteln")]),
 ("hagen","Stadt Hagen","https://www.hagen.de/hagen-aktuell/aktuelle-meldungen/geschwindigkeitsueberwachungen-im-hagener-stadtgebiet-54144.html",
  [-1001357453124,NRW],
  "📷 Geschwindigkeitsüberwachungen Stadt Hagen – 02.–16.01.2027\nSa 02.01.: Auf dem Lölfert, Stadionstraße\nMo 04.01.: Cunostraße, Am Berge\nDi 05.01.: Im Kley, Haldener Straße\nMi 06.01.: Wilhelmstraße, Friedensstraße\nDo 07.01.: Berliner Allee, Bolohstraße\nFr 08.01.: Haßleyer Straße, Klippchen\nSa 09.01.: Alemannenweg, Feithstraße\nMo 11.01.: Am Karweg, Franzstraße\nDi 12.01.: Birkenstraße, Gabelsbergerstraße\nMi 13.01.: Jägerstraße, Kapellenstraße\nDo 14.01.: Schlesierstraße, Nöhstraße\nFr 15.01.: Heubingstraße, In der Welle\nSa 16.01.: Overbergstraße, Harkortstraße\nPlanung kann sich kurzfristig ändern, weitere Kontrollen im Stadtgebiet möglich.\nQuelle: Stadt Hagen https://www.hagen.de/hagen-aktuell/aktuelle-meldungen/geschwindigkeitsueberwachungen-im-hagener-stadtgebiet-54144.html\n#Hagen #Blitzer #NRW",
  [("2027-01-02","Hagen Auf dem Lölfert/Stadionstraße"),("2027-01-04","Hagen Cunostraße/Am Berge"),("2027-01-05","Hagen Im Kley/Haldener Straße"),("2027-01-06","Hagen Wilhelmstraße/Friedensstraße"),("2027-01-07","Hagen Berliner Allee/Bolohstraße"),("2027-01-08","Hagen Haßleyer Straße/Klippchen"),("2027-01-09","Hagen Alemannenweg/Feithstraße"),("2027-01-11","Hagen Am Karweg/Franzstraße"),("2027-01-12","Hagen Birkenstraße/Gabelsbergerstraße"),("2027-01-13","Hagen Jägerstraße/Kapellenstraße"),("2027-01-14","Hagen Schlesierstraße/Nöhstraße"),("2027-01-15","Hagen Heubingstraße/In der Welle"),("2027-01-16","Hagen Overbergstraße/Harkortstraße")]),
 ("moenchengladbach","Stadt Mönchengladbach","https://www.presse-service.de/data.aspx/static/1235023.html",
  [-1005618778061,NRW],
  "📷 Geschwindigkeitskontrollen Stadt Mönchengladbach – Januar 2027 (Stadtteile)\nSa 02.01.: Lürrip / Uedding / Rheydt-Innenstadt / Rheindahlen / Wickrath\nMo 04.01.: Windberg/Eicken/Neuwerk/Bettrath / Odenkirchen / Rheydt-Innenstadt\nDi 05.01.: Lürrip / Uedding / Rheindahlen / Wickrath / MG-Innenstadt\nMi 06.01.: Giesenkirchen / Hardt / Venn / Rheydt-Innenstadt\nDo 07.01.: Odenkirchen / Windberg/Eicken/Neuwerk/Bettrath / MG-Innenstadt\nFr 08.01.: Rheindahlen / Wickrath / Lürrip / Uedding / Rheydt-Innenstadt\nSa 09.01.: Hardt / Venn / Giesenkirchen / MG-Innenstadt\nMo 11.01.: MG-Innenstadt / Lürrip / Uedding / Rheindahlen / Wickrath\nDi 12.01.: Rheydt-Innenstadt / Giesenkirchen / Hardt / Venn\nMi 13.01.: MG-Innenstadt / Odenkirchen / Windberg/Eicken/Neuwerk/Bettrath\nDo 14.01.: Rheydt-Innenstadt / Rheindahlen / Wickrath / Lürrip / Uedding\nFr 15.01.: MG-Innenstadt / Hardt / Venn / Giesenkirchen\nSa 16.01.: Rheydt-Innenstadt / Windberg/Eicken/Neuwerk/Bettrath / Odenkirchen\nMo 18.01.: Hardt / Venn / Rheydt-Innenstadt / Giesenkirchen\nDi 19.01.: Windberg/Eicken/Neuwerk/Bettrath / MG-Innenstadt / Odenkirchen\nMi 20.01.: Lürrip / Uedding / Rheydt-Innenstadt / Rheindahlen / Wickrath\nDo 21.01.: Giesenkirchen / MG-Innenstadt / Hardt / Venn\nFr 22.01.: Odenkirchen / Rheydt-Innenstadt / Windberg/Eicken/Neuwerk/Bettrath\nSa 23.01.: Rheindahlen / Wickrath / MG-Innenstadt / Lürrip / Uedding\nMo 25.01.: Odenkirchen / Windberg/Eicken/Neuwerk/Bettrath / MG-Innenstadt\nDi 26.01.: Rheindahlen / Wickrath / Lürrip / Uedding / Rheydt-Innenstadt\nMi 27.01.: Hardt / Venn / Giesenkirchen / MG-Innenstadt\nDo 28.01.: Windberg/Eicken/Neuwerk/Bettrath / Odenkirchen / Rheydt-Innenstadt\nFr 29.01.: Lürrip / Uedding / Rheindahlen / Wickrath / MG-Innenstadt\nSa 30.01.: Giesenkirchen / Hardt / Venn / Rheydt-Innenstadt\nPlanung kann sich kurzfristig ändern, weitere Kontrollen im Stadtgebiet möglich.\nQuelle: Stadt Mönchengladbach https://www.presse-service.de/data.aspx/static/1235023.html\n#Mönchengladbach #Rheydt #Blitzer #NRW",
  [("2027-01-02","Mönchengladbach Lürrip/Uedding/Rheydt/Rheindahlen/Wickrath"),("2027-01-04","Mönchengladbach Windberg-Eicken-Neuwerk-Bettrath/Odenkirchen/Rheydt"),("2027-01-05","Mönchengladbach Lürrip/Uedding/Rheindahlen/Wickrath/Innenstadt"),("2027-01-06","Mönchengladbach Giesenkirchen/Hardt/Venn/Rheydt"),("2027-01-07","Mönchengladbach Odenkirchen/Windberg-Eicken-Neuwerk-Bettrath/Innenstadt"),("2027-01-08","Mönchengladbach Rheindahlen/Wickrath/Lürrip/Uedding/Rheydt"),("2027-01-09","Mönchengladbach Hardt/Venn/Giesenkirchen/Innenstadt"),("2027-01-11","Mönchengladbach Innenstadt/Lürrip/Uedding/Rheindahlen/Wickrath"),("2027-01-12","Mönchengladbach Rheydt/Giesenkirchen/Hardt/Venn"),("2027-01-13","Mönchengladbach Innenstadt/Odenkirchen/Windberg-Eicken-Neuwerk-Bettrath"),("2027-01-14","Mönchengladbach Rheydt/Rheindahlen/Wickrath/Lürrip/Uedding"),("2027-01-15","Mönchengladbach Innenstadt/Hardt/Venn/Giesenkirchen"),("2027-01-16","Mönchengladbach Rheydt/Windberg-Eicken-Neuwerk-Bettrath/Odenkirchen"),("2027-01-18","Mönchengladbach Hardt/Venn/Rheydt/Giesenkirchen"),("2027-01-19","Mönchengladbach Windberg-Eicken-Neuwerk-Bettrath/Innenstadt/Odenkirchen"),("2027-01-20","Mönchengladbach Lürrip/Uedding/Rheydt/Rheindahlen/Wickrath"),("2027-01-21","Mönchengladbach Giesenkirchen/Innenstadt/Hardt/Venn"),("2027-01-22","Mönchengladbach Odenkirchen/Rheydt/Windberg-Eicken-Neuwerk-Bettrath"),("2027-01-23","Mönchengladbach Rheindahlen/Wickrath/Innenstadt/Lürrip/Uedding"),("2027-01-25","Mönchengladbach Odenkirchen/Windberg-Eicken-Neuwerk-Bettrath/Innenstadt"),("2027-01-26","Mönchengladbach Rheindahlen/Wickrath/Lürrip/Uedding/Rheydt"),("2027-01-27","Mönchengladbach Hardt/Venn/Giesenkirchen/Innenstadt"),("2027-01-28","Mönchengladbach Windberg-Eicken-Neuwerk-Bettrath/Odenkirchen/Rheydt"),("2027-01-29","Mönchengladbach Lürrip/Uedding/Rheindahlen/Wickrath/Innenstadt"),("2027-01-30","Mönchengladbach Giesenkirchen/Hardt/Venn/Rheydt")]),
]
only=sys.argv[1] if len(sys.argv)>1 else None
results=json.load(open(RESULT)) if os.path.exists(RESULT) else []
done={(r["slug"],r["chat_id"]) for r in results if r.get("message_id")}
for slug,beh,url,targets,text,days in SRC:
    if only and slug!=only: continue
    for chat in targets:
        if (slug,chat) in done:
            print("skip done",slug,chat); continue
        r=subprocess.run(["python3",TP,"send-message","--chat-id",str(chat),"--text",text],capture_output=True,text=True)
        out=(r.stdout+r.stderr).strip()
        m=re.search(r'"message_id"\s*:\s*(\d+)',out) or re.search(r'message_id[=:\s]+(\d+)',out)
        mid=int(m.group(1)) if m else None
        print(slug,chat,r.returncode,"mid",mid,out[:300],flush=True)
        results=[x for x in results if not (x["slug"]==slug and x["chat_id"]==chat)]
        results.append({"slug":slug,"behoerde":beh,"source_url":url,"chat_id":chat,"rc":r.returncode,"message_id":mid,"out":out[:800],"text":text})
        json.dump(results,open(RESULT,"w"),ensure_ascii=False,indent=1)
print("success",sum(1 for r in results if r.get("message_id")),"/",sum(len(s[3]) for s in SRC))
# seen entries (only when all overviews done or partial noted)
seenp=BASE+"polizei-ankuendigungen.json"
seen=json.load(open(seenp))
keys={(e.get("date"),e.get("ort"),e.get("source_url")) for e in seen["entries"]}
msgmap={}
for r in results:
    if r.get("message_id"): msgmap.setdefault(r["slug"],[]).append(f'{r["chat_id"]} msg {r["message_id"]}')
added=0
for slug,beh,url,targets,text,days in SRC:
    for date,ort in days:
        if (date,ort,url) in keys:
            for e in seen["entries"]:
                if (e.get("date"),e.get("ort"),e.get("source_url"))==(date,ort,url) and msgmap.get(slug):
                    e["wochenuebersicht"]="gepostet 2026-12-25: "+", ".join(msgmap[slug])
            continue
        seen["entries"].append({"date":date,"ort":ort,"praesidium":beh,"source_url":url,
          "job_id":f"uffbasse-presse-kw53-{date}","status":"geplant",
          "wochenuebersicht":"gepostet 2026-12-25: "+", ".join(msgmap.get(slug,[]))})
        added+=1
seen["updated"]=datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=1))).isoformat()
json.dump(seen,open(seenp,"w"),ensure_ascii=False,indent=1)
print("seen added",added,"total",len(seen["entries"]))
