// Hilfen für den Installer (2.1.6): Ports prüfen, Tray-Symbol rechtzeitig beenden. Gebaut von build.ps1 mit dem C-Compiler auf GitHub.
#define WIN32_LEAN_AND_MEAN
#define UNICODE
#define _UNICODE
#include <winsock2.h>
#include <ws2tcpip.h>
#include <windows.h>
#include <msi.h>
#include <msiquery.h>
#include <tlhelp32.h>
#include <stdlib.h>
#include <wchar.h>

static const wchar_t *P[4] = { L"PORT_API", L"PORT_APIS", L"PORT_WEB", L"PORT_WEBS" };
static const wchar_t *D[4] = { L"33598", L"33599", L"33600", L"33601" };

static int frei(int port)   // 0 = frei, sonst Fehlernummer
{
    int e = 0; BOOL on = TRUE; struct sockaddr_in a = { 0 };
    SOCKET s = socket(AF_INET, SOCK_STREAM, IPPROTO_TCP);
    if (s == INVALID_SOCKET) return WSAGetLastError();
    setsockopt(s, SOL_SOCKET, SO_EXCLUSIVEADDRUSE, (char *)&on, sizeof on);
    a.sin_family = AF_INET; a.sin_port = htons((u_short)port); a.sin_addr.s_addr = htonl(INADDR_ANY);
    if (bind(s, (struct sockaddr *)&a, sizeof a) == SOCKET_ERROR) e = WSAGetLastError();
    closesocket(s);
    return e;
}

// Setzt PORTOK (1 = alles gut) und PORTMSG; Rückgabe: 0 gut, 1 ungültige Angabe, 2 belegt
static int pruefen(MSIHANDLE h, int *eigene)
{
    int p[4], i, k, rc = 0; wchar_t msg[600] = L"", b[32]; WSADATA w;
    *eigene = 0;
    for (i = 0; i < 4 && !rc; i++) {
        DWORD n = 32; wchar_t *end; size_t len;
        b[0] = 0;
        if (MsiGetPropertyW(h, P[i], b, &n) != ERROR_SUCCESS) b[0] = 0;
        len = wcslen(b);
        p[i] = (len && len <= 5 && wcsspn(b, L"0123456789") == len) ? (int)wcstol(b, &end, 10) : 0;
        if (wcscmp(b, D[i])) *eigene = 1;
        if (p[i] < 1024 || p[i] > 65535) { rc = 1; wcscpy_s(msg, 600, L"Bitte bei jedem Port eine Zahl von 1024 bis 65535 eingeben."); }
        for (k = 0; k < i && !rc; k++) if (p[k] == p[i]) { rc = 1; swprintf_s(msg, 600, L"Port %d ist zweimal eingetragen. Jeder Port darf nur einmal vorkommen.", p[i]); }
    }
    if (!rc && !WSAStartup(MAKEWORD(2, 2), &w)) {
        wchar_t weg[80] = L"";
        for (i = 0; i < 4; i++) if (frei(p[i])) { wchar_t t[16]; swprintf_s(t, 16, L"%s%d", weg[0] ? L", " : L"", p[i]); wcscat_s(weg, 80, t); }
        WSACleanup();
        if (weg[0]) { rc = 2; swprintf_s(msg, 600, L"Schon belegt oder von Windows reserviert: %s. Bitte einen anderen Port eingeben.", weg); }
    }
    if (!rc) wcscpy_s(msg, 600, L"Alle vier Ports sind frei.");
    MsiSetPropertyW(h, L"PORTMSG", msg); MsiSetPropertyW(h, L"PORTOK", rc ? L"0" : L"1");
    return rc;
}

static void melden(MSIHANDLE h, INSTALLMESSAGE art)
{
    MSIHANDLE r = MsiCreateRecord(1); wchar_t m[600]; DWORD n = 600;
    if (MsiGetPropertyW(h, L"PORTMSG", m, &n) == ERROR_SUCCESS) { MsiRecordSetStringW(r, 0, m); MsiProcessMessage(h, art, r); }
    MsiCloseHandle(r);
}

UINT __stdcall PortsPruefen(MSIHANDLE h) { int e; pruefen(h, &e); return ERROR_SUCCESS; }

// Unbeaufsichtigte Installation (/qn): ungültige Angaben oder selbst gewählte, belegte Ports brechen ab
UINT __stdcall PortsStill(MSIHANDLE h)
{
    int e, rc = pruefen(h, &e);
    if (rc == 1 || (rc == 2 && e)) { melden(h, INSTALLMESSAGE_ERROR); return ERROR_INSTALL_FAILURE; }
    if (rc) melden(h, INSTALLMESSAGE_INFO);
    return ERROR_SUCCESS;
}

// Tray-Symbol und Zugangsdaten-Fenster schliessen, bevor Windows Installer nach benutzten Dateien sucht
static BOOL CALLBACK zu(HWND w, LPARAM pid)
{
    DWORD p = 0; GetWindowThreadProcessId(w, &p);
    if (p == (DWORD)pid) PostMessageW(w, WM_CLOSE, 0, 0);
    return TRUE;
}

UINT __stdcall TrayBeenden(MSIHANDLE h)
{
    PROCESSENTRY32W e; HANDLE s = CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0); (void)h;
    if (s == INVALID_HANDLE_VALUE) return ERROR_SUCCESS;
    e.dwSize = sizeof e;
    if (Process32FirstW(s, &e)) do {
        HANDLE p;
        if (_wcsicmp(e.szExeFile, L"LinPrintTray.exe")) continue;
        EnumWindows(zu, (LPARAM)e.th32ProcessID);
        p = OpenProcess(PROCESS_TERMINATE | SYNCHRONIZE, FALSE, e.th32ProcessID);
        if (!p) { Sleep(1500); continue; }   // mit Administratorrechten geöffnet: schliesst sich über WM_CLOSE
        if (WaitForSingleObject(p, 1500) != WAIT_OBJECT_0) { TerminateProcess(p, 0); WaitForSingleObject(p, 5000); }
        CloseHandle(p);
    } while (Process32NextW(s, &e));
    CloseHandle(s);
    return ERROR_SUCCESS;
}
