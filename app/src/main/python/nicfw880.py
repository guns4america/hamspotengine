# SPDX-License-Identifier: GPL-3.0-or-later
"""HamSpot native nicFW880 5.18.07 interoperability driver.

Derived from a USB capture of RMS 5.18.05 reading a UV-98 and an
independent CHIRP CSV export. No firmware, calibration or write commands.
"""
import struct
import time
from chirp import chirp_common, directory, errors, memmap

START = 0x50200
END = 0x5F600
BLOCK = 128
RECORD = 62
BAUD = 76800
HELLO = b"\xaa\x70" + struct.pack("<I", BAUD) + b"\x00"
ACK = b"\xaa\x70"

def read_exact(pipe, n):
    out = bytearray()
    deadline = time.monotonic() + 3
    while len(out) < n and time.monotonic() < deadline:
        data = pipe.read(n - len(out))
        if not data:
            break
        out.extend(data)
    if len(out) != n:
        raise errors.RadioError("nicFW: incomplete response (%d/%d bytes)" % (len(out), n))
    return bytes(out)

def decode_block(frame, address):
    prefix = b"\xaa\x30" + struct.pack("<I", address)
    if len(frame) != BLOCK + 7 or frame[:6] != prefix:
        raise errors.RadioError("nicFW: wrong block response at 0x%X" % address)
    if sum(frame[2:-1]) & 255 != frame[-1]:
        raise errors.RadioError("nicFW: checksum failed at 0x%X" % address)
    return frame[6:-1]

@directory.register
class NicFW880(chirp_common.CloneModeRadio):
    VENDOR = "iRadio"
    MODEL = "UV-98 (nicFW880)"
    BAUD_RATE = 38400
    WANTS_DTR = False
    WANTS_RTS = False
    _memsize = END - START

    @classmethod
    def get_prompts(cls):
        p = chirp_common.RadioPrompts()
        p.pre_download = ("USB only. For nicFW880 5.18.07, not stock firmware. "
                          "Power cycle the radio before reading; close RMS. "
                          "Channel read and experimental reviewed channel upload through HamSpot.")
        return p

    def get_features(self):
        f = chirp_common.RadioFeatures()
        f.memory_bounds = (1, 999)
        f.valid_name_length = 30
        f.valid_characters = chirp_common.CHARSET_ASCII
        f.valid_modes = ["FM", "NFM", "Auto"]
        f.valid_duplexes = ["", "+", "-", "split", "off"]
        f.valid_tmodes = ["", "Tone", "TSQL", "Cross"]
        f.valid_cross_modes = ["Tone->Tone", "->Tone", "Tone->"]
        f.has_dtcs = False
        f.has_rx_dtcs = False
        f.has_dtcs_polarity = False
        f.valid_tuning_steps = [12.5]
        f.has_tuning_step = False
        f.valid_power_levels = []
        f.valid_bands = []
        f.has_bank = False
        f.has_settings = False
        f.has_comment = False
        return f

    def sync_in(self):
        p = self.pipe
        if hasattr(p, "bridge") and hasattr(p.bridge, "hasHardwareControlLines") and not p.bridge.hasHardwareControlLines():
            raise errors.RadioError("nicFW preview requires a USB programming cable")
        p.baudrate = self.BAUD_RATE
        p.timeout = 1.5
        p.reset_input_buffer()
        p.write(HELLO)
        if read_exact(p, 2) != ACK:
            raise errors.RadioError("nicFW: baud handshake rejected")
        p.baudrate = BAUD
        if read_exact(p, 2) != ACK:
            raise errors.RadioError("nicFW: second baud acknowledgement missing")
        data = bytearray()
        for address in range(START, END, BLOCK):
            p.write(b"\xaa\x30" + struct.pack("<I", address) + b"\x00")
            data.extend(decode_block(read_exact(p, BLOCK+7), address))
            s = chirp_common.Status()
            s.cur, s.max, s.msg = len(data), self._memsize, "Reading nicFW channel memory"
            self.status_fn(s)
        self._mmap = memmap.MemoryMapBytes(bytes(data))
        self.process_mmap()

    def process_mmap(self):
        if len(self._mmap.get_packed()) != self._memsize:
            raise errors.RadioError("nicFW: invalid channel image length")

    def sync_out(self):
        raise errors.RadioError("nicFW writes are not supported")

    def get_memory(self, number):
        if not 1 <= number <= 999:
            raise errors.InvalidMemoryLocation(number)
        start = (number + 3) * RECORD
        raw = self._mmap.get_packed()[start:start+RECORD]
        m = chirp_common.Memory(number)
        rx, tx = struct.unpack_from("<II", raw)
        if rx in (0, 0xffffffff):
            m.empty = True
            return m
        m.name = raw[32:62].decode("ascii", errors="replace").strip(" \x00\ufffd")
        m.freq = rx * 10
        if tx in (0, 0xffffffff):
            m.duplex = "off"
        elif tx != rx:
            m.duplex = "+" if tx > rx else "-"
            m.offset = abs(tx - rx) * 10
        else:
            m.offset = 0
        m.tuning_step = 12.5
        modes = {(0, 0): "FM", (0, 1): "NFM", (3, 2): "Auto"}
        m.mode = modes.get(tuple(raw[18:20]), "Auto")
        watts = {3: 3, 6: 10}.get(raw[21])
        m.power = chirp_common.PowerLevel(f"{watts}.0W", watts=watts) if watts else None
        rx_tone, tx_tone = struct.unpack_from("<HH", raw, 12)
        def tone(v):
            if v / 10 in chirp_common.TONES:
                return ("Tone", v / 10, None)
            return ("", None, None)
        chirp_common.split_tone_decode(m, tone(tx_tone), tone(rx_tone))
        if tone(tx_tone)[0]: m.rtone = tx_tone / 10
        if tone(rx_tone)[0]: m.ctone = rx_tone / 10
        if tuple(raw[18:20]) not in modes:
            m.comment = "Unverified nicFW modulation/bandwidth; raw backup preserved"
        if rx_tone == tx_tone == 0xffff:
            m.tmode = "DTCS"
            m.dtcs = m.rx_dtcs = 777
            m.dtcs_polarity = "RR"
            m.comment = "Unverified nicFW tone encoding; raw backup preserved"
        elif any(v and v/10 not in chirp_common.TONES for v in (rx_tone,tx_tone)):
            m.comment = "Unverified nicFW tone encoding; raw backup preserved"
        return m
