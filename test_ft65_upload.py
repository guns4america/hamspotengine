# SPDX-License-Identifier: GPL-3.0-or-later
import csv, io, json, tempfile, unittest
from pathlib import Path
from chirp import chirp_common
from chirp.drivers import ft4
from test_ft65 import FT65Transport
import ft65_upload

CLS=ft4.YaesuFT65RRadio
FIXTURE=Path("upstream/tests/images/Yaesu_FT-65R.img")

class UploadTransport(FT65Transport):
    def __init__(self):
        super().__init__(CLS,FIXTURE)
        self.approve=True
        self.review=None
        self.approved_raw=None
        self.count=0
        self.changed_subtype=False
        self.bad_readback=False

    def confirmWrite(self,review):
        self.review=review
        return self.approve

    def enableFT65Upload(self,raw):
        assert self.approve and self.review
        self.approved_raw=bytes.fromhex(raw)

    def disableWrites(self):
        self.approved_raw=None

    def writeDriverHex(self,hexdata,timeout):
        data=bytes.fromhex(hexdata)
        if data.startswith(b"W"):
            assert self.approved_raw
            addr=int.from_bytes(data[1:3],"big")
            assert addr==16*(self.count+1)
            assert data[3]==16 and data[4:20]==self.approved_raw[addr:addr+16]
            assert data[20]==ft4.checkSum8(data[1:20]) and data[21]==6
            self.raw=self.raw[:addr]+data[4:20]+self.raw[addr+16:]
            self.count+=1
            self.sent.append(data)
            self.pending=data+b"\x06"
            return
        super().writeDriverHex(hexdata,timeout)
        if data==b"\x02" and self.approved_raw and self.changed_subtype:
            self.pending=data+self.cls.id_str[:-1]+b"\x03\x06"
        if self.count and self.bad_readback and data==b"R\x00\x10\x10":
            # Return a valid checksum, with a changed byte.
            body=self.pending[5:24]
            body=body[:3]+bytes([body[3]^1])+body[4:]
            self.pending=data+b"W"+body+bytes([ft4.checkSum8(body)])+b"\x06"

def csv_for(*mems):
    out=io.StringIO();w=csv.writer(out);w.writerow(chirp_common.Memory.CSV_FORMAT)
    for m in mems:w.writerow(m.to_csv())
    return out.getvalue()

class FT65UploadTests(unittest.TestCase):
    def setUp(self):
        self.b=UploadTransport()
        self.dir=tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.folder=Path(self.dir.name)

    def write(self,mems,deletes=""):
        return ft65_upload.write_radio(self.b,str(self.folder),csv_for(*mems),"Yaesu_FT-65R","Yaesu","FT-65R",deletes)

    def test_rename(self):
        m=self.b.radio.get_memory(1);m.name="LOCAL"
        old=self.b.raw
        self.assertEqual(self.write([m]),1)
        self.assertEqual(self.b.count,CLS.numblocks-1)
        self.assertEqual(old[:0x1000],self.b.raw[:0x1000])
        self.assertEqual(old[0x1008:],self.b.raw[0x1008:])
        self.assertEqual("verified",json.loads((self.folder/"verification.json").read_text())["state"])
        self.assertEqual(CLS(str(self.folder/"upload.img")).get_memory(1).name,"LOCAL")

    def test_add_update_delete(self):
        m=self.b.radio.get_memory(1);m.name="RPT";m.freq=146940000;m.duplex="-";m.offset=600000;m.tmode="Tone";m.rtone=100.0
        new=m.dupe();new.number=3;new.name="NEW";new.freq=443500000;new.duplex="+";new.offset=5000000
        self.assertEqual(self.write([m,new],"2"),3)
        r=CLS(str(self.folder/"upload.img"))
        self.assertEqual(r.get_memory(1).name,"RPT")
        self.assertEqual(r.get_memory(1).freq,146940000)
        self.assertEqual(r.get_memory(1).rtone,100.0)
        self.assertTrue(r.get_memory(2).empty)
        self.assertEqual(r.get_memory(3).freq,443500000)
        self.assertEqual(r.get_memory(3).duplex,"+")
        self.assertIn("DELETE",self.b.review)
        self.assertEqual("verified",json.loads((self.folder/"verification.json").read_text())["state"])

    def test_cancel(self):
        self.b.approve=False
        m=self.b.radio.get_memory(1);m.name="LOCAL"
        self.assertEqual(self.write([m]),-1)
        self.assertTrue((self.folder/"original.img").exists())
        self.assertEqual(self.b.count,0)

    def test_changed_subtype_blocks_upload(self):
        self.b.changed_subtype=True
        m=self.b.radio.get_memory(1);m.name="LOCAL"
        with self.assertRaisesRegex(ValueError,"subtype changed"):
            self.write([m])
        self.assertEqual(self.b.count,0)

    def test_conflicting_deletion_rejected(self):
        with self.assertRaises(ValueError):
            self.write([self.b.radio.get_memory(1)],"1")
        self.assertEqual(self.b.count,0)

    def test_bad_upload_packet_rejected(self):
        p=ft65_upload.ApprovedPipe(self.b,CLS,self.b.raw)
        with self.assertRaises(ValueError):p.write(b"W"+bytes(21))
        self.assertEqual(self.b.count,0)

    def test_readback_mismatch(self):
        self.b.bad_readback=True
        m=self.b.radio.get_memory(1);m.name="LOCAL"
        self.assertEqual(self.write([m]),1)
        self.assertEqual("mismatch",json.loads((self.folder/"verification.json").read_text())["state"])
