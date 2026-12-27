#!/usr/bin/env python3
"""Foto-Sichtung per Bot-DM: fehlende Angaben erfragen (Klaus, 27.12.2026).

Schickt ein User ein Foto ohne Ort/Richtung, fragt der Bot freundlich nach.
Antwortet der User, wird die Sichtung mit Foto verteilt (Kennzeichen
verpixelt, ausser Anhaenger)."""
FRAGE = ("📸 Danke für dein Foto! Damit wir es richtig verteilen können: "
         "Wo genau ist das (Ort + Straße) und in welche Richtung? "
         "Blitzer oder Polizeikontrolle? 🙏")
if __name__ == "__main__":
    print(FRAGE)
