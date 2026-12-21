# LinPrint – Datenschutz (Schweiz DSG / EU DSGVO)

Stand: LinPrint 2.0.11. Dieses Dokument beschreibt, welche Daten LinPrint verarbeitet, wo sie liegen,
wie lange sie bleiben und was das Gerät verlässt. Es ersetzt keine rechtliche Beurteilung; es ist die
technische Grundlage für das Verzeichnis der Bearbeitungstätigkeiten der Praxis bzw. des IT-Dienstleisters.

## Kurzfassung

- LinPrint läuft **lokal im Praxisnetz** (Raspberry Pi oder Linux-Server). Es gibt **keine Cloud, kein
  Konto beim Hersteller, keine Telemetrie** und kein Fernwartungs-Programm in LinPrint.
- **Druckinhalte** (die Etiketten mit Patientendaten) werden **nie auf den Datenträger geschrieben** und
  nach spätestens 5 Minuten (Warteschlange, standardmässig aus) bzw. 10 Minuten („Erneut drucken“) aus dem Arbeitsspeicher
  gelöscht. Ein Neustart löscht sie sofort.
- Gespeichert werden nur **Metadaten** (Zeit, Drucker, Arbeitsplatz-PC, Ergebnis), die **Einstellungen**
  und die **Praxis-Stammdaten**, die der Administrator selbst einträgt.
- Nach aussen geht nur, was ausdrücklich eingerichtet ist: die Update-Prüfung bei GitHub (nur
  Versionsnummer, abschaltbar) und – falls eingerichtet – Störungsmeldungen per E-Mail oder Webhook.

## Rollen

| Rolle | Wer |
|---|---|
| Verantwortlicher | die Arztpraxis |
| Auftragsbearbeiter (falls zutreffend) | der IT-Dienstleister, der das Gerät betreut |
| Hersteller von LinPrint | erhält **keine** Daten; kein Zugriff auf das Gerät |

## Welche Daten, wo, wie lange

| Daten | Inhalt | Ort | Aufbewahrung |
|---|---|---|---|
| Druckaufträge (Inhalt) | PDF/SVG/ZPL, kann Patientendaten enthalten | nur Arbeitsspeicher; beim Umwandeln ein privater, sofort gelöschter Temp-Ordner | Warteschlange max. `queue.max_age_minutes` (5 Min., standardmässig ausgeschaltet), „Erneut drucken“ max. `jobs.reprint_minutes` (10 Min., 0 = aus), Neustart löscht alles |
| Auftragsliste | Zeit, Format, Seiten/Kopien, Drucker, IP und Name des PCs, Ergebnis – **kein Inhalt** | Arbeitsspeicher (letzte 200) und Audit-Log | siehe Audit-Log |
| Audit-Log | Druckaufträge (Metadaten wie oben) und Admin-Änderungen (wer, was, wann) – keine Passwörter, keine Inhalte | `/opt/linprint/audit.db` | 365 Tage |
| Statistik | Anzahl Etiketten pro Tag, Drucker und PC (IP, Name, Browser-Typ) | `/opt/linprint/stats.json` | Tage 800, pro PC 400 Tage, Stunden 90 Tage; ab 2.0.10 jederzeit zurücksetzbar (Statistik → Zurücksetzen) und als CSV exportierbar |
| Programm-Log | Start/Stopp, Fehler, Logins (Benutzer, IP), Metadaten der Aufträge – keine Inhalte | `/opt/linprint/logs/` bzw. bei „SD-Karte schonen“ nur im Arbeitsspeicher | `logging.retention_days` (7 Tage) |
| Mitschnitt-Modus | Aufbau der Anfragen der Praxissoftware; Druckdaten nur als Grösse/Typ, ZPL-Text maskiert | Programm-Log | nur wenn eingeschaltet, endet automatisch (Standard 60 Min.) |
| Arbeitsplätze | Name, IP/Netz/Hostname, zugeordneter Drucker | `config/stations.json` | bis gelöscht |
| PC-Liste (ab 2.0.2) | pro druckendem PC: vergebener Name, Rechnername, IP (und vorherige), MAC-Adresse, Browser-Typ, Anzahl Drucke, Zertifikat-Vertrauen, zuletzt gesehen – **keine Inhalte, keine Benutzer** | `config/pcs.json` | bis gelöscht (max. 500 Einträge); abschaltbar: `features.pc_capture` |
| Debugging-Notizen (nur im Debugging-Modus) | was beim Testen auffällt, mit Zeit und Benutzer – Eingabefeld weist darauf hin, **keine Patientendaten** zu notieren | `config/debug-notes.json` | bis gelöscht |
| Zebra-Zähler (ab 2.0.10 auch im Statistik-Export) | gedruckte Länge, Etiketten und Druckkopf-Laufleistung **laut Drucker** – keine Inhalte | Arbeitsspeicher, Export auf Wunsch | bis zum Neustart |
| Update-Verlauf, Sicherungen vor Updates | Versionen „von → nach“, Zeit, Benutzer; Sicherung = Einstellungen + Programm (ohne Druckinhalte) | `update-history.json`, `backups/` | 30 Einträge bzw. die letzten 3 Sicherungen |
| Zertifizierungsstelle (ab 2.0.2, optional) | privater Schlüssel der eigenen CA, gilt nur für die Adressen des Geräts (Name Constraints) | `config/https/ca.key` | bis zurückgestellt |
| Praxis-Stammdaten | Praxisname, Adresse, Telefon, E-Mail, Ansprechperson, Kunden-/Vertragsnummer, GLPI-Entität/Standort; Ärztinnen/Ärzte mit Fachrichtung, ZSR, GLN, Einsender-Nummer | `config/praxis.json`, Name in `linprint.ini` | bis gelöscht; nur der Name erscheint auf der Statusseite |
| Admin-Konto | Benutzername, Passwort als gesalzener Hash (PBKDF2) | `linprint.ini` | bis geändert |
| HTTPS-Schlüssel | privater Schlüssel des Geräts | `config/https/` | bis erneuert |
| Sicherung | alle obigen Dateien (ohne Druckinhalte), optional mit Passwort verschlüsselt | wo der Admin sie speichert | in der Verantwortung der Praxis |

