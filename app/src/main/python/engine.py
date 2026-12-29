# SPDX-License-Identifier: GPL-3.0-or-later
"""Standalone CHIRP frontend with explicitly authorized UV-5R uploads."""
import builtins
import csv
import io
import os
import json
import time
import write_verification
from chirp import chirp_common
from chirp.drivers.uv5r import BaofengUV5RGeneric as BaofengUV5R

class AndroidSerial:
    def __init__(self, bridge, writable=False):
        self.writable = writable
        self.bridge = bridge
        self.timeout = 1.5
        self.baudrate = 9600
        self.parity = "N"
        self._ident_count = None
        self._ident_idle = False
        self._memory_started = False

    def write(self, data):
        if not isinstance(data, (bytes, bytearray)):
            raise TypeError("Expected bytes")
        # The first supported driver uses only single-byte handshake/ACK
        # commands and four-byte S(read) frames. Block write frames denied.
        if len(data) != 1 and not (len(data) == 4 and data[0] == 0x53) and not (self.writable and len(data) == 20 and data[0] == 0x58 and data[3] == 16):
            raise RuntimeError("Unauthorized serial frame")
        if len(data) == 4:
            self._memory_started = True
        if not self._memory_started and data == b"\x02":
            self._ident_count = 0
            self._ident_idle = False
        elif data == b"\x06" or self._memory_started:
            self._ident_count = None
            self._ident_idle = False
        self.bridge.writeHex(bytes(data).hex())
        return len(data)

    def read(self, count):
        if count <= 0:
            return b""
        timeout_ms = max(1, int(self.timeout * 1000))
        # The identity request can return 8 or 12 bytes. The tested radio
        # returns eight with a nonstandard final byte, so the upstream
        # driver probes four extra one-byte reads. Delimit the optional
        # tail by a short USB idle interval rather than four full serial
        # timeouts; do not fabricate any byte or modify the driver.
        optional_tail = self._ident_count is not None and self._ident_count >= 8
        if optional_tail and self._ident_idle:
            return b""
        if optional_tail:
            timeout_ms = min(timeout_ms, 80)
        data = bytes.fromhex(str(self.bridge.readHex(count, timeout_ms)))
        if self._ident_count is not None:
            self._ident_count += len(data)
            if optional_tail and not data:
                self._ident_idle = True
        return data

    def flush(self):
        pass

def read_uv5r(bridge, directory):
    # CHIRP's translation function is normally provided by its GUI.
    builtins._ = lambda text: text
    pipe = AndroidSerial(bridge)
    radio = BaofengUV5R(pipe)
    radio.pipe = pipe
    radio.status_fn = lambda s: bridge.report(int(s.cur), int(s.max), str(s.msg))
    radio.sync_in()
    image_path = os.path.join(directory, "original.img")
    radio.save_mmap(image_path)
    temp = os.path.join(directory, "memories.tmp")
    channels = 0
    with open(temp, "w", encoding="utf-8", newline="") as output:
        writer = csv.writer(output)
        writer.writerow(chirp_common.Memory.CSV_FORMAT)
        lo, hi = radio.get_features().memory_bounds
        for n in range(lo, hi + 1):
            memory = radio.get_memory(n)
            if not memory.empty:
                writer.writerow(memory.to_csv())
                channels += 1
    os.replace(temp, os.path.join(directory, "memories.csv"))
    return channels

def self_test():
    return BaofengUV5R.VENDOR + " " + BaofengUV5R.MODEL

def _memory_signature(mem):
    return (mem.name, mem.freq, mem.duplex,
            mem.offset if mem.duplex in ("+", "-", "split") else 0,
            chirp_common.split_tone_encode(mem), mem.mode, mem.skip, str(mem.power))


def _describe_memory(mem):
    if mem.empty:
        return "Empty slot"
    tx, rx = chirp_common.split_tone_encode(mem)
    return ("%s | %s MHz | %s | %s %s | TX tone %s | RX tone %s | %s | skip %s"
            % (mem.name or "(unnamed)", chirp_common.format_freq(mem.freq),
               mem.mode, mem.duplex or "simplex",
               chirp_common.format_freq(mem.offset) if mem.duplex in ("+", "-", "split") else "",
               "/".join(str(v) for v in tx if v is not None) or "none",
               "/".join(str(v) for v in rx if v is not None) or "none",
               mem.power, mem.skip or "none"))


