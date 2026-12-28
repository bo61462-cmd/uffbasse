#!/usr/bin/env python3
"""Morgen-Info-Post 06:05 (Betreiber-Wunsch 25.12.2026).

Nur Template/Footer-Rendering, kein Posten. Der Cron-Job
uffbasse-morgen-info-0605 sammelt die frischen regionalen Meldungen
aus den Monitor-Quellen und postet je Ziel einen kompakten Info-Post.
"""
import argparse

FOOTER = (
    "📲 Was Uffbasse für dich kann: Sichtungen melden & Alarmierung, regionale Gruppen, Bahn/ÖPNV/SEV, Autobahn-Lage.\n"
    "📲 Alarmierung & Sichtung melden:\n"
    "• Sichtung per DM an @Uffbasse_bot (Foto mit Rückfrage, wenn Ort/Art fehlt)\n"
    "• 🤖 Bot-Funktionen: /standort oder GPS-Standort schicken = akute Meldungen im 10-km-Umkreis · /letzte60 = letzte 60 Minuten · /strecke = Strecken-Abo (auch mit Zeitfenster) · /bahn = Bahn-Abo · /korrektur = Meldung korrigieren\n"
    "• ✅ Steht noch / ❌ Ist weg – bitte an der Meldung drücken, hilft allen.\n"
    "• Hauptgruppe: bit.ly/uffbasse\n"
    "• Autobahn-Gruppe: kutt.it/BundesBlitzer\n"
    "{regional}"
    "• Instagram: @uffbasse.069\n"
    "• Wiki mit allen Gruppen & Funktionen: https://github.com/bo61462-cmd/uffbasse/wiki"
)


def footer(regional_link: str = "") -> str:
    regional = f"• Diese Region: {regional_link}\n" if regional_link else ""
    return FOOTER.format(regional=regional)


def render(region: str, datum: str, blitzer=None, verkehr=None,
           oepnv=None, wetter=None, regional_link: str = "", tunnel_pass=None) -> str:
    def block(titel, zeilen):
        if not zeilen:
            return []
        return [titel] + [f"• {z}" for z in zeilen]

    teile = [f"☀️ Morgen-Info {region} – {datum}"]
    teile += block("📷/👮 Blitzer & Kontrollen:", blitzer)
    teile += block("⚠️/🚧 Verkehr:", verkehr)
    teile += block("🚆/🚌 ÖPNV & Bahn:", oepnv)
    teile += block("🌦️ Wetter:", wetter)
    # Klaus 28.12.2026 20:24: CH/AT/IT/Europa Morgen-Info on top:
    # Tunnelstrecken + Paesse offen/geschlossen + Schneekettenpflicht,
    # nur offiziell (ASTRA/TCS, ASFINAG/OeAMTC, ANAS/Autostrade), mit Stand.
    teile += block("🏔️ Tunnel & Pässe (offen/geschlossen, Schneekettenpflicht):", tunnel_pass)
    if not any([blitzer, verkehr, oepnv, wetter, tunnel_pass]):
        teile.append("Aktuell keine besonderen Meldungen für heute.")
    teile.append(footer(regional_link))
    return "\n".join(teile)


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--dry-run", action="store_true",
                   help="Beispiel-Post ausgeben, nichts posten")
    args = p.parse_args()
    if args.dry_run:
        print(render("Beispielregion", "25.12.2026",
                     wetter=["Keine DWD-Warnung (Beispiel)"]))
        print("---")
        print(render("Beispielregion", "25.12.2026"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