Die Statusseite ohne Login zeigt nur Praxisname, Druckername und Zustand – keine Inhalte, IP-Adressen
oder Einstellungen. Sie lässt sich abschalten (`general.status_page = false`).

## Was das Gerät verlässt

| Verbindung | Wann | Inhalt | Abschalten |
|---|---|---|---|
| GitHub (`api.github.com`, Downloads) | alle 12 Stunden und bei „Update“ | Abfrage der neuesten Versionsnummer; es werden keine Daten über die Praxis gesendet | `sudo linprint config set update.check false` oder `update.repo ''` |
| E-Mail (SMTP) / Webhook | nur wenn eingerichtet, bei Dauerstörung oder Neustart | Gerätename, Druckername, Art der Störung – keine Inhalte | Felder leer lassen |
| Support-Ticket (E-Mail) | nur wenn ein Supporter es im Adminbereich sendet | Text des Supporters, Praxis-Stammdaten, optional Geräte-Infos, Diagnose, letzte Druckfehler (Zeit, Drucker, Fehler) – **keine Druckinhalte** | nicht verwenden |
| Überwachung (NinjaOne, Action1, Checkmk, Uptime Kuma) | nur wenn der jeweilige Schalter an ist (Standard aus) | Zustand (OK/Warnung/Kritisch), Anzahl Drucker, Störungen, Warteschlange, Etiketten heute – keine Inhalte, keine Namen von Patienten oder PCs | Schalter unter „Funktionen“ bzw. `linprint feature rmm_… off` |
| Uptime-Kuma-Push | nur wenn eine Push-URL eingetragen ist | „up/down“ und Kurztext wie oben | Push-URL leer lassen |
| Drucker | beim Drucken | Druckdaten an den Zebra/CUPS-Drucker im Praxisnetz | – |

LinPrint sendet nichts an den Hersteller und enthält keinen Überwachungs-Agenten. Die PC-Erkennung (MAC, Rechnername) findet nur im Praxisnetz statt. Eine Überwachung
durch den IT-Dienstleister (z.B. NinjaOne) ist ein eigenes Programm mit eigener Datenschutzbeurteilung;
LinPrint stellt dafür nur lokale Befehle bereit (`linprint status --check`, `--json`).

