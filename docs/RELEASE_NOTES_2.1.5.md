# LinPrint 2.1.5 – Drucker suchen in eigenem Fenster

## Neu
- **[beide]** **Drucker suchen** öffnet ein eigenes Fenster im Stil des Installers, mit Balken und aktuellem Schritt. Gefundene Drucker erscheinen sofort, die Suche lässt sich abbrechen.
- **[beide]** **Mehrere Drucker auf einmal hinzufügen:** neue Zebra sind schon markiert, den Namen kann man direkt anpassen. Am Schluss Standarddrucker wählen und Testetikett drucken.
- **[beide]** Kein Drucker gefunden: Hilfe, IP-Adresse prüfen und „Manuell hinzufügen“ direkt im Fenster.
- **[Windows]** **Büro-Drucker selbst auswählen:** LinPrint übernimmt nicht mehr alle Drucker, die in Windows eingetragen sind. Im Suchfenster markieren, welche LinPrint benutzen soll. Virtuelle Drucker (PDF24, PDF-XChange, Fax, OneNote …) erscheinen nicht, nicht verbundene sind gekennzeichnet. „Entfernen“ nimmt den Drucker nur aus LinPrint. **Nach dem Update ist die Liste leer**, ausser für bereits als Standard oder bei einem Arbeitsplatz eingetragene Dokumentdrucker.
- **[Windows]** **Zebra mit ZDesigner-Treiber** stehen bei den Etikettendruckern, auch wenn der Treiber auf `LPT1:` statt USB eingestellt ist (mit Hinweis).
- **[Windows]** **Zugangsdaten** in einem eigenen Fenster, jeder Wert mit „Kopieren“, dazu „Weboberfläche öffnen“.
- **[Windows]** **Hinweis auf eine neue .msi**, wenn die Hilfsprogramme älter sind als LinPrint.

## Behoben
- **[Windows]** **Weboberfläche nicht erreichbar auf frischen Windows-Servern:** Die Laufzeit-Bibliothek `vcruntime140.dll` fehlte. Dadurch entstand kein HTTPS-Zertifikat, und SVG-Etiketten liessen sich nicht umwandeln. Sie ist jetzt dabei.
- **[beide]** Ist HTTPS nicht verfügbar, leitet LinPrint nicht mehr auf den geschlossenen Port weiter, die Weboberfläche bleibt über HTTP erreichbar.
- **[beide]** Nach dem Ändern des Passworts in der Weboberfläche werden die ersten Zugangsdaten gelöscht. Unter Windows sofort, am Raspberry Pi beim nächsten Befehl mit `sudo linprint …`.
- **[Linux]** `linprint doctor` stürzte ab, wenn `avahi-utils` nicht installiert ist.
- **[Windows]** Im Kanal „Stabil“ kam die Meldung „Das Release enthält keine linprint.py“. Jetzt steht dort, dass es Windows-Versionen vorerst im Kanal „Test“ gibt, mit Knopf zum Wechseln. Neue Installationen stehen schon auf „Test“.
- **[Windows]** Ein Downgrade unter die Version der .msi wurde beim nächsten Start rückgängig gemacht.
- **[Windows]** Texte nennen Windows statt „CUPS“, Befehle stehen ohne „sudo“.

## Installation unter Windows
- **[Windows]** `LinPrint-2.1.5-x64.msi` über die vorhandene Version installieren, Einstellungen bleiben erhalten. Das Update in der Weboberfläche (Kanal „Test“) geht auch; das neue Zugangsdaten-Fenster und die Downgrade-Korrektur kommen aber nur mit der .msi.
- **[Windows]** Noch eine Vorschau und nicht signiert. SmartScreen: „Weitere Informationen“ → „Trotzdem ausführen“.
