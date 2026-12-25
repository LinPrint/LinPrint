# LinPrint 2.1.5 – Drucker suchen in eigenem Fenster

## Neu
- **[beide]** **Drucker suchen** öffnet ein eigenes Fenster im Stil des Installers, mit Balken und aktuellem Schritt. Gefundene Drucker erscheinen sofort, die Suche lässt sich abbrechen.
- **[beide]** **Mehrere Drucker auf einmal hinzufügen:** neue Zebra sind schon markiert, den Namen kann man direkt anpassen. Am Schluss Standarddrucker wählen und Testetikett drucken.
- **[beide]** Kein Drucker gefunden: Hilfe, IP-Adresse prüfen und „Manuell hinzufügen“ direkt im Fenster.
- **[Windows]** **Zugangsdaten** in einem eigenen Fenster, jeder Wert mit „Kopieren“, dazu „Weboberfläche öffnen“.
- **[Windows]** **Hinweis auf eine neue .msi**, wenn die Hilfsprogramme älter sind als LinPrint.

## Behoben
- **[beide]** Nach dem Ändern des Passworts in der Weboberfläche werden die ersten Zugangsdaten gelöscht. Unter Windows sofort, am Raspberry Pi beim nächsten Befehl mit `sudo linprint …`.
- **[Linux]** `linprint doctor` stürzte ab, wenn `avahi-utils` nicht installiert ist.
- **[Windows]** Im Kanal „Stabil“ kam die Meldung „Das Release enthält keine linprint.py“. Jetzt steht dort, dass es Windows-Versionen vorerst im Kanal „Test“ gibt, mit Knopf zum Wechseln. Neue Installationen stehen schon auf „Test“.
- **[Windows]** Ein Downgrade unter die Version der .msi wurde beim nächsten Start rückgängig gemacht.
- **[Windows]** Texte nennen Windows statt „CUPS“, Befehle stehen ohne „sudo“.

## Installation unter Windows
- **[Windows]** `LinPrint-2.1.5-x64.msi` über die vorhandene Version installieren, Einstellungen bleiben erhalten. Das Update in der Weboberfläche (Kanal „Test“) geht auch; das neue Zugangsdaten-Fenster und die Downgrade-Korrektur kommen aber nur mit der .msi.
- **[Windows]** Noch eine Vorschau und nicht signiert. SmartScreen: „Weitere Informationen“ → „Trotzdem ausführen“.
