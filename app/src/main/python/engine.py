# SPDX-License-Identifier: GPL-3.0-or-later
"""Standalone CHIRP read-only frontend. No radio upload API is exposed."""
import builtins
import csv
import io
import os
from chirp import chirp_common
from chirp.drivers.uv5r import BaofengUV5RGeneric as BaofengUV5R

class AndroidSerial:
    def __init__(self, bridge):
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
        if len(data) != 1 and not (len(data) == 4 and data[0] == 0x53):
            raise RuntimeError("Programming engine is read-only")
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
