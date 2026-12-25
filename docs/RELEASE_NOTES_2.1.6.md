# LinPrint 2.1.6 – Mehrere Benutzer und Werkseinstellung

## Neu
- **[beide]** **Mehrere Benutzer mit Rollen**, anfangs ausgeschaltet. Einschalten unter **Funktionen → Mehrere Benutzer**, verwalten unter **Sicherheit → Benutzerkonten**.
  - **Administrator:** alles.
  - **Benutzer:** Druckerstatus und Aufträge sehen, Testetikett, nochmals drucken, neue Rolle übernehmen, kalibrieren, eigenes Passwort und eigene 2FA. Keine Einstellungen, keine Drucker hinzufügen, keine Updates, keine Konsole. Sieht immer die vereinfachte Ansicht.
  - LinPrint erzeugt ein Einmal-Passwort, das bei der ersten Anmeldung geändert werden muss. Konten lassen sich sperren, löschen und zurücksetzen; das gilt sofort.
  - Das bisherige Konto bleibt das Hauptkonto und ist immer Administrator.
- **[beide]** **Werkseinstellung** unter **Sicherung**: setzt LinPrint zurück, mit Passwort und automatischer Sicherung vorher. IP-Adresse, Ports, Hauptkonto, Protokoll und Sicherungen bleiben. Die Einstellungen auf dem Zebra selbst werden nicht verändert.
- **[Windows]** **Ports im Setup wählen** („Erweitert“), mit Prüfung, ob sie frei sind. Ist bei „Einfach“ ein Standard-Port belegt, erscheint die Seite von selbst. Unbeaufsichtigt: `msiexec /i LinPrint-2.1.6-x64.msi /qn PORT_WEBS=8443` (auch `PORT_WEB`, `PORT_APIS`, `PORT_API`).
- **[beide]** Shell: `linprint user list|add|role|password|lock|unlock|delete`, `linprint user 2fa … NAME` und `linprint reset --factory`.

## Behoben
- **[Windows]** Beim Installieren über eine laufende Version kam „Setup konnte nicht alle angeforderten Anwendungen automatisch schliessen“. Das Setup beendet Dienst und Tray-Symbol jetzt ohne diese Rückfrage.
- **[Windows]** „LinPrint Weboberfläche“ im Startmenü öffnet immer den eingestellten Port.
- **[beide]** Übersetzungen Englisch, Französisch und Italienisch: über 60 fehlende Texte ergänzt, mehrere falsche oder uneinheitliche korrigiert.
- **[beide]** Drucken über die Druck-API bleibt unverändert und braucht kein Benutzerkonto.

## Gut zu wissen
- **[beide]** Bei einem Downgrade auf 2.1.5 oder älter kann sich nur das Hauptkonto anmelden. Die anderen Konten bleiben gespeichert.
- **[Windows]** Die Port-Auswahl und das Setup ohne Rückfrage kommen nur mit der neuen .msi. Alles andere bringt auch das Update in der Weboberfläche (Kanal „Test“).
- **[Windows]** Noch eine Vorschau und nicht signiert. SmartScreen: „Weitere Informationen“ → „Trotzdem ausführen“.
