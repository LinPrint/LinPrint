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
using System.Text.RegularExpressions;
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
        if (args.Length > 0 && args[0] == "--web") return Tray.OpenWeb();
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
        string dir = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.CommonApplicationData), "LinPrint");
        string t = null, user = "admin";
        try
        {
            string f = Path.Combine(dir, "linprint-zugang.txt");
            string ini = Path.Combine(dir, "linprint.ini");
            Directory.GetFiles(dir);   // ohne Administratorrechte: Zugriff verweigert
            // Gleich nach der Installation legt der Dienst das Konto erst an → kurz warten statt „wurde geändert“ zu melden
            for (int i = 0; i < 60 && !File.Exists(f) && !(File.Exists(ini) && Regex.IsMatch(File.ReadAllText(ini), @"(?m)^web_password_hash\s*=\s*\S")); i++) Thread.Sleep(500);
            if (File.Exists(f)) t = File.ReadAllText(f);
            if (File.Exists(ini)) { var m = Regex.Match(File.ReadAllText(ini), @"(?m)^web_user\s*=\s*(\S+)"); if (m.Success) user = m.Groups[1].Value; }
        }
        catch (UnauthorizedAccessException)
        {   // Startmenü: ohne Administratorrechte gestartet → nachfragen
            try { Elevate(Application.ExecutablePath, "--zugang"); } catch (Win32Exception) { }
            return 0;
        }
        catch (IOException) { }
        string pw = "", adr = Reg("WebUrl").Replace("127.0.0.1", Environment.MachineName);
        if (t != null)
        {
            var p = Regex.Match(t, @"Passwort:\s+(\S+)"); if (p.Success) pw = p.Groups[1].Value;
            var u = Regex.Match(t, @"Benutzer:\s+(\S+)"); if (u.Success) user = u.Groups[1].Value;
            var a = Regex.Match(t, @"Adresse:\s+(\S+)"); if (a.Success) adr = a.Groups[1].Value;
        }
        Application.Run(new AccessForm(adr, user, pw));
        return 0;
    }

    // Startmenü und Setup: Weboberfläche mit dem eingestellten Port öffnen; kurz nach der Installation auf den Dienst warten
    public static int OpenWeb()
    {
        for (int i = 0; i < 60; i++)
        {
            Uri u;
            if (Uri.TryCreate(Reg("WebUrl"), UriKind.Absolute, out u))
                try { using (var c = new System.Net.Sockets.TcpClient()) { c.Connect(u.Host, u.Port); } Open(u.ToString()); return 0; }
                catch (System.Net.Sockets.SocketException) { }
            Thread.Sleep(1000);
        }
        MessageBox.Show("Die Weboberfläche ist nicht erreichbar. Läuft der Dienst „LinPrint Druckdienst“, und ist die Weboberfläche eingeschaltet?", "LinPrint", MessageBoxButtons.OK, MessageBoxIcon.Warning);
        return 1;
    }

    public static string WebUrl { get { return Reg("WebUrl"); } }
}

// Zugangsdaten zum Kopieren (ab 2.1.5)
class AccessForm : Form
{
    [DllImport("user32.dll")] static extern bool ChangeWindowMessageFilterEx(IntPtr h, uint msg, uint action, IntPtr p);
    readonly Label hint = new Label();

    public AccessForm(string adr, string user, string pw)
    {
        HandleCreated += (s, e) => ChangeWindowMessageFilterEx(Handle, 0x0010, 1, IntPtr.Zero);   // WM_CLOSE: das Setup darf dieses Fenster schliessen
        Text = "LinPrint – Zugangsdaten"; Font = SystemFonts.MessageBoxFont; AutoScaleMode = AutoScaleMode.Font;
        FormBorderStyle = FormBorderStyle.FixedDialog; MaximizeBox = MinimizeBox = false; StartPosition = FormStartPosition.CenterScreen;
        AutoSize = true; AutoSizeMode = AutoSizeMode.GrowAndShrink; BackColor = Color.White; Icon = Icon.ExtractAssociatedIcon(Application.ExecutablePath);
        var g = new TableLayoutPanel { ColumnCount = 3, AutoSize = true, AutoSizeMode = AutoSizeMode.GrowAndShrink, Padding = new Padding(16), Dock = DockStyle.Fill };
        var head = new Label { Text = "Anmeldung an der Weboberfläche", AutoSize = true, Font = new Font(Font.FontFamily, Font.Size + 3, FontStyle.Bold), Margin = new Padding(3, 0, 3, 12) };
        g.Controls.Add(head, 0, 0); g.SetColumnSpan(head, 3);
        Row(g, 1, "Adresse", adr); Row(g, 2, "Benutzer", user);
        if (pw != "") Row(g, 3, "Passwort", pw);
        hint.AutoSize = true; hint.MaximumSize = new Size(460, 0); hint.Margin = new Padding(3, 12, 3, 12);
        hint.Text = pw != "" ? "Bitte nach der ersten Anmeldung das Passwort ändern. Danach zeigt dieses Fenster es nicht mehr an."
            : "Das Passwort wurde geändert und wird hier nicht mehr angezeigt.\r\nVergessen? Eingabeaufforderung als Administrator öffnen und neu setzen:  linprint passwd";
        g.Controls.Add(hint, 0, 4); g.SetColumnSpan(hint, 3);
        var b = new FlowLayoutPanel { AutoSize = true, FlowDirection = FlowDirection.RightToLeft, Dock = DockStyle.Fill };
        var close = new Button { Text = "Schliessen", AutoSize = true }; close.Click += (s, e) => Close();
        var open = new Button { Text = "Weboberfläche öffnen", AutoSize = true, Enabled = Tray.WebUrl != "" };
        open.Click += (s, e) => {   // über den Explorer: der Browser startet dann ohne Administratorrechte
            Process.Start(Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.Windows), "explorer.exe"), "\"" + Tray.WebUrl + "/\"");
        };
        b.Controls.Add(close); b.Controls.Add(open); g.Controls.Add(b, 0, 5); g.SetColumnSpan(b, 3);
        Controls.Add(g); AcceptButton = open; CancelButton = close; ActiveControl = open;
    }

    void Row(TableLayoutPanel g, int r, string name, string value)
    {
        g.Controls.Add(new Label { Text = name, AutoSize = true, Anchor = AnchorStyles.Left }, 0, r);
        var t = new TextBox { Text = value, ReadOnly = true, Width = 280, Font = new Font("Consolas", Font.Size + 1), Anchor = AnchorStyles.Left, AccessibleName = name };
        t.Enter += (s, e) => t.SelectAll();
        g.Controls.Add(t, 1, r);
        var c = new Button { Text = "Kopieren", AutoSize = true, AccessibleName = name + " kopieren" };
        c.Click += (s, e) =>
        {
            var d = new DataObject(DataFormats.UnicodeText, value);
            if (name == "Passwort") d.SetData("ExcludeClipboardContentFromMonitorProcessing", new MemoryStream(new byte[4]));   // nicht in Verlauf und Cloud
            try { Clipboard.SetDataObject(d, true, 5, 100); hint.Text = name + " kopiert – mit Ctrl+V einfügen."; }
            catch (ExternalException) { hint.Text = "Zwischenablage ist gerade belegt – bitte nochmals versuchen."; }
        };
        g.Controls.Add(c, 2, r);
    }
}
