        if not re.match(r"^/dev/usb/lp\d+$", device or ""):
            raise ValueError("USB-Gerät muss /dev/usb/lpN sein")
