"""Nachgebauter Zebra für den Windows-Test: Port 9100, beantwortet ~HS und getvar, legt Druckdaten als .zpl ab."""
import os
import re
import socket
import sys
import threading

out = sys.argv[1]
os.makedirs(out, exist_ok=True)
n, lock = [0], threading.Lock()


def handle(c):
    buf = b""
    c.settimeout(5)
    try:
        while True:
            d = c.recv(65536)
            if not d:
                break
            buf += d
            for k in re.findall(rb'getvar "([^"]+)"', d):
                v = {b"ezpl.print_width": b"448", b"zpl.label_length": b"256"}.get(k, b"?")
                c.sendall(b'"' + v + b'"')
            if b"~HS" in d:
                c.sendall(b"\x02030,0,0,0256,000,0,0,0,000,0,0,0\x03\r\n\x02000,0,0,0,0,2,4,0,00000000,1,000\x03\r\n\x021234,0\x03\r\n")
    except OSError:
        pass
    c.close()
    if b"^XA" in buf:
        with lock:
            n[0] += 1
            tmp = os.path.join(out, f"{n[0]:03d}.tmp")
        with open(tmp, "wb") as f:
            f.write(buf)
        os.replace(tmp, tmp[:-3] + "zpl")


s = socket.create_server(("127.0.0.1", 9100))
while True:
    threading.Thread(target=handle, args=(s.accept()[0],), daemon=True).start()
