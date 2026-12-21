        if not device or len(device) > 200 or device.startswith("/dev/"):
            raise ValueError("USB-Zebra unter Windows: Namen des Windows-Druckers angeben (z. B. „ZDesigner ZD411-203dpi ZPL“)")
