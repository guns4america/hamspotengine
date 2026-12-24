# SPDX-License-Identifier: GPL-3.0-or-later
import tempfile,unittest
from pathlib import Path
from chirp.drivers import ft4
from chirp import directory
import universal
from test_tdh8 import TDTransport

class FT65Transport(TDTransport):
    def writeDriverHex(self,hexdata,timeout):
        data=bytes.fromhex(hexdata)
        self.sent.append(data)
        if data==b"PROGRAM": reply=b"QX"
        elif data==b"\x02":reply=self.cls.id_str
        elif data==b"END":reply=b""
        elif len(data)==4 and data[:1]==b"R":
            addr=int.from_bytes(data[1:3],"big")
            body=data[1:]+self.raw[addr:addr+16]
            reply=b"W"+body+bytes([ft4.checkSum8(body)])
            if self.corruption:reply=reply[:-1]+bytes([reply[-1]^1])
        else:raise AssertionError("Unexpected FT-65 request "+data.hex())
        self.pending=data+reply+b"\x06"

class FT65Test(unittest.TestCase):
    def test_both_variants(self):
        for cls in (ft4.YaesuFT65RRadio,ft4.YaesuFT65ERadio):
            with self.subTest(cls=cls),tempfile.TemporaryDirectory() as folder:
                id=directory.get_driver(cls)
                b=FT65Transport(cls,Path("upstream/tests/images")/(id+".img"))
                n=universal.read_radio(b,folder,id,cls.VENDOR,cls.MODEL)
                self.assertEqual(n,len(list(universal.memory_rows(b.radio))))
                self.assertEqual(cls(str(Path(folder,"original.img"))).get_mmap().get_packed(),b.raw)
                self.assertEqual(sum(x[:1]==b"R" for x in b.sent),cls.numblocks)
                self.assertFalse(any(x[:1]==b"W" for x in b.sent))
                self.assertEqual(b.config[0][0],9600)
    def test_write_rejected(self):
        cls=ft4.YaesuFT65RRadio
        b=FT65Transport(cls,Path("upstream/tests/images/Yaesu_FT-65R.img"))
        with self.assertRaisesRegex(ValueError,"read frames only"):
            universal.SerialPipe(b,cls).write(b"W"+bytes(21))
        self.assertEqual(b.sent,[])
    def test_bad_checksum(self):
        cls=ft4.YaesuFT65RRadio
        b=FT65Transport(cls,Path("upstream/tests/images/Yaesu_FT-65R.img"),"bad")
        with tempfile.TemporaryDirectory() as folder:
            with self.assertRaises(Exception):universal.read_radio(b,folder,directory.get_driver(cls),cls.VENDOR,cls.MODEL)
            self.assertFalse(Path(folder,"original.img").exists())