def _parse_updates(text, radio, uppercase=True, deletions=(), default_low=False):
    reader = csv.DictReader(io.StringIO(text))
    if reader.fieldnames != chirp_common.Memory.CSV_FORMAT:
        raise ValueError("Expected HamSpot CHIRP CSV header")
    features = radio.get_features()
    lo, hi = features.memory_bounds
    updates = {}
    for row in reader:
        if None in row or any(v is None for v in row.values()):
            raise ValueError("Malformed CSV row")
        n = int(row["Location"])
        if not lo <= n <= hi or n in updates:
            raise ValueError("Invalid or duplicate memory %d" % n)
        m = chirp_common.Memory()
        m.number = n
        m.name = row["Name"]
        m.freq = chirp_common.parse_freq(row["Frequency"])
        m.duplex = row["Duplex"]
        m.offset = chirp_common.parse_freq(row["Offset"])
        m.tmode = row["Tone"]
        m.rtone = float(row["rToneFreq"])
        m.ctone = float(row["cToneFreq"])
        m.dtcs = int(row["DtcsCode"])
        m.dtcs_polarity = row["DtcsPolarity"]
        m.rx_dtcs = int(row["RxDtcsCode"])
        m.cross_mode = row["CrossMode"]
        m.mode = row["Mode"]
        m.tuning_step = float(row["TStep"])
        m.skip = row["Skip"]
        old = radio.get_memory(n)
        # UV-5R names are uppercase; retain unchanged radio names verbatim.
        if uppercase and (old.empty or m.name != old.name):
            m.name = m.name.upper()
        power = row["Power"].strip()
        if default_low and power in ("", "None"):
            m.power = old.power if not old.empty else next((p for p in features.valid_power_levels if str(p).lower()=="low"), None)
        else:
            m.power = next((p for p in features.valid_power_levels if str(p) == power), None) if power else (old.power if not old.empty else features.valid_power_levels[0])
        if m.power is None:
            raise ValueError("Memory %d: unsupported power %s" % (n, power))
        if not old.empty:
            m.extra = old.extra
        if m.freq % 10 or m.offset % 10:
            raise ValueError("Memory %d: frequencies must be representable in 10 Hz units" % n)
        if m.dtcs_polarity not in ("NN", "NR", "RN", "RR"):
            raise ValueError("Memory %d: invalid DCS polarity" % n)
        # Compare effective settings, not unused tone fields or tuning-step metadata.
        if not old.empty and _memory_signature(old) == _memory_signature(m):
            updates[n] = None
            continue
        if len(m.name) > features.valid_name_length or any(c not in features.valid_characters for c in m.name):
            raise ValueError("Memory %d: name %r must use at most %d supported characters" % (n, m.name, features.valid_name_length))
        problems = radio.validate_memory(m)
        if problems:
            raise ValueError("Memory %d: %s" % (n, "; ".join(map(str, problems))))
        updates[n] = m
    if set(updates) & set(deletions):
        raise ValueError("A memory cannot be edited and deleted in the same upload")
    if not updates and not deletions:
        raise ValueError("No memories to program")
    return {n: m for n, m in updates.items() if m is not None}


