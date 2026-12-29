# SPDX-License-Identifier: GPL-3.0-or-later
"""Exercise the actual TD-H8 detect + download routine with upstream fixtures."""
import json,tempfile,unittest,csv,io
from pathlib import Path
from chirp import directory
from chirp.drivers import tdh8
import universal,prepare
from chirp import chirp_common

ROOT="TIDRADIO_TD-H8"
class TDTransport:
    def __init__(self,cls,path,corruption=None):
        self.cls=cls
        self.radio=cls(str(path))
        self.raw=self.radio.get_mmap().get_packed()
        self.pending=b""
        self.sent=[]
        self.config=[]
        self.corruption=corruption
        self.identified=False
    def configureSerial(self,*args):self.config.append(args)
    def setDtr(self,v):pass
    def setRts(self,v):pass
    def report(self,*args):pass
    def resetInput(self):self.pending=b""
    def resetOutput(self):pass
    def availableBytes(self):return len(self.pending)
    def readHex(self,count,timeout):
        out=self.pending[:count];self.pending=self.pending[count:];return out.hex()
    def writeDriverHex(self,hexdata,timeout):
        data=bytes.fromhex(hexdata);self.sent.append(data)
        if data in (tdh8.TD_H8,tdh8.TD_H8_G3):
            self.identified=data in self.cls._idents
            self.pending=b"\x06" if self.identified else b""
        elif data==b"\x02" and self.identified:self.pending=self.cls.ident_mode
        elif data==b"\x06" and self.identified:self.pending=b"\x06"
        elif len(data)==4 and data[0]==0x52 and self.identified:
            addr=int.from_bytes(data[1:3],"big");block=self.raw[8+addr:8+addr+32]
            assert len(block)==32
            self.pending=b"W"+data[1:]+block+bytes([sum(block)&255])
            if self.corruption=="short":self.pending=self.pending[:-1]
            if self.corruption=="header":self.pending=b"X"+self.pending[1:]
        else:raise AssertionError("Unexpected protocol packet: "+data.hex())

class TDH8Tests(unittest.TestCase):
    def bridge(self,cls=tdh8.TDH8_HAM,corruption=None):
        entry=next(e for e in universal.catalog() if e["id"]==directory.get_driver(cls))
        path=Path("upstream/tests/images")/(entry["id"]+".img")
        return TDTransport(cls,path,corruption)
    def test_family_real_download_and_exact_identity(self):
        for cls in (tdh8.TDH8,tdh8.TDH8_HAM,tdh8.TDH8_GMRS,tdh8.TDH8_3rd_Gen_HAM):
            with self.subTest(cls=cls.__name__),tempfile.TemporaryDirectory() as folder:
                bridge=self.bridge(cls)
                count=universal.read_radio(bridge,folder,ROOT,"TIDRADIO","TD-H8")
                identity=json.loads(Path(folder,"identity.json").read_text())
                self.assertEqual(identity["id"],directory.get_driver(cls))
                self.assertEqual(identity["requestedId"],ROOT)
                self.assertEqual(count,len(list(universal.memory_rows(bridge.radio))))
                self.assertEqual(cls(str(Path(folder,"original.img"))).get_mmap().get_packed(),bridge.raw)
                self.assertEqual(bridge.config[0],(38400,8,1.0,"N"))
                self.assertTrue(all(f[0]!=0x57 for f in bridge.sent))
    def test_exact_variant_does_not_switch_to_other_mode(self):
        with tempfile.TemporaryDirectory() as folder:
            with self.assertRaisesRegex(ValueError,"different model: TIDRADIO TD-H8-GMRS"):
                universal.read_radio(self.bridge(tdh8.TDH8_GMRS),folder,"TIDRADIO_TD-H8-HAM","TIDRADIO","TD-H8-HAM")
            self.assertFalse(Path(folder,"original.img").exists())
    def test_unrelated_and_no_fixture_variants_reject(self):
        entry=universal.selected_entry(ROOT,"TIDRADIO","TD-H8")
        for cls in (tdh8.TDH3,tdh8.TDH8_3rd_Gen,tdh8.TDH8_3rd_Gen_GMRS):
            with self.assertRaises(ValueError):universal.resolve_detected(entry,tdh8.TDH8,cls)
    def test_bad_block_never_published(self):
        for corrupt in ("short","header"):
            with tempfile.TemporaryDirectory() as folder:
                with self.assertRaises(Exception):universal.read_radio(self.bridge(corruption=corrupt),folder,ROOT,"TIDRADIO","TD-H8")
                self.assertFalse(Path(folder,"original.img").exists())
    def test_ble_serial_pipe_real_read_without_modem_pins(self):
        class BleFixture(TDTransport):
            def hasHardwareControlLines(self): return False
            def transportName(self): return "HamSpot Bluetooth LE"
            def setDtr(self, value):
                if value: raise ValueError("No DTR pin")
            def setRts(self, value):
                if value: raise ValueError("No RTS pin")
        original = self.bridge(tdh8.TDH8)
        b = BleFixture(tdh8.TDH8, Path("upstream/tests/images")/(ROOT+".img"))
        pipe = universal.SerialPipe(b,tdh8.TDH8)
        self.assertEqual(pipe.name, "HamSpot Bluetooth LE")
        self.assertFalse(pipe.dtr)
        self.assertFalse(pipe.rts)
        with self.assertRaisesRegex(ValueError, "No DTR"):
            pipe.dtr = True
        with self.assertRaisesRegex(ValueError, "No RTS"):
            pipe.rts = True
        with tempfile.TemporaryDirectory() as folder:
            count = universal.read_radio(b,folder,ROOT,"TIDRADIO","TD-H8")
            self.assertEqual(count,len(list(universal.memory_rows(original.radio))))
            self.assertEqual(tdh8.TDH8(str(Path(folder,"original.img"))).get_mmap().get_packed(),original.raw)
            self.assertTrue(all(f[0]!=0x57 for f in b.sent))
    def test_memory_write_frame_blocked(self):
        b=self.bridge()
        p=universal.SerialPipe(b,tdh8.TDH8)
        with self.assertRaisesRegex(ValueError,"read frames only"):
            p.write(b"W\x00\x00\x20"+bytes(33))
        self.assertEqual(b.sent,[])
    def test_detected_ham_backup_can_prepare_offline(self):
        with tempfile.TemporaryDirectory() as folder:
            b=self.bridge()
            universal.read_radio(b,folder,ROOT,"TIDRADIO","TD-H8")
            rows=list(universal.memory_rows(b.radio))
            row=list(rows[0]);row[1]="TESTH8"
            out=io.StringIO();w=csv.writer(out);w.writerow(chirp_common.Memory.CSV_FORMAT);w.writerow(row)
            result=json.loads(prepare.prepare_image(str(Path(folder,"original.img")),str(Path(folder,"prep")),out.getvalue(),"TIDRADIO_TD-H8-HAM","TIDRADIO","TD-H8-HAM"))
            self.assertEqual(result["changed"],1)
            self.assertFalse(result["uploadAllowed"])