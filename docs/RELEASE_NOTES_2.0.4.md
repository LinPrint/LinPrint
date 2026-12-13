# LinPrint 2.0.4 – Linux

Fehlerbehebungen und Feinschliff aus dem Test von 2.0.3 auf Pi 4 und Pi 5 mit echten Zebra-Druckern.
2.0.3 bleibt als Pre-release bestehen und wird durch 2.0.4 abgelöst.

## Störungen und Meldungen
- **Menü links mit Punkten statt Text:** Ein roter Punkt mit Zahl bedeutet eine Störung (der Druck ist betroffen). Ein gelber Punkt bedeutet, dass etwas zu tun ist, der Druck aber läuft: Aufträge warten, Autostart aus, Update verfügbar, Zertifikat läuft in weniger als 30 Tagen ab. Alle Punkte sind gleich gross. Kein Punkt bedeutet, dass alles in Ordnung ist. Beim Darüberfahren erscheint der Grund.
- **Direkt zum gestörten Drucker:** Ein Klick auf „Drucker“ mit rotem Punkt, auf „Zum Drucker →“ in der Glocke oder auf eine Kachel der Übersicht springt zum Drucker und hebt ihn kurz hervor.
- **Glocke: „Infos löschen“ statt „Alle löschen“.** Aktive Störungen lassen sich nicht mehr wegklicken. Sie verschwinden von selbst, sobald sie behoben sind. Löschen nur mit Bestätigung.
- **Autostart:** Neu „Autostart aus“ (gelb im Kopf; unter Dienst mit „startet nach Neustart nicht“). Ein Klick öffnet die Erklärung mit dem Befehl zum Kopieren (`sudo systemctl enable linprint` bzw. `sudo linprint service install`).

## Vereinfachte Ansicht
- **⋯-Menü pro Drucker** mit „Vorschub (1 Etikett)“ und „Konfigurationsetikett drucken“. Testetikett und Kalibrieren bleiben sichtbar.
- **Drucker entfernen** geht nur noch in der erweiterten Ansicht (der Papierkorb neben den Knöpfen ist weg).
- Nach der Suche steht „Keine weiteren Drucker gefunden“ statt „0 Etikettendrucker gefunden“, wenn schon Drucker eingerichtet sind.

## Drucker
- **Testetikett in der richtigen Grösse:** LinPrint liest Breite und Länge des eingelegten Etiketts aus dem Zebra (SGD) und passt das Testetikett an. Mit Rahmen sowie Grösse in mm und dpi. Kann der Drucker die Grösse nicht liefern, wird wie bisher gedruckt.
- **„Zebra-Status vor jedem Druck prüfen“** ist bei Neuinstallationen aus (wie im Handbuch beschrieben). Bestehende Installationen behalten ihre Einstellung.
- **CUPS ausschalten** zeigt ein rotes Fenster: CUPS bleibt installiert, die Warteschlangen bleiben erhalten, und vorher kann eine Sicherung heruntergeladen werden. Deinstallieren geht bewusst nur in der Shell: `sudo linprint cups off --purge`. Der Standard-Dokumentdrucker wird dabei geleert (wie in der Shell).
- **Übersicht:** einheitliche Beschriftungen („Heute“, „vs. gestern“, „Letzter Druck“, „Fehler heute“). Auf schmalen Kacheln erscheinen die Werte im 2×2-Raster. „keine Weboberfläche“ ist dezent abgesetzt, und der leere Verlauf wird ausgeblendet. **Alle Kacheln sind gleich gross**, in der erweiterten und der vereinfachten Ansicht.

## Web-Konsole
- Beim Öffnen erscheinen der Banner und eine Zeile („LinPrint 2.0.4 · Bereit …“), bei einer Störung zusätzlich eine rote Zeile. Den ganzen Status zeigt `status`. In schmalen Fenstern steht statt des Banners nur „LinPrint“.
- Die Ansicht springt nach jedem Befehl ans Ende, auch bei langen Ausgaben.
- **Sperre nach 5 falschen Passwörtern** (5 Minuten, wie beim Login). Im Log steht „Konsole: Passwort falsch“ statt „Konsole geöffnet – Fehler“.
- Esc leert nur die Eingabezeile.

## Debugging-Notizen
- Einklappbar (nur Titelleiste), vergrösserbar, auf dem Handy als Fenster von unten.
- **Grosses Bearbeitungsfenster** statt des kleinen Browser-Dialogs. Stift und × sind beschriftet.
- **„Alle löschen …“** nach behobenen Fehlern: rotes Fenster, Wort „löschen“ eintippen, mit Hinweis zum vorherigen Export. Per Shell: `linprint notes clear`.
- Kein Doppeleintrag mehr bei Doppelklick.
- Im Debugging-Modus erscheinen das Konsolen- und das Notiz-Symbol auch in der vereinfachten Ansicht.

## Support und Praxis
- **Alle Support-Angaben verweisen auf Ihr IT-Büro.** Info zeigt zuoberst „Betreut von“ mit Telefon, E-Mail und Fernwartung.
- **Neues Feld unter Praxis: „Externer IT-Dienstleister“** (nur zur Info). Per Shell: `sudo linprint praxis set extern "Muster Informatik AG, 044 …"`.
- **Statusseite und Login ohne Support-Balken.**
- **Statusseite → Anzeige:** Alle Schalter stehen zusammen oben (Statusseite ohne Login, Testetikett/Fortsetzen, Hinweis anzeigen, Entwickler anzeigen) und wirken sofort mit Bestätigung. Hinweistext und Support haben eigene Abschnitte.

**Bitte nach dem Update prüfen:** Falls unter Statusseite → Support bisher der externe IT-Dienstleister eingetragen war, diesen Eintrag neu unter Praxis → „Externer IT-Dienstleister“ erfassen und unter Support Ihr IT-Büro eintragen. Automatisch umgestellt wird nichts.

## Bedienung und Texte
- **Geräteunabhängige Texte:** Auf dem Raspberry Pi bleibt es bei „Raspberry Pi neu starten“, „SD-Karte“ und „bootfs“. Auf anderen Geräten (VM, Server) heisst es „Gerät neu starten“, und der Notausgang zeigt nur `sudo linprint web on`.
- **Headless-Fenster:** präziser Hinweis zu SSH bzw. RMM-Agent, mehr Abstand, gut sichtbares Feld für das Bestätigungswort (Enter wirkt erst, wenn das Wort stimmt).
- **Zertifikat:** Knopf „Eigene CA einrichten…“ direkt im gelben Hinweis. „Nur dieser Benutzer, ohne Admin (PowerShell)“ ist klarer beschriftet.
- **Funktionen & RMM:** Die Überwachung (NinjaOne, Action1, Checkmk, Uptime Kuma) steht unter Funktionen auf einer Seite.
- **Kopfzeile:** Knöpfe und Fenster oben rechts sind gleich hoch bzw. gleich breit. Auf dem Handy passt die Kopfzeile auch mit Konsolen- und Debugging-Symbol.
- **Grössere Schrift** für die Hauptbereiche im Menü links.
- **Tastatur in Dialogen:** Esc schliesst, Enter in einem Eingabefeld löst den Hauptknopf aus. Rote Fenster lösen nie per Enter aus. Nach dem Schliessen kehrt der Fokus zurück.

## Update
`sudo apt install -y ./linprint_2.0.4_all.deb` oder in der Weboberfläche unter System → Update (Kanal „Test“). Einstellungen, Drucker und Daten bleiben erhalten. Rollback ist wie gewohnt über System → Update möglich.