def write_uv5r(bridge, directory, text, deletion_text=""):
    builtins._ = lambda text: text
    radio = BaofengUV5R(AndroidSerial(bridge))
    radio.status_fn = lambda s: bridge.report(int(s.cur), int(s.max), str(s.msg))
    radio.sync_in()
    original = bytes(radio.get_mmap().get_packed())
    backup = os.path.join(directory, "original.img")
    with open(backup + ".tmp", "wb") as f:
        f.write(original)
        f.flush()
        os.fsync(f.fileno())
    os.replace(backup + ".tmp", backup)
    # Store the pre-write channel list as well as the original image.
    with open(os.path.join(directory, "memories.csv"), "w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(chirp_common.Memory.CSV_FORMAT)
        lo, hi = radio.get_features().memory_bounds
        for n in range(lo, hi + 1):
            m = radio.get_memory(n)
            if not m.empty:
                writer.writerow(m.to_csv())
    deletions = [int(x) for x in deletion_text.split(",") if x]
    lo, hi = radio.get_features().memory_bounds
    if len(set(deletions)) != len(deletions) or any(n < lo or n > hi for n in deletions):
        raise ValueError("Duplicate or out-of-range deletion")
    updates = _parse_updates(text, radio, deletions=deletions)
    review = []
    for n in deletions:
        old = radio.get_memory(n)
        if not old.empty:
            memory = old.dupe()
            memory.empty = True
            updates[n] = memory
    if not updates:
        return 0
    for n, memory in sorted(updates.items()):
        old = radio.get_memory(n)
        before = _describe_memory(old)
        radio.set_memory(memory)
        staged = radio.get_memory(n)
        if staged.empty != memory.empty or (not memory.empty and _memory_signature(staged) != _memory_signature(memory)):
            raise ValueError("Memory %d cannot be represented exactly by the radio" % n)
        review.append("Memory %d\nBefore: %s\nAfter: %s" % (n, before, _describe_memory(staged)))
    edited = bytes(radio.get_mmap().get_packed())
    allowed = {i for n in updates for base in (8, 0x1008)
               for i in range(base + n * 16, base + n * 16 + 16)}
    if len(original) != len(edited) or any(a != b and i not in allowed for i, (a, b) in enumerate(zip(original, edited))):
        raise RuntimeError("Unexpected changes outside requested channel slots")
    if original == edited:
        return 0
    radio.save_mmap(os.path.join(directory, "prepared.img"))
    bridge.report(0, 100, "Backup saved; waiting for review")
    if not bridge.confirmWrite("%d changed memories; full clone image will be sent. Unlisted channels retained.\n\n" % len(updates) + "\n\n".join(review)):
        return -1
    bridge.report(0, 100, "Uploading reviewed clone image")
    separate=_begin_baofeng_ble(bridge,directory,len(updates),"UV-5R")
    try:
        bridge.enableWrites(edited.hex())
        radio.pipe = AndroidSerial(bridge, writable=True)
        radio.sync_out()
    except BaseException:
        if separate and not bridge.hasAttemptedMemoryWrite():
            write_verification.mark_ble_not_started(directory)
        raise
    finally:
        bridge.disableWrites()
    _finish_baofeng_verification(directory,separate)
    return len(updates)

class UV17ReadSerial:
    """Exact UV-17Pro read protocol; never allows an EEPROM write frame."""
    def __init__(self, bridge, write_frames=()):
        self.write_frames = set(write_frames)
        self.pending_read = None
        self.protocol_error = None
        from chirp.drivers.baofeng_uv17Pro import UV17Pro
        self.bridge = bridge
        self.baudrate = UV17Pro.BAUD_RATE
        self.timeout = 1.5
        self.parity = "N"
        self.allowed_magic = set(UV17Pro._idents) | {m for m, _ in UV17Pro._magics}
        self.read_ranges = list(zip(UV17Pro.MEM_STARTS, UV17Pro.MEM_SIZES))

    def write(self, data):
        if not isinstance(data, (bytes, bytearray)):
            raise TypeError("Expected bytes")
        data = bytes(data)
        valid_read = False
        if len(data) == 4 and data[0] == 0x52 and data[3] == 0x40:
            addr = int.from_bytes(data[1:3], "big")
            valid_read = addr % 64 == 0 and any(start <= addr and addr + 64 <= start + size for start, size in self.read_ranges)
        if data not in self.allowed_magic and not valid_read and data not in self.write_frames:
            raise RuntimeError("UV-17R read-only: unauthorized serial frame")
        self.bridge.writeHex(data.hex())
        self.pending_read = data if valid_read else None
        self.write_frames.discard(data)
        return len(data)

    def read(self, count):
        if count <= 0:
            return b""
        result = bytes.fromhex(str(self.bridge.readHex(count, max(1, int(self.timeout * 1000)))))
        request = self.pending_read
        if request is not None:
            self.pending_read = None
            if count != 68 or len(result) != 68 or result[0] not in (0x52, 0x57) or result[1:4] != request[1:4]:
                self.protocol_error = (
                    "Corrupted UV-17R read at 0x%s: expected 64-byte block, got %d bytes, header %s. "
                    "Remove radio from charger, turn it off, reconnect cable, then power on and retry."
                    % (request[1:3].hex(), len(result), result[:4].hex() or "none"))
                raise RuntimeError(self.protocol_error)
        return result

    def reset_input_buffer(self):
        self.pending_read = None
        self.bridge.resetInput()

    def log(self, message):
        pass

    def flush(self):
        pass


def _checked_uv17_download(radio):
    try:
        radio.sync_in()
    except Exception as exc:
        if radio.pipe.protocol_error:
            raise RuntimeError(radio.pipe.protocol_error) from exc
        raise


def _save_uv17_backup(radio, directory):
    """Only publish a usable image and CSV after every memory decodes."""
    from chirp.drivers.baofeng_uv17Pro import UV17Pro
    if len(radio.get_mmap().get_packed()) != UV17Pro.MEM_TOTAL:
        raise RuntimeError("Unexpected UV-17R image length")
    provisional = os.path.join(directory, "unverified.img")
    radio.save_mmap(provisional)
    temp = os.path.join(directory, "memories.tmp")
    channels = 0
    try:
        with open(temp, "w", encoding="utf-8", newline="") as output:
            writer = csv.writer(output)
            writer.writerow(chirp_common.Memory.CSV_FORMAT)
            lo, hi = radio.get_features().memory_bounds
            for n in range(lo, hi + 1):
                try:
                    memory = radio.get_memory(n)
                    if not memory.empty:
                        writer.writerow(memory.to_csv())
                        channels += 1
                except Exception as exc:
                    raise ValueError("UV-17R download could not decode memory %d: %s. No upload attempted; reconnect and read again." % (n, exc)) from exc
        os.replace(temp, os.path.join(directory, "memories.csv"))
        os.replace(provisional, os.path.join(directory, "original.img"))
    finally:
        if os.path.isfile(temp):
            os.remove(temp)
    return channels


def read_uv17r(bridge, directory):
    from chirp.drivers.baofeng_uv17Pro import UV17Pro
    builtins._ = lambda text: text
    pipe = UV17ReadSerial(bridge)
    radio = UV17Pro(pipe)
    radio.pipe = pipe
    radio.status_fn = lambda s: bridge.report(int(s.cur), int(s.max), str(s.msg))
    _checked_uv17_download(radio)
    return _save_uv17_backup(radio, directory)


def write_uv17r(bridge, directory, text, deletion_text=""):
    """Program reviewed channel blocks only, with fresh backup and readback."""
    from chirp.drivers import baofeng_uv17Pro as driver
    from chirp.drivers import baofeng_common as bfc
    builtins._ = lambda text: text
    radio = driver.UV17Pro(UV17ReadSerial(bridge))
    radio.status_fn = lambda s: bridge.report(int(s.cur), int(s.max), str(s.msg))
    _checked_uv17_download(radio)
    original = bytes(radio.get_mmap().get_packed())
    _save_uv17_backup(radio, directory)
    lo, hi = radio.get_features().memory_bounds
    deletions = [int(x) for x in deletion_text.split(",") if x]
    if len(set(deletions)) != len(deletions) or any(n < lo or n > hi for n in deletions):
        raise ValueError("Duplicate or out-of-range deletion")
    updates = _parse_updates(text, radio, uppercase=False, deletions=deletions, default_low=True)
    for n in deletions:
        old = radio.get_memory(n)
        if not old.empty:
            m = old.dupe()
            m.empty = True
            updates[n] = m
    if not updates:
        return 0
    review = []
    for n, memory in sorted(updates.items()):
        old = radio.get_memory(n)
        start = (n - 1) * 32
        if not old.empty and not memory.empty:
            # Name-only edits must never touch other bytes. For changed RF
            # settings use CHIRP's common encoder on the existing record,
            # retaining reserved bits and existing per-channel extras.
            raw = radio._get_raw_memory(n)
            raw.name = memory.name.ljust(radio.get_features().valid_name_length, chr(255))
            if _memory_signature(old)[1:] != _memory_signature(memory)[1:]:
                radio.set_memory_common(memory, raw)
        else:
            radio.set_memory(memory)
        staged = radio.get_memory(n)
        if staged.empty != memory.empty or (not memory.empty and _memory_signature(staged) != _memory_signature(memory)):
            raise ValueError("Memory %d cannot be represented exactly by the radio" % n)
        review.append("Memory %d\nBefore: %s\nAfter: %s" % (n, _describe_memory(old), _describe_memory(staged)))
    edited = bytes(radio.get_mmap().get_packed())
    allowed = {i for n in updates for i in range((n-1)*32,n*32)}
    if len(edited) != len(original) or any(a != b and i not in allowed for i, (a,b) in enumerate(zip(original,edited))):
        raise RuntimeError("Unexpected change outside requested channel records")
    blocks = sorted({i//64*64 for i,(a,b) in enumerate(zip(original,edited)) if a!=b})
    if not blocks:
        return 0
    if any(addr<0 or addr+64>hi*32 for addr in blocks):
        raise RuntimeError("UV-17R write outside channel memory area")
    frames=[]
    for addr in blocks:
        payload=edited[addr:addr+64]
        wire=driver._crypt(radio._encrsym,payload) if radio._uses_encr else payload
        frames.append(radio._make_frame(b"W",addr,64,wire))
    radio.save_mmap(os.path.join(directory,"prepared.img"))
    bridge.report(0,100,"Backup saved; waiting for review")
    if not bridge.confirmWrite("%d changed memories; %d channel blocks. Unlisted channels retained.\n\n" % (len(updates),len(blocks))+"\n\n".join(review)):
        return -1
    separate=False
    try:
        radio.pipe=UV17ReadSerial(bridge,write_frames=frames)
        driver._do_ident(radio)
        # Check every target block before enabling any writes.
        for addr in blocks:
            bfc._rawsend(radio,radio._make_read_frame(addr,64))
            try:
                response=bfc._rawrecv(radio,68)
            except Exception as exc:
                if radio.pipe.protocol_error:
                    raise RuntimeError(radio.pipe.protocol_error) from exc
                raise
            live=driver._crypt(radio._encrsym,response[4:]) if radio._uses_encr else response[4:]
            if live!=original[addr:addr+64]:
                raise RuntimeError("UV-17R target block changed between reads. No upload attempted; read the radio again.")
        separate=_begin_baofeng_ble(bridge,directory,len(updates),"UV-17R")
        bridge.enableUV17Write(",".join(frame.hex() for frame in frames))
        for i,frame in enumerate(frames):
            bfc._rawsend(radio,frame)
            if bfc._rawrecv(radio,1)!=b"\x06":
                raise RuntimeError("Radio rejected channel block %d" % (i+1))
            bridge.report(i+1,len(frames),"Uploading reviewed channel blocks")
    except BaseException:
        if separate and not bridge.hasAttemptedMemoryWrite():
            write_verification.mark_ble_not_started(directory)
        raise
    finally:
        bridge.disableWrites()
    _finish_baofeng_verification(directory,separate)
    return len(updates)

def _begin_baofeng_ble(bridge,directory,changed,model):
    separate=hasattr(bridge,"requiresSeparateVerification") and bridge.requiresSeparateVerification()
    if separate:
        write_verification.begin_ble_upload(directory,str(bridge.verificationDeviceKey()),changed,model)
    return separate

def _finish_baofeng_verification(directory,separate):
    if separate:
        write_verification.mark_ble_acknowledged(directory)
    else:
        _defer_baofeng_verification(directory)

def _defer_baofeng_verification(directory):
    # These radios need a power cycle after upload. Persist acknowledgment
    # before closing USB; verification is a separate read-only operation.
    write_verification.save_report(os.path.join(directory,"verification.json"),
                                   {"state":"pending","reason":"Power cycle required before readback"})
