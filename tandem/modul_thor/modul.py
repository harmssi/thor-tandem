#!/usr/bin/env python3
"""AYN Thor / Toravo Tandem: Epilogue GB Operator (16d0:123d) & SN Operator (16d0:123e) am USB-C-Port.

Portiert vom MiSTer-Daemon (harmssi, 08.12.2026) auf Linux / ArmadaOS für Toravo Tandem:
  - Erkennt angesteckten GB Operator (GB / GBC / GBA) & SN Operator (SNES) automatisch über /sys/bus/usb/devices
  - Liest ROM (oder nutzt den CRC/Prüfsummen-Zwischenspeicher unter ROMs/<sys>/Modul/)
  - Liest den Batterie-Spielstand (.sav) vom physischen Modul, sichert abweichende lokale Spielstände nach
    Modul-Sicherung/ und synchronisiert den Stand für RetroArch (Snes9x / Gambatte / mGBA) UND PokeDaisy
  - Meldet das gesteckte Modul live an Tandem (Toast + automatischer Bibliotheks-Rescan + /api/modul)
  - Rückschreiben: Sobald ein Emulator den Spielstand auf dem Thor aktualisiert (nach 3 s Ruhe) und dasselbe
    Modul noch steckt, wird der alte Modulstand gesichert, der neue Stand in 64-Byte-Paketen aufs echte Modul
    geschrieben, zurückgelesen und Byte für Byte verglichen.
"""
import glob, os, re, shutil, struct, sys, termios, threading, time, tty, zlib
from pathlib import Path

VID = "16d0"
HIER = os.path.dirname(os.path.abspath(__file__))
LISTEN = {}
NAMEN = {}

GERAETE = {
    "123e": {"id": "123e", "name": "SN Operator", "sys": "snes", "endung": "sfc"},
    "123d": {"id": "123d", "name": "GB Operator", "sys": "gb", "endung": "gb"},
}

AKTIV = {"sfc": {}, "gb": {}}
STATUS = {"operators": [], "cartridge": None, "last_event": ""}
_LOCK = threading.Lock()


def log(*a):
    msg = " ".join(str(x) for x in a)
    with _LOCK:
        STATUS["last_event"] = f"{time.strftime('%H:%M:%S')} {msg}"
    print(time.strftime("%F %T"), "[modul]", *a, flush=True)


def rom_root(roots=()):
    for r in list(roots) + ["/run/media/armada/THOR/ROMs", os.path.expanduser("~/ROMs")]:
        if r and os.path.isdir(r):
            return str(r)
    return os.path.expanduser("~/ROMs")


def save_targets(sys_key, stem, home=None):
    """Alle relevanten Emulator-Speicherpfade auf dem AYN Thor für dieses Modul."""
    h = Path(home or os.path.expanduser("~"))
    ra_saves = h / ".var/app/org.libretro.RetroArch/config/retroarch/saves"
    pd_saves = h / ".local/share/pokedaisy/saves"
    if sys_key == "snes":
        return [
            ra_saves / "Snes9x" / f"{stem}.srm",
            ra_saves / f"{stem}.srm",
        ]
    if sys_key in ("gb", "gbc"):
        return [
            pd_saves / f"{stem}.sav",
            ra_saves / "Gambatte" / f"{stem}.srm",
            ra_saves / "mGBA" / f"{stem}.srm",
        ]
    if sys_key == "gba":
        return [
            pd_saves / f"{stem}.sav",
            ra_saves / "mGBA" / f"{stem}.srm",
        ]
    return [ra_saves / f"{stem}.srm"]


def backup_dir(sys_key, home=None):
    h = Path(home or os.path.expanduser("~"))
    return h / ".local/share/tandem/modul-sicherung" / sys_key


def crc_mpeg2(data):
    crc = 0xFFFFFFFF
    for x in data:
        crc ^= x << 24
        for _ in range(8):
            crc = ((crc << 1) ^ 0x04C11DB7) & 0xFFFFFFFF if crc & 0x80000000 else (crc << 1) & 0xFFFFFFFF
    return crc


def paket(cmd, banks=0, sram=0):
    b = (bytes([cmd, 0, 0, 0]) + struct.pack("<HH", banks, sram)).ljust(60, b"\0")
    return b + struct.pack("<I", crc_mpeg2(b))


