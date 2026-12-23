// Ersatz für poppler „pdftoppm -mono“: PDF-Seiten als Schwarzweissbild (PBM, P4) – nur die Optionen, die LinPrint braucht.
//   pdftoppm -mono -r DPI [-f ERSTE] [-l LETZTE] eingabe.pdf praefix   → praefix-1.pbm, praefix-2.pbm …
using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Runtime.InteropServices;
using System.Text;

static class PdfToPpm
{
    static readonly int[] Bayer = { 0, 8, 2, 10, 12, 4, 14, 6, 3, 11, 1, 9, 15, 7, 13, 5 };

    static int Main(string[] a)
    {
        try
        {
            double dpi = 150; int first = 1, last = int.MaxValue; var rest = new List<string>();
            for (int i = 0; i < a.Length; i++)
            {
                if (a[i] == "-r") dpi = double.Parse(a[++i], CultureInfo.InvariantCulture);
                else if (a[i] == "-f") first = int.Parse(a[++i]);
                else if (a[i] == "-l") last = int.Parse(a[++i]);
                else if (a[i] == "-mono") { }
                else rest.Add(a[i]);
            }
            if (rest.Count != 2) { Console.Error.WriteLine("pdftoppm -mono -r DPI eingabe.pdf praefix"); return 99; }
            IntPtr doc = Pdf.Open(File.ReadAllBytes(rest[0]));
            int n = Pdf.FPDF_GetPageCount(doc), digits = n.ToString().Length;
            for (int p = Math.Max(1, first); p <= Math.Min(n, last); p++)
                File.WriteAllBytes(rest[1] + "-" + p.ToString().PadLeft(digits, '0') + ".pbm", Render(doc, p - 1, dpi));
            return 0;
        }
        catch (Exception e) { Console.Error.WriteLine(e.Message); return 1; }
    }

    static byte[] Render(IntPtr doc, int index, double dpi)
    {
        IntPtr page = Pdf.FPDF_LoadPage(doc, index);
        if (page == IntPtr.Zero) throw new Exception("Seite " + (index + 1) + " nicht lesbar");
        int w = Math.Max(1, (int)Math.Ceiling(Pdf.FPDF_GetPageWidth(page) * dpi / 72 - 0.001));
        int h = Math.Max(1, (int)Math.Ceiling(Pdf.FPDF_GetPageHeight(page) * dpi / 72 - 0.001));
        if ((long)w * h > 200000000) throw new Exception("Seite zu gross");
        IntPtr bmp = Pdf.FPDFBitmap_Create(w, h, 0);
        Pdf.FPDFBitmap_FillRect(bmp, 0, 0, w, h, 0xFFFFFFFF);
        // Anmerkungen, Druckausgabe, Schrift und Linien ohne Graustufen am Rand (scharfe Barcodes)
        Pdf.FPDF_RenderPageBitmap(bmp, page, 0, 0, w, h, 0, 0x01 | 0x800 | 0x1000 | 0x4000);
        int stride = Pdf.FPDFBitmap_GetStride(bmp), bpr = (w + 7) / 8;
        byte[] head = Encoding.ASCII.GetBytes("P4\n" + w + " " + h + "\n"), res = new byte[head.Length + bpr * h], row = new byte[stride];
        Array.Copy(head, res, head.Length);
        IntPtr buf = Pdf.FPDFBitmap_GetBuffer(bmp);
        for (int y = 0; y < h; y++)
        {
            Marshal.Copy(new IntPtr(buf.ToInt64() + (long)y * stride), row, 0, stride);
            for (int x = 0; x < w; x++)
            {
                int lum = (row[x * 4] * 114 + row[x * 4 + 1] * 587 + row[x * 4 + 2] * 299) / 1000;
                bool black = lum < 48 || (lum < 224 && lum < Bayer[(y & 3) * 4 + (x & 3)] * 16 + 8);
                if (black) res[head.Length + y * bpr + (x >> 3)] |= (byte)(0x80 >> (x & 7));
            }
        }
        Pdf.FPDFBitmap_Destroy(bmp); Pdf.FPDF_ClosePage(page);
        return res;
    }
}
