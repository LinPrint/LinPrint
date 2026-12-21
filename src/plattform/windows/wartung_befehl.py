def cmd_maintenance(cfg, args):
    """Windows: keine Wartung durch LinPrint."""
    print("Geplante Wartung (Systemupdate + Neustart) gibt es unter Windows nicht – Updates laufen über Windows Update bzw. das RMM.")
    dk = disk_free()
    if dk["root"] is not None:
        print(f"Speicherplatz: {dk['root']} MB frei")


