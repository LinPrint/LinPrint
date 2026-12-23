// PDF von der Standardeingabe auf einen Windows-Drucker drucken – ohne Zwischendatei.
//   linprint-pdfprint --printer NAME [--copies N] [--output DATEI]   (--output nur für Tests)
using System;
using System.Drawing;
using System.Drawing.Printing;
using System.IO;

static class PdfPrint
{
    static int Main(string[] a)
    {
        try
        {
            string printer = "", output = ""; short copies = 1;
            for (int i = 0; i + 1 < a.Length; i += 2)
            {
                if (a[i] == "--printer") printer = a[i + 1];
                else if (a[i] == "--copies") copies = short.Parse(a[i + 1]);
                else if (a[i] == "--output") output = a[i + 1];
            }
            var ms = new MemoryStream();
            using (Stream s = Console.OpenStandardInput()) s.CopyTo(ms);
            IntPtr doc = Pdf.Open(ms.ToArray());
            int pages = Pdf.FPDF_GetPageCount(doc), cur = 0;
            var pd = new PrintDocument();
            pd.PrinterSettings.PrinterName = printer;
            if (!pd.PrinterSettings.IsValid) throw new Exception("Drucker nicht gefunden: " + printer);
            pd.PrinterSettings.Copies = copies;
            pd.DocumentName = "LinPrint";                      // neutral: keine Patientendaten im Spooler-Verlauf
            pd.PrintController = new StandardPrintController(); // kein Fenster
            if (output != "") { pd.PrinterSettings.PrintToFile = true; pd.PrinterSettings.PrintFileName = output; }
            pd.QueryPageSettings += (o, e) =>
            {
                IntPtr p = Pdf.FPDF_LoadPage(doc, cur);
                double w = Pdf.FPDF_GetPageWidth(p) / 0.72, h = Pdf.FPDF_GetPageHeight(p) / 0.72;   // 1/100 Zoll
                Pdf.FPDF_ClosePage(p);
                e.PageSettings.Landscape = w > h;
                double sw = Math.Min(w, h), sh = Math.Max(w, h);
                foreach (PaperSize ps in pd.PrinterSettings.PaperSizes)
                    if (Math.Abs(ps.Width - sw) < 8 && Math.Abs(ps.Height - sh) < 8) { e.PageSettings.PaperSize = ps; break; }
            };
            pd.PrintPage += (o, e) =>
            {
                IntPtr p = Pdf.FPDF_LoadPage(doc, cur);
                double pw = Pdf.FPDF_GetPageWidth(p) / 72, ph = Pdf.FPDF_GetPageHeight(p) / 72;     // Zoll
                float dx = e.Graphics.DpiX, dy = e.Graphics.DpiY;
                RectangleF area = e.PageSettings.PrintableArea;                                       // immer Hochformat
                if (e.PageSettings.Landscape) area = new RectangleF(area.Y, area.X, area.Height, area.Width);
                double aw = area.Width / 100.0, ah = area.Height / 100.0;
                double bw = e.PageBounds.Width / 100.0, bh = e.PageBounds.Height / 100.0;
                double s = Math.Min(1.0, Math.Min(bw / pw, bh / ph));                                 // gleich gross, nur verkleinern
                if (pw * s > bw + 0.05 || ph * s > bh + 0.05) s = Math.Min(aw / pw, ah / ph);
                int w = (int)(pw * s * dx), h = (int)(ph * s * dy);
                int x = (int)(((bw - pw * s) / 2 - area.X / 100.0) * dx), y = (int)(((bh - ph * s) / 2 - area.Y / 100.0) * dy);
                IntPtr hdc = e.Graphics.GetHdc();
                try { Pdf.FPDF_RenderPage(hdc, p, x, y, w, h, 0, 0x01 | 0x800); }
                finally { e.Graphics.ReleaseHdc(hdc); }
                Pdf.FPDF_ClosePage(p);
                e.HasMorePages = ++cur < pages;
            };
            pd.Print();
            return 0;
        }
        catch (Exception e) { Console.Error.WriteLine(e.Message); return 1; }
    }
}
