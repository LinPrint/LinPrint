// LinPrint-Dienst: startet python\python.exe app\linprint-start.py, startet bei Absturz neu, beendet sauber.
using System;
using System.Diagnostics;
using System.IO;
using System.Runtime.InteropServices;
using System.ServiceProcess;
using System.Text;
using System.Threading;

class LinPrintService : ServiceBase
{
    [DllImport("kernel32.dll", CharSet = CharSet.Unicode)] static extern IntPtr CreateJobObject(IntPtr a, string n);
    [DllImport("kernel32.dll")] static extern bool SetInformationJobObject(IntPtr j, int c, IntPtr i, uint l);
    [DllImport("kernel32.dll")] static extern bool AssignProcessToJobObject(IntPtr j, IntPtr p);
    [DllImport("kernel32.dll")] static extern bool TerminateJobObject(IntPtr j, uint c);

    readonly string home = Path.GetDirectoryName(Path.GetDirectoryName(typeof(LinPrintService).Assembly.Location));
    readonly string root = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.CommonApplicationData), "LinPrint");
    readonly object gate = new object();
    readonly ManualResetEvent stop = new ManualResetEvent(false);
    Process child; IntPtr job; Thread loop;

    LinPrintService() { ServiceName = "LinPrint"; CanShutdown = true; CanStop = true; }
    static void Main() { ServiceBase.Run(new LinPrintService()); }

    protected override void OnStart(string[] args) { loop = new Thread(Loop); loop.IsBackground = true; loop.Start(); }
    protected override void OnStop() { StopAll(); }
    protected override void OnShutdown() { StopAll(); }
    protected override void OnCustomCommand(int command) { if (command == 128) EndChild(8000); }   // nur LinPrint neu starten

    void StopAll()
    {
        stop.Set();
        RequestAdditionalTime(20000);
        EndChild(12000);
        if (loop != null) loop.Join(5000);
    }

    // Standardeingabe schliessen = bitte beenden; reagiert LinPrint nicht, samt Unterprogrammen beenden
    void EndChild(int wait)
    {
        Process p; IntPtr j;
        lock (gate) { p = child; j = job; }
        if (p == null) return;
        try { p.StandardInput.Close(); } catch { }
        try { if (!p.WaitForExit(wait)) TerminateJobObject(j, 1); } catch { }
    }

    void Loop()
    {
        while (!stop.WaitOne(0))
        {
            DateTime t = DateTime.UtcNow;
            int code = -1;
            try { code = RunOnce(); } catch (Exception e) { Log("Start fehlgeschlagen: " + e.Message); }
            if (stop.WaitOne(0)) return;
            bool quick = (DateTime.UtcNow - t).TotalSeconds < 20;
            if (code != 0) Log("LinPrint beendet (Code " + code + ") - Neustart");
            if (stop.WaitOne(code == 0 ? 500 : quick ? 5000 : 1000)) return;
        }
    }

    int RunOnce()
    {
        var si = new ProcessStartInfo(Path.Combine(home, @"python\python.exe"),
                                      "-X utf8 -u \"" + Path.Combine(home, @"app\linprint-start.py") + "\"");
        si.UseShellExecute = false; si.CreateNoWindow = true; si.WorkingDirectory = home;
        si.RedirectStandardInput = si.RedirectStandardOutput = si.RedirectStandardError = true;
        si.StandardOutputEncoding = si.StandardErrorEncoding = Encoding.UTF8;
        si.EnvironmentVariables["LINPRINT_ROOT"] = root;
        si.EnvironmentVariables["LINPRINT_HOME"] = home;
        si.EnvironmentVariables["INVOCATION_ID"] = Guid.NewGuid().ToString("N");
        si.EnvironmentVariables["PYTHONDONTWRITEBYTECODE"] = "1";
        IntPtr j = NewJob();
        var p = new Process(); p.StartInfo = si;
        p.OutputDataReceived += (s, e) => { if (e.Data != null) Log(e.Data); };
        p.ErrorDataReceived += (s, e) => { if (e.Data != null) Log(e.Data); };
        p.Start();
        AssignProcessToJobObject(j, p.Handle);
        lock (gate) { child = p; job = j; }
        p.BeginOutputReadLine(); p.BeginErrorReadLine();
        if (stop.WaitOne(0)) { try { p.StandardInput.Close(); } catch { } }
        p.WaitForExit();
        int code = p.ExitCode;
        lock (gate) { child = null; job = IntPtr.Zero; }
        TerminateJobObject(j, 1);                              // nichts darf ohne LinPrint weiterlaufen
        CloseHandle(j);
        return code;
    }
    [DllImport("kernel32.dll")] static extern bool CloseHandle(IntPtr h);

    static IntPtr NewJob()
    {
        IntPtr j = CreateJobObject(IntPtr.Zero, null);
        int size = 144;                                        // JOBOBJECT_EXTENDED_LIMIT_INFORMATION (x64)
        IntPtr info = Marshal.AllocHGlobal(size);
        for (int i = 0; i < size; i++) Marshal.WriteByte(info, i, 0);
        Marshal.WriteInt32(info, 16, 0x2000);                  // LimitFlags = KILL_ON_JOB_CLOSE
        SetInformationJobObject(j, 9, info, (uint)size);
        Marshal.FreeHGlobal(info);
        return j;
    }

    readonly object logLock = new object();
    void Log(string line)
    {
        lock (logLock)
        {
            try
            {
                string dir = Path.Combine(root, "logs");
                if (!Directory.Exists(root)) return;           // legt linprint-start.py mit den richtigen Rechten an
                Directory.CreateDirectory(dir);
                string f = Path.Combine(dir, "dienst.log");
                if (File.Exists(f) && new FileInfo(f).Length > 1000000)
                {
                    File.Delete(f + ".1"); File.Move(f, f + ".1");
                }
                File.AppendAllText(f, DateTime.Now.ToString("yyyy-MM-dd HH:mm:ss ") + line + "\r\n", new UTF8Encoding(false));
            }
            catch { }
        }
    }
}