class Operator:
    def __init__(self, port):
        self.fd = os.open(port, os.O_RDWR | os.O_NOCTTY)
        tty.setraw(self.fd)
        termios.tcflush(self.fd, termios.TCIOFLUSH)

    def close(self):
        os.close(self.fd)

    def block(self):
        buf = b""
        while len(buf) < 512:
            teil = os.read(self.fd, 512 - len(buf))
            if not teil:
                raise IOError("Gerät antwortet nicht")
            buf += teil
        return buf

    def spielstand_schreiben(self, banks, daten):
        os.write(self.fd, paket(0x03, banks, len(daten)))
        if self.block()[:5] != bytes([0xC0, 0xDE, 0, 3, 0xFC]):
            raise IOError("Schreiben abgelehnt")
        for i in range(0, len(daten), 64):
            os.write(self.fd, daten[i:i + 64].ljust(64, b"\xff"))
        if self.block()[:5] != bytes([0xC0, 0xDE, 1, 3, 0xFC]):
            raise IOError("Schreiben nicht bestätigt")
        return self.befehl(0x02, banks, len(daten))[:len(daten)] == daten

    def befehl(self, cmd, banks=0, sram=0):
        os.write(self.fd, paket(cmd, banks, sram))
        kopf = self.block()
        if kopf[:5] != bytes([0xC0, 0xDE, 0, cmd, cmd ^ 0xFF]):
            raise IOError(f"unerwarteter Kopf {kopf[:8].hex()}")
        daten = []
        while True:
            b = self.block()
            if b[:5] == bytes([0xC0, 0xDE, 1, cmd, cmd ^ 0xFF]):
                return b"".join(daten)
            daten.append(b)


