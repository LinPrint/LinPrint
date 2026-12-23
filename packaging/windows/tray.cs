// LinPrint-Symbol neben der Uhr. Läuft als angemeldeter Benutzer und fragt nur die Statusseite auf diesem PC ab.
using System;
using System.Collections;
using System.Collections.Generic;
using System.ComponentModel;
using System.Diagnostics;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.IO;
using System.Net;
using System.Runtime.InteropServices;
using System.ServiceProcess;
using System.Text;
using System.Threading;
using System.Web.Script.Serialization;
using System.Windows.Forms;
using Microsoft.Win32;

static class Program
{
    [STAThread]
    static int Main(string[] args)
    {
        Application.EnableVisualStyles();
        if (args.Length > 0 && args[0] == "--zugang") return Tray.ShowAccess();
        bool first;
        using (new Mutex(true, "LinPrintTray", out first))
        {
            if (!first) return 0;
            ServicePointManager.SecurityProtocol = SecurityProtocolType.Tls12;
            ServicePointManager.ServerCertificateValidationCallback = (s, c, ch, e) =>
            {   // nur für die eigene Adresse auf diesem PC (selbst erstelltes Zertifikat)
                var r = s as HttpWebRequest; return r != null && r.RequestUri.IsLoopback;
            };
            Application.Run(new Tray());
        }
        return 0;
    }
}

class Tray : ApplicationContext
{
    [DllImport("user32.dll")] static extern bool DestroyIcon(IntPtr h);
    readonly NotifyIcon icon = new NotifyIcon();
    readonly ToolStripMenuItem state, web, status, test, remote;
    readonly System.Windows.Forms.Timer timer = new System.Windows.Forms.Timer();
    readonly Bitmap logo;
    Dictionary<string, object> data; string light = "", text = "Verbinde …"; DateTime lastRun = DateTime.MinValue; bool busy;

    static string Reg(string name)
    {
        using (var b = RegistryKey.OpenBaseKey(RegistryHive.LocalMachine, RegistryView.Registry64))
        using (var k = b.OpenSubKey(@"SOFTWARE\LinPrint")) return k == null ? "" : Convert.ToString(k.GetValue(name, ""));
    }

    public Tray()
    {
        logo = Icon.ExtractAssociatedIcon(Application.ExecutablePath).ToBitmap();
        var m = new ContextMenuStrip();
        state = new ToolStripMenuItem("LinPrint") { Enabled = false };
        m.Items.Add(state); m.Items.Add(new ToolStripSeparator());
        status = Add(m, "Statusseite", () => Open(Reg("WebUrl") + "/status"));
        web = Add(m, "Weboberfläche", () => Open(Reg("WebUrl") + "/"));
        web.Font = new Font(web.Font, FontStyle.Bold);
        test = Add(m, "Testdruck", TestPrint);
        remote = Add(m, "Fernwartung", () => Open(Reg("Fernwartung")));
        m.Items.Add(new ToolStripSeparator());
        Add(m, "Infos kopieren", CopyInfo);
        Add(m, "Zugangsdaten anzeigen …", () => Elevate(Application.ExecutablePath, "--zugang"));
        Add(m, "Dienst neu starten …", Restart);
        m.Items.Add(new ToolStripSeparator());
        Add(m, "Über LinPrint", About);
        Add(m, "Symbol ausblenden", () => { icon.Visible = false; ExitThread(); });
        m.Opening += (s, e) => { remote.Visible = Reg("Fernwartung").StartsWith("https://"); bool on = Reg("WebUrl") != ""; web.Enabled = status.Enabled = test.Enabled = on; };
        icon.ContextMenuStrip = m;
        icon.DoubleClick += (s, e) => Open(Reg("WebUrl") + "/");
        Draw("");
        timer.Interval = 10000; timer.Tick += (s, e) => Poll(); timer.Start();
        Poll();
    }

    static ToolStripMenuItem Add(ContextMenuStrip m, string t, Action a)
    {
        var i = new ToolStripMenuItem(t);
        i.Click += (s, e) => { try { a(); } catch (Win32Exception) { } catch (Exception x) { MessageBox.Show(x.Message, "LinPrint"); } };
        m.Items.Add(i); return i;
    }

    static bool Running()
    {
        try { using (var s = new ServiceController("LinPrint")) return s.Status == ServiceControllerStatus.Running; }
        catch { return false; }
    }

    static string Http(string path, string post)
    {
        var r = (HttpWebRequest)WebRequest.Create(Reg("WebUrl") + path);
        r.Timeout = 6000; r.Proxy = null;
        if (post != null)
        {
            r.Method = "POST"; r.ContentType = "application/json";
            byte[] b = Encoding.UTF8.GetBytes(post);
            using (var s = r.GetRequestStream()) s.Write(b, 0, b.Length);
        }
        using (var a = r.GetResponse()) using (var s = new StreamReader(a.GetResponseStream(), Encoding.UTF8)) return s.ReadToEnd();
    }

