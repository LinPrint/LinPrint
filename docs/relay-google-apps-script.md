# Debug-Infos ohne SMTP – Empfangsdienst mit Google Apps Script

LinPrint schickt Debug-Infos (nur nach Klick auf „Senden“, nie Patientendaten) per HTTPS an diesen Dienst.
Er prüft den Token und leitet alles per Gmail an Sie weiter.

## 1. Skript anlegen (einmalig, ca. 5 Minuten)
1. https://script.google.com → **Neues Projekt**
2. Den Inhalt von `Code.gs` ersetzen durch:

```javascript
const TOKEN = 'HIER-EIN-LANGES-GEHEIMNIS';      // z.B. aus: openssl rand -hex 24
const TO    = Session.getActiveUser().getEmail(); // oder fest: 'name@example.ch'

function doPost(e) {
  try {
    const d = JSON.parse(e.postData.contents);
    if (d.token !== TOKEN) return out({ok: false, error: 'token'});
    MailApp.sendEmail(TO, String(d.subject || 'LinPrint').slice(0, 200), String(d.body || '').slice(0, 400000));
    return out({ok: true});
  } catch (err) {
    return out({ok: false, error: String(err)});
  }
}
function out(o) { return ContentService.createTextOutput(JSON.stringify(o)).setMimeType(ContentService.MimeType.JSON); }
```

3. **Bereitstellen → Neue Bereitstellung → Typ „Web-App“**
   - Ausführen als: **Ich**
   - Zugriff: **Jeder**
4. Berechtigungen bestätigen, die **Web-App-URL** kopieren (`https://script.google.com/macros/s/…/exec`).

## 2. In LinPrint eintragen (auf jedem Testgerät)
```bash
sudo linprint config set debug.relay_url "https://script.google.com/macros/s/…/exec"
sudo linprint config set debug.relay_token "HIER-EIN-LANGES-GEHEIMNIS"
```
Danach im Debugging „Senden …“ – die Mail kommt über Ihr Gmail. Ohne diese zwei Werte nutzt LinPrint wie bisher SMTP.

Token und URL nicht ins Repository schreiben. Token wechseln = im Skript ändern und neu bereitstellen.