def info_snes(op):
    i = op.befehl(0x04)
    rom_n = i[16]
    if not 8 <= rom_n <= 13:
        return None
    return {"kennung": i[:6] + i[8:40], "pruefsumme": struct.unpack("<H", i[13:15])[0], "banks": (1 << rom_n) // 64}


def kopf_finden(rom):
    for off in (0x7FC0, 0xFFC0, 0x40FFC0):
        h = rom[off:off + 32]
        if len(h) == 32 and struct.unpack("<H", h[0x1C:0x1E])[0] ^ struct.unpack("<H", h[0x1E:0x20])[0] == 0xFFFF:
            return off, h
    return None, None


def sram_bytes(rom):
    off, h = kopf_finden(rom)
    if not h:
        return 0
    typ, n = h[0x16], h[0x18]
    if typ in (0x13, 0x14, 0x15, 0x1A):
        n = rom[off - 3]
    return (1 << n) * 1024 if n else 0


def titel_snes(rom):
    _, h = kopf_finden(rom)
    t = h[:21].decode("ascii", "replace").strip() if h else "Unbekannt"
    return re.sub(r"[^A-Za-z0-9 '!&.-]", "", t).strip() or "Unbekannt"


def no_intro(endung, crc_or_code):
    for liste in {"sfc": ["snes"], "gba": ["gba"]}.get(endung, ["gb", "gbc"]):
        if liste not in LISTEN:
            try:
                LISTEN[liste] = dict(
                    l.rstrip("\n").split("\t", 1)
                    for l in open(f"{HIER}/namen-{liste}.tsv", encoding="utf-8")
                    if "\t" in l
                )
            except OSError:
                LISTEN[liste] = {}
        if crc_or_code in LISTEN[liste]:
            return re.sub(r"\s*\((?:[A-Z][a-z](?:-[A-Z][a-z]+)?,)+[A-Z][a-z](?:-[A-Z][a-z]+)?\)", "", LISTEN[liste][crc_or_code]).strip()
    return None


def schreiben(pfad, daten):
    pfad = str(pfad)
    os.makedirs(os.path.dirname(pfad), exist_ok=True)
    with open(pfad + ".tmp", "wb") as f:
        f.write(daten)
    os.replace(pfad + ".tmp", pfad)
    return pfad


def im_speicher(modul_dir, marke):
    if not os.path.isdir(modul_dir):
        return []
    return [os.path.join(modul_dir, n) for n in os.listdir(modul_dir) if n.endswith(marke)]


GB_RAM = {0: 0, 1: 2048, 2: 8192, 3: 32768, 4: 131072, 5: 65536}


def gb_kopf_ok(rom):
    if len(rom) < 0x150:
        return False
    hc = 0
    for b in rom[0x134:0x14D]:
        hc = (hc - b - 1) & 0xFF
    return hc == rom[0x14D]


def _seed_saves(sys_key, stem, sv, home=None):
    targets = save_targets(sys_key, stem, home=home)
    bdir = backup_dir(sys_key, home=home)
    mtimes = {}
    for z in targets:
        zp = str(z)
        if os.path.isfile(zp):
            old = open(zp, "rb").read()
            if old[:len(sv)] != sv:
                os.makedirs(bdir, exist_ok=True)
                shutil.copy2(zp, str(bdir / f"{stem} lokal {time.strftime('%Y%m%d-%H%M%S')}{z.suffix}"))
        schreiben(zp, sv)
        mtimes[zp] = os.path.getmtime(zp)
    return targets, mtimes


def _set_cartridge_status(info_dict, on_change=None):
    with _LOCK:
        STATUS["cartridge"] = info_dict
    if on_change:
        try:
            on_change(info_dict)
        except Exception as e:
            log("Callback-Fehler:", e)


def ablegen_thor(op, g_slot, sys_key, pfad, banks, groesse, anzeige, home=None, on_change=None):
    stem = os.path.splitext(os.path.basename(pfad))[0]
    AKTIV[g_slot].clear()
    if groesse:
        sv = op.befehl(0x02, banks, groesse)[:groesse]
        targets, mtimes = _seed_saves(sys_key, stem, sv, home=home)
        log(f"Spielstand vom Modul ({anzeige}): {groesse} Bytes -> {len(targets)} Ziele")
        AKTIV[g_slot].update(
            sys_key=sys_key,
            stem=stem,
            targets=[str(t) for t in targets],
            mtimes=mtimes,
            banks=banks,
            stand=sv,
            home=home,
        )
    cart_info = {
        "system": sys_key,
        "title": anzeige,
        "path": pfad,
        "sram_bytes": groesse,
        "inserted_at": int(time.time()),
    }
    _set_cartridge_status(cart_info, on_change=on_change)
    log("Modul spielbereit in Tandem:", anzeige, f"({sys_key})")


def abgleichen(op, g_slot):
    """Prüft alle Emulator-Speicherziele auf Änderungen (nach 3 s Ruhe) und schreibt aufs physische Modul zurück."""
    a = AKTIV.get(g_slot) or {}
    targets = a.get("targets") or []
    if not targets:
        return
    mtimes = a["mtimes"]
    changed_path = None
    newest_mtime = 0.0
    for zp in targets:
        if not os.path.isfile(zp):
            continue
        mt = os.path.getmtime(zp)
        if mt != mtimes.get(zp) and time.time() - mt >= 3.0 and mt > newest_mtime:
            newest_mtime = mt
            changed_path = zp
    if not changed_path:
        return
    mtimes[changed_path] = newest_mtime
    raw = open(changed_path, "rb").read()
    expected = len(a["stand"])
    # mGBA hängt teils 16/48 Byte RTC-Footer an 32KB-SRAM an
    neu = raw[:expected] if len(raw) in (expected, expected + 16, expected + 48) else raw
    if neu == a["stand"]:
        return
    if len(neu) != expected:
        log(f"Spielstand-Größe passt nicht ({len(neu)} statt {expected}) – nicht aufs Modul geschrieben")
        return
    bdir = backup_dir(a["sys_key"], home=a.get("home"))
    os.makedirs(bdir, exist_ok=True)
    modul_alt = op.befehl(0x02, a["banks"], expected)[:expected]
    schreiben(bdir / f"{a['stem']} vom Modul {time.strftime('%Y%m%d-%H%M%S')}.sav", modul_alt)
    if op.spielstand_schreiben(a["banks"], neu):
        a["stand"] = neu
        # Andere Emulatoren auf dem Thor direkt mitsynchronisieren
        for zp in targets:
            if zp != changed_path:
                schreiben(zp, neu)
                mtimes[zp] = os.path.getmtime(zp)
        log(f"Spielstand für {a['stem']} aufs echte Modul zurückgeschrieben & geprüft!")
    else:
        log("FEHLER: Spielstand auf dem Modul weicht nach dem Schreiben ab – Sicherung in modul-sicherung/")


def snes_laden(op, inf, root_dir, home=None, on_change=None):
    mdir = os.path.join(root_dir, "snes", "Modul")
    marke = f" [{inf['pruefsumme']:04x}].sfc"
    vorhanden = im_speicher(mdir, marke)
    if vorhanden:
        pfad = vorhanden[0]
        rom = open(pfad, "rb").read()
        anzeige = no_intro("sfc", f"{zlib.crc32(rom) & 0xFFFFFFFF:08x}") or titel_snes(rom).title()
        log("SNES aus Zwischenspeicher:", os.path.basename(pfad))
    else:
        t0 = time.time()
        rom = op.befehl(0x00, inf["banks"], 0)[:inf["banks"] * 65536]
        summe = sum(rom) & 0xFFFF
        log(f"SNES-ROM gelesen: {len(rom)} Bytes in {time.time() - t0:.1f}s (Summe {summe:04x}, Kopf {inf['pruefsumme']:04x})")
        if summe != inf["pruefsumme"]:
            if op.befehl(0x00, inf["banks"], 0)[:inf["banks"] * 65536] != rom:
                raise IOError("SNES-ROM zweimal unterschiedlich gelesen – Kontakte reinigen?")
        anzeige = (no_intro("sfc", f"{zlib.crc32(rom) & 0xFFFFFFFF:08x}") or titel_snes(rom).title()).replace("/", "-")
        pfad = schreiben(os.path.join(mdir, f"{anzeige} (Modul){marke}"), rom)
    ablegen_thor(op, "sfc", "snes", pfad, inf["banks"], sram_bytes(rom), anzeige, home=home, on_change=on_change)


def gba_laden(op, i, bank0, root_dir, home=None, on_change=None):
    if not 20 <= i[5] <= 25:
        raise IOError(f"GBA-ROM-Größe unbekannt ({i[5]})")
    groesse = 1 << i[5]
    code = bank0[0xAC:0xB0].decode("ascii", "replace")
    t = re.sub(r"[^A-Za-z0-9 '!&.-]", "", bank0[0xA0:0xAC].split(b"\0")[0].decode("ascii", "replace")).strip() or "Unbekannt"
    marke = f" [{code}-{bank0[0xBC]:02x}{bank0[0xBD]:02x}].gba"
    mdir = os.path.join(root_dir, "gba", "Modul")
    vorhanden = im_speicher(mdir, marke)
    if vorhanden:
        pfad = vorhanden[0]
        rom = open(pfad, "rb").read()
        log("GBA aus Zwischenspeicher:", os.path.basename(pfad))
    else:
        log(f"GBA-Modul {code}: lese {groesse >> 20} MB …")
        t0 = time.time()
        rom = op.befehl(0x00, groesse // 65536, 0)[:groesse]
        if len(rom) != groesse or rom[0xA0:0xC0] != bank0[0xA0:0xC0]:
            raise IOError("GBA-ROM unvollständig gelesen – Kontakte reinigen?")
        anzeige_tmp = (no_intro("gba", f"{zlib.crc32(rom) & 0xFFFFFFFF:08x}") or no_intro("gba", code) or t.title()).replace("/", "-")
        pfad = schreiben(os.path.join(mdir, f"{anzeige_tmp} (Modul){marke}"), rom)
        log(f"GBA-ROM gelesen in {time.time() - t0:.1f}s")
    anzeige = (no_intro("gba", f"{zlib.crc32(rom) & 0xFFFFFFFF:08x}") or no_intro("gba", code) or t.title()).replace("/", "-")
    ablegen_thor(op, "gb", "gba", pfad, groesse // 65536, 0, anzeige, home=home, on_change=on_change)


def gb_laden(op, i, root_dir, home=None, on_change=None):
    bank0 = op.befehl(0x00, 1, 0)[:65536]
    if not gb_kopf_ok(bank0):
        if len(bank0) > 0xBD and bank0[0xB2] == 0x96:
            gba_laden(op, i, bank0, root_dir, home=home, on_change=on_change)
        else:
            log("Modulkopf ungültig – Kontakte reinigen?")
        return
    groesse = 32768 << bank0[0x148]
    banks = max(1, groesse // 65536)
    soll = struct.unpack(">H", bank0[0x14E:0x150])[0]
    endung = "gbc" if bank0[0x143] in (0x80, 0xC0) else "gb"
    sys_key = "gbc" if endung == "gbc" else "gb"
    t = re.sub(r"[^A-Za-z0-9 '!&.-]", "", bank0[0x134:0x143].split(b"\0")[0].decode("ascii", "replace")).strip() or "Unbekannt"
    mdir = os.path.join(root_dir, sys_key, "Modul")
    marke = f" [{soll:04x}].{endung}"
    vorhanden = im_speicher(mdir, marke)
    if vorhanden:
        pfad = vorhanden[0]
        rom = open(pfad, "rb").read()
        log("GB/GBC aus Zwischenspeicher:", os.path.basename(pfad))
    else:
        t0 = time.time()
        rom = op.befehl(0x00, banks, 0)[:groesse]
        summe = (sum(rom) - rom[0x14E] - rom[0x14F]) & 0xFFFF
        if summe != soll and op.befehl(0x00, banks, 0)[:groesse] != rom:
            raise IOError("GB-ROM zweimal unterschiedlich gelesen – Kontakte reinigen?")
        anzeige_tmp = (no_intro(endung, f"{zlib.crc32(rom) & 0xFFFFFFFF:08x}") or t.title()).replace("/", "-")
        pfad = schreiben(os.path.join(mdir, f"{anzeige_tmp} (Modul){marke}"), rom)
        log(f"GB-ROM gelesen in {time.time() - t0:.1f}s")
    anzeige = (no_intro(endung, f"{zlib.crc32(rom) & 0xFFFFFFFF:08x}") or t.title()).replace("/", "-")
    typ = bank0[0x147]
    ram = 512 if typ in (0x05, 0x06) else GB_RAM.get(bank0[0x149], 0)
    ablegen_thor(op, "gb", sys_key, pfad, banks, ram, anzeige, home=home, on_change=on_change)


def ports_finden():
    gefunden = []
    for d in glob.glob("/sys/bus/usb/devices/*/idVendor"):
        u = os.path.dirname(d)
        try:
            pid = open(f"{u}/idProduct").read().strip()
            if open(d).read().strip() == VID and pid in GERAETE:
                t = glob.glob(f"{u}/*/tty/ttyACM*")
                if t:
                    gefunden.append(("/dev/" + os.path.basename(t[0]), GERAETE[pid]))
        except OSError:
            pass
    with _LOCK:
        STATUS["operators"] = [{"port": p, "name": g["name"], "sys": g["sys"]} for p, g in gefunden]
    return gefunden


def geraet(port, g, roots=(), home=None, on_change=None):
    letzte, op = None, None
    slot = g["endung"]
    try:
        op = Operator(port)
        log(g["name"], "verbunden an", port)
        while True:
            if slot == "sfc":
                inf = info_snes(op)
                kennung = inf and inf["kennung"]
            else:
                i = op.befehl(0x04)[:40]
                inf = kennung = (i[:6] + i[8:] if i[2] else None)
            if kennung != letzte:
                letzte = kennung
                AKTIV[slot].clear()
                if not inf:
                    log(g["name"], "Modul entnommen")
                    _set_cartridge_status(None, on_change=on_change)
                elif slot == "sfc":
                    snes_laden(op, inf, rom_root(roots), home=home, on_change=on_change)
                else:
                    time.sleep(1.0)
                    gb_laden(op, inf, rom_root(roots), home=home, on_change=on_change)
            elif inf:
                abgleichen(op, slot)
            time.sleep(1.0)
    except Exception as e:
        log(g["name"], "getrennt/Fehler:", e)
    finally:
        AKTIV[slot].clear()
        _set_cartridge_status(None, on_change=on_change)
        if op:
            try:
                op.close()
            except OSError:
                pass


def status():
    with _LOCK:
        return dict(STATUS)


def start_watcher(tandem=None, roots=(), home=None):
    selbsttest()
    r_list = tuple(roots or (tandem.library.roots if tandem else ()))

    def _on_change(cart):
        if not tandem:
            return
        tandem.library.scan()
        tandem.publish("library")
        if cart:
            tandem.publish("toast", {"text": f"Modulschacht: {cart['title']} ({cart['system'].upper()}) bereit!"})
        else:
            tandem.publish("toast", {"text": "Modulschacht: Modul entnommen."})

    def _loop():
        laufend = {}
        while True:
            for port, g in ports_finden():
                if port not in laufend or not laufend[port].is_alive():
                    t = threading.Thread(target=geraet, args=(port, g, r_list, home, _on_change), daemon=True)
                    laufend[port] = t
                    t.start()
            time.sleep(2.0)

    threading.Thread(target=_loop, daemon=True).start()


def selbsttest():
    assert paket(4)[-4:].hex() == "b3556b81"
    assert paket(0, 32, 0x8000)[-4:].hex() == "cf869157"
    assert paket(0, 8, 0x8000)[:8].hex() == "0000000008000080"


if __name__ == "__main__":
    if sys.argv[1:] == ["test"]:
        selbsttest()
        print("Selbsttest OK")
    else:
        selbsttest()
        print("Starte USB-C-Modulschacht-Daemon …")
        start_watcher()
        while True:
            time.sleep(60)
