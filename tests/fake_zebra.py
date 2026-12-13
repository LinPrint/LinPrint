#!/usr/bin/env python3
"""Simulierter Zebra-Drucker für Tests ohne Hardware.

    python3 tests/fake_zebra.py                 # ZD411 auf 127.0.0.1:19100, bereit
    python3 tests/fake_zebra.py --paper-out     # meldet "Papier leer"
    python3 tests/fake_zebra.py --port 19101 --model "ZD410-300dpi ZPL" --dpmm 12

Beantwortet ~HI, ~HS und "! U1 getvar"; Druckdaten landen in ./fake_zebra_out/.
"""
import argparse, itertools, os, re, socket, threading

ap = argparse.ArgumentParser()
ap.add_argument("--port", type=int, default=19100)
ap.add_argument("--model", default="ZD411-203dpi ZPL")
ap.add_argument("--name", default="FAKE-ZEBRA", help="Gerätename (device.friendly_name)")
ap.add_argument("--dpmm", type=int, default=8, help="8 = 203 dpi, 12 = 300 dpi")
ap.add_argument("--paper-out", action="store_true")
ap.add_argument("--head-open", action="store_true")
a = ap.parse_args()
OUT = os.path.abspath("fake_zebra_out"); os.makedirs(OUT, exist_ok=True)
VARS = {"device.friendly_name": a.name, "device.unique_id": "D4J000000001", "appl.name": "V87.21.19Z",
        "print.tone": "15.0", "media.speed": "4.0", "ezpl.print_method": "direct thermal",
        "ezpl.media_type": "gap/notch", "ezpl.print_width": "448", "zpl.label_length": "200", "ip.addr": "127.0.0.1",
        "odometer.total_print_length": "52340 INCHES, 132944 CENTIMETERS",
        "odometer.headnew": "41210 INCHES, 104673 CENTIMETERS", "odometer.headclean": "3980 INCHES, 10109 CENTIMETERS",
        "odometer.total_label_count": "48712"}
cnt = itertools.count(1)

def handle(c):
    data = b""; c.settimeout(5)
    try:
        while True:
            b = c.recv(65536)
            if not b: break
            data += b
            if b"~HI" in b: c.sendall(f"\x02{a.model},V87.21.19Z,{a.dpmm},8192KB\x03\r\n".encode())
            if b"~HS" in b:
                c.sendall(b"\x02030,%d,0,0812,000,0,0,0,000,0,0,0\x03\r\n\x02000,0,%d,0,0,2,4,0,00000000,1,000\x03\r\n"
                          b"\x021234,0\x03\r\n" % (int(a.paper_out), int(a.head_open)))
            for k, val in re.findall(rb'setvar "([^"]+)" "([^"]*)"', b):
                if k.decode().startswith("odometer.head") and val == b"0":
                    VARS[k.decode()] = "0 INCHES, 0 CENTIMETERS"
            for v in re.findall(rb'getvar "([^"]+)"', b):
                c.sendall(b'"' + VARS.get(v.decode(), "?").encode() + b'"')
    except socket.timeout:
        pass
    c.close()
    if data and not data.strip().startswith((b"~HI", b"~HS", b"! U1")):
        path = os.path.join(OUT, f"job{next(cnt)}.zpl")
        open(path, "wb").write(data)
        print(f"Druckauftrag empfangen: {path} ({len(data)} Bytes)", flush=True)

s = socket.socket(); s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
s.bind(("127.0.0.1", a.port)); s.listen()
print(f"Fake-Zebra '{a.model}' läuft auf 127.0.0.1:{a.port} – beenden mit Strg+C", flush=True)
try:
    while True:
        c, _ = s.accept(); threading.Thread(target=handle, args=(c,), daemon=True).start()
except KeyboardInterrupt:
    pass