    void Poll()
    {
        if (busy) return;
        busy = true;
        var ui = SynchronizationContext.Current;
        ThreadPool.QueueUserWorkItem(_ =>
        {
            bool run = Running(); Dictionary<string, object> d = null; string l = "warn", t = "startet …";
            if (run && Reg("WebUrl") != "")
                try
                {
                    d = new JavaScriptSerializer().Deserialize<Dictionary<string, object>>(Http("/status/api", null));
                    l = "ok"; t = "alles in Ordnung"; int n = 0;
                    foreach (Dictionary<string, object> p in (ArrayList)d["printers"])
                    {
                        n++; string pl = Convert.ToString(p["light"]);
                        if (pl == "bad" || (pl == "warn" && l != "bad")) { l = pl; t = p["name"] + ": " + p["status_text"]; }
                    }
                    if (n == 0) { l = "warn"; t = "noch kein Drucker eingerichtet"; }
                }
                catch (WebException e)
                {
                    var h = e.Response as HttpWebResponse;
                    if (h != null && h.StatusCode == HttpStatusCode.NotFound) { l = "ok"; t = "läuft (Statusseite aus)"; }
                }
                catch { }
            else if (run) { l = "ok"; t = "läuft (Weboberfläche aus)"; }
            else { l = "bad"; t = "Dienst läuft nicht"; }
            ui.Post(x =>
            {
                busy = false; data = d;
                if (run) lastRun = DateTime.UtcNow;
                // Symbol nur, wenn der Dienst läuft (kurze Neustarts überbrücken) und es nicht ausgeschaltet ist
                bool show = Reg("Tray") != "0" && (run || (DateTime.UtcNow - lastRun).TotalSeconds < 90);
                text = t; state.Text = "LinPrint – " + t;
                string tip = "LinPrint – " + t; icon.Text = tip.Length > 63 ? tip.Substring(0, 62) + "…" : tip;
                if (l != light) Draw(l);
                if (icon.Visible != show) icon.Visible = show;
            }, null);
        });
    }

    void Draw(string l)
    {
        light = l;
        using (var b = new Bitmap(32, 32))
        {
            using (var g = Graphics.FromImage(b))
            {
                g.SmoothingMode = SmoothingMode.AntiAlias; g.InterpolationMode = InterpolationMode.HighQualityBicubic;
                g.DrawImage(logo, 0, 0, 32, 32);
                if (l == "warn" || l == "bad")
                    using (var br = new SolidBrush(l == "bad" ? Color.FromArgb(224, 49, 49) : Color.FromArgb(245, 159, 0)))
                    { g.FillEllipse(Brushes.White, 16, 16, 16, 16); g.FillEllipse(br, 18, 18, 12, 12); }
            }
            IntPtr h = b.GetHicon(); Icon old = icon.Icon;
            using (var tmp = Icon.FromHandle(h)) icon.Icon = (Icon)tmp.Clone();
            DestroyIcon(h); if (old != null) old.Dispose();
        }
    }

    static void Open(string url)
    {
        if (url.StartsWith("http://127.0.0.1:") || url.StartsWith("https://")) Process.Start(new ProcessStartInfo(url) { UseShellExecute = true });
    }

    static void Elevate(string exe, string args) { Process.Start(new ProcessStartInfo(exe, args) { UseShellExecute = true, Verb = "runas" }); }

    void TestPrint()
    {
        if (data != null && true.Equals(data["actions"]))
            foreach (Dictionary<string, object> p in (ArrayList)data["printers"])
                if (true.Equals(p["raw"]))
                {
                    Http("/status/api/action", new JavaScriptSerializer().Serialize(new { name = p["name"], action = "test" }));
                    icon.ShowBalloonTip(4000, "LinPrint", "Testetikett an " + p["name"] + " gesendet", ToolTipIcon.Info);
                    return;
                }
        Open(Reg("WebUrl") + "/#raw-card");   // Aktionen ohne Anmeldung sind aus → in der Weboberfläche drucken
    }

    void CopyInfo()
    {
        Clipboard.SetText("LinPrint " + Reg("Version") + "\r\nStatus: " + text + "\r\nPC: " + Environment.MachineName + "\r\nWindows: "
            + Registry.GetValue(@"HKEY_LOCAL_MACHINE\SOFTWARE\Microsoft\Windows NT\CurrentVersion", "CurrentBuildNumber", "?")
            + "\r\nWeboberfläche: " + Reg("WebUrl"));
        icon.ShowBalloonTip(3000, "LinPrint", "Infos kopiert", ToolTipIcon.Info);
    }

    void Restart()
    {
        if (MessageBox.Show("LinPrint neu starten? Wartende Druckaufträge gehen verloren.", "LinPrint", MessageBoxButtons.OKCancel, MessageBoxIcon.Question) != DialogResult.OK) return;
        string sys = Environment.GetFolderPath(Environment.SpecialFolder.System);
        Elevate(Path.Combine(sys, "sc.exe"), Running() ? "control LinPrint 128" : "start LinPrint");
    }

    static void About()
    {
        MessageBox.Show("LinPrint " + Reg("Version") + " für Windows (Vorschau)\r\nDruckdienst für Zebra-Etikettendrucker\r\n\r\n© 2026 Adrian Meier · Alle Rechte vorbehalten",
            "Über LinPrint", MessageBoxButtons.OK, MessageBoxIcon.Information);
    }

    public static int ShowAccess()
    {
        string f = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.CommonApplicationData), @"LinPrint\linprint-zugang.txt");
        string t; bool ok = true;
        try { t = File.ReadAllText(f); }
        catch (UnauthorizedAccessException)
        {   // Startmenü: ohne Administratorrechte gestartet → nachfragen
            try { Elevate(Application.ExecutablePath, "--zugang"); } catch (Win32Exception) { }
            return 0;
        }
        catch (IOException) { ok = false; t = "Keine Zugangsdaten vorhanden – das Passwort wurde bereits geändert oder die Datei gelöscht.\r\n\r\nNeu setzen (Eingabeaufforderung als Administrator):  linprint passwd"; }
        MessageBox.Show(t, "LinPrint – Zugangsdaten", MessageBoxButtons.OK, ok ? MessageBoxIcon.Information : MessageBoxIcon.Warning);
        return 0;
    }
}
