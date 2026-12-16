# LinPrint 2.0.8 – Linux (Test)

Zwei-Faktor-Anmeldung, Speicherplatz-Check vor dem Systemupdate und Copyright-Vermerk (Punkte 80–82).

## Zwei-Faktor-Anmeldung (2FA)
- **Einrichten:** Konto-Menü → *Zwei-Faktor-Anmeldung* → QR-Code mit der Authenticator-App scannen (Microsoft/Google Authenticator, Bitwarden …) → Code bestätigen → 10 **Notfallcodes** (Kopieren, Herunterladen, Drucken; jeder gilt einmal).
- **Anmelden:** nach dem Passwort der 6-stellige Code (oder ein Notfallcode). Optional „Diesem Gerät … Tage vertrauen“.
- **Sicherheit → Zwei-Faktor-Anmeldung:** *2FA Pflicht für Admins* (im gehärteten Modus immer an), „Diesem Gerät vertrauen“ (aus / 7 / 30 Tage), Status des Admin-Kontos. Der Sicherheitscheck warnt, solange 2FA fehlt. Ist 2FA Pflicht und noch nicht eingerichtet, führt die Weboberfläche direkt durch die Einrichtung.
- **Verwalten:** neue Notfallcodes, vertraute Geräte abmelden, ausschalten (nur mit gültigem Code und nicht, wenn Pflicht).
- **Web-Konsole:** Öffnen mit Passwort **und** Code.
- **Schutz:** Codes gelten nur einmal, Sperre nach mehreren Fehlversuchen (pro Konto und IP), alles protokolliert – nie der Code selbst. Der Schlüssel bleibt nur auf dem Gerät (`config/2fa.json`, nur für LinPrint lesbar) und ist nicht in Sicherungen, Diagnosen oder Tickets. Offline, ohne SMS und ohne Zusatzpakete.
- **Shell:** `sudo linprint user 2fa status` · `setup` (QR-Code direkt im Terminal) · `codes` · `reset` (Notfall, Handy verloren) · `sudo linprint config set security.2fa_required true` · `security.2fa_trust_days 0|7|30`. Einrichten und Zurücksetzen nur direkt am Gerät oder per SSH, nicht in der Web-Konsole.

## Wartung: Speicherplatz-Check
- Vor dem Systemupdate wird der freie Platz auf `/` (mind. 500 MB) und `/boot` bzw. `/boot/firmware` (mind. 50 MB) geprüft. Zu wenig: automatisch aufräumen (Paket-Cache, alte Pakete, Journal); reicht es dann nicht → **kein Update, kein Neustart** und eine klare Meldung.
- Der freie Platz steht in der Wartungskarte (gelb unter 1 GB) und bei „Nur nach Updates suchen“ bzw. `linprint maintenance check`.

## Copyright
- Unten im Menü unter der Version, im Konto-Menü, auf Anmelde- und Statusseite: `© 2026 Adrian Meier` (Jahr automatisch). Die Statusseite zeigt den Gerätenamen nicht mehr.

## Update
Nach dem Update einmal `sudo linprint repair` (neues Wartungsskript mit Speicherplatz-Check).
