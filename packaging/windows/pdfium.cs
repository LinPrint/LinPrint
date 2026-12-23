// Gemeinsame PDFium-Aufrufe für pdftoppm.exe und linprint-pdfprint.exe (pdfium.dll liegt im gleichen Ordner)
using System;
using System.IO;
using System.Runtime.InteropServices;

static class Pdf
{
    const string D = "pdfium.dll";
    [DllImport(D)] public static extern void FPDF_InitLibrary();
    [DllImport(D)] public static extern IntPtr FPDF_LoadMemDocument(IntPtr data, int size, [MarshalAs(UnmanagedType.LPStr)] string pw);
    [DllImport(D)] public static extern uint FPDF_GetLastError();
    [DllImport(D)] public static extern int FPDF_GetPageCount(IntPtr doc);
    [DllImport(D)] public static extern IntPtr FPDF_LoadPage(IntPtr doc, int i);
    [DllImport(D)] public static extern void FPDF_ClosePage(IntPtr page);
    [DllImport(D)] public static extern double FPDF_GetPageWidth(IntPtr page);
    [DllImport(D)] public static extern double FPDF_GetPageHeight(IntPtr page);
    [DllImport(D)] public static extern IntPtr FPDFBitmap_Create(int w, int h, int alpha);
    [DllImport(D)] public static extern void FPDFBitmap_FillRect(IntPtr b, int x, int y, int w, int h, uint color);
    [DllImport(D)] public static extern IntPtr FPDFBitmap_GetBuffer(IntPtr b);
    [DllImport(D)] public static extern int FPDFBitmap_GetStride(IntPtr b);
    [DllImport(D)] public static extern void FPDFBitmap_Destroy(IntPtr b);
    [DllImport(D)] public static extern void FPDF_RenderPageBitmap(IntPtr b, IntPtr page, int x, int y, int w, int h, int rot, int flags);
    [DllImport(D)] public static extern void FPDF_RenderPage(IntPtr hdc, IntPtr page, int x, int y, int w, int h, int rot, int flags);

    public static IntPtr Open(byte[] data)
    {
        FPDF_InitLibrary();
        IntPtr mem = Marshal.AllocHGlobal(data.Length);        // muss bis zum Ende gültig bleiben
        Marshal.Copy(data, 0, mem, data.Length);
        IntPtr doc = FPDF_LoadMemDocument(mem, data.Length, null);
        if (doc == IntPtr.Zero) throw new Exception("PDF nicht lesbar (PDFium-Fehler " + FPDF_GetLastError() + ")");
        return doc;
    }
}