## Verhältnis zu Befundportalen und Praxissoftware

LinPrint ist ein eigenständiges Programm im Praxisnetz und **kein Teil** eines Befundportals oder einer Praxissoftware.
Die Druckdaten gehen direkt vom Browser des Arbeitsplatzes an LinPrint und von dort an den Drucker – ohne Umweg über
Dritte. LinPrint fällt deshalb nicht unter die Auftragsbearbeitung eines Portal-Anbieters.

Greift ein **IT-Dienstleister** per Fernwartung oder RMM (z. B. NinjaOne) auf das Gerät zu, ist er Auftragsbearbeiter der
Praxis. Dafür braucht es einen Vertrag zur Auftragsbearbeitung zwischen Praxis und IT-Dienstleister. Mitarbeitende des
IT-Dienstleisters sind als Hilfspersonen an das Berufsgeheimnis gebunden (Art. 321 StGB).

Diagnose-Export, Support-Tickets, „Infos kopieren“, Überwachung (RMM) und Debugging-Berichte enthalten **nie Druckinhalte**,
sondern nur Zustände, Zähler und Metadaten.

## Schutzmassnahmen

- Dienst unter eigenem Benutzer `linprint` ohne Root-Rechte, systemd-Härtung
  (`ProtectSystem`, `ProtectHome`, `PrivateTmp`, `NoNewPrivileges`); Installationsordner nur für root
  und den Dienst lesbar.
- HTTPS mit eigenem Zertifikat; Weboberfläche mit Login, Schutz gegen CSRF, Sperre nach Fehlversuchen,
  automatische Abmeldung nach 15 Minuten ohne Bedienung.
- Druck-API auf bestimmte PCs/Netze beschränkbar (`security.api_allow`), optional mit API-Token.
- Weboberfläche ganz abschaltbar (`sudo linprint web off`), dann gibt es keinen Admin-Login im Netz.
- Betrieb nur im internen Praxisnetz, nie direkt aus dem Internet erreichbar.
- Ab 2.0.2: gehärteter Modus und Sicherheitscheck; jede Änderung in der Weboberfläche mit Bestätigung und im Audit-Log;
  Web-Konsole nur mit LinPrint-Befehlen und erneuter Passworteingabe; Hilfsprogramme mit root-Rechten (CUPS-Installation,
  IP-Änderung, Boot-Partition) liegen root-eigen ausserhalb von `/opt/linprint` und führen nur feste, geprüfte Aktionen aus.

## Rechte der betroffenen Personen

- **Patientinnen und Patienten:** LinPrint speichert keine Patientendaten dauerhaft; es gibt daher
  nichts auszukunften oder zu löschen. Die Etiketten selbst sind Teil der Praxisdokumentation.
- **Praxispersonal/Ärzte:** Stammdaten lassen sich in der Rubrik „Praxis“ bzw. mit
  `sudo linprint praxis …` jederzeit ändern oder löschen. Audit- und Programm-Log enthalten
  Benutzernamen und IP-Adressen der PCs; sie werden nach Ablauf der Fristen automatisch gelöscht.
- **Vollständig löschen:** `sudo apt purge linprint` bzw. `sudo linprint uninstall --purge` entfernt
  alle Daten vom Gerät. Bei einem Gerätewechsel vorher eine Sicherung erstellen, danach den Datenträger
  löschen.

## Neu in 2.1.0

- Druckinhalte werden für die Umwandlung (PDF/SVG/Bild → Zebra) nur im Arbeitsspeicher (`/dev/shm`) abgelegt und sofort gelöscht.
- CUPS (Büro-/Dokumentdrucker) bewahrt gedruckte Dokumente standardmässig einen Tag auf. Die Diagnose warnt davor,
  `sudo linprint repair` schaltet es ab (`PreserveJobFiles No`). Der CUPS-Auftragsname ist immer neutral.
- „Nochmals drucken“: Inhalte werden pünktlich nach der eingestellten Zeit aus dem Arbeitsspeicher gelöscht.
- Gelernte Rollenformate enthalten nur Masse (z. B. 57 × 44 mm), keine Inhalte.
- Meldungen zum Befundportal nennen nur Feldnamen und Fehlertexte, nie Inhalte.
