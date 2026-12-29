# SPDX-License-Identifier: GPL-3.0-or-later
import csv, io, json, tempfile, unittest
from pathlib import Path
from chirp import chirp_common, memmap
import nicfw880 as n
import nicfw_upload as u
import universal, write_verification
from test_nicfw880 import Bridge

def project(data, changes=None):
    radio=n.NicFW880(memmap.MemoryMapBytes(bytes(data)))
    output=io.StringIO()
    w=csv.writer(output)
    fields=chirp_common.Memory.CSV_FORMAT
    w.writerow(fields)
    for m in universal.memory_rows(radio):
        row=dict(zip(fields,m))
        if int(row["Location"])==1:
            row.update(changes or {})
        w.writerow([row[k] for k in fields])
    return output.getvalue()

class WriteBridge(Bridge):
    def __init__(self,bad_ack=False,approved=True):
        super().__init__()
        self.gated=False
        self.bad_ack=bad_ack
        self.approved=approved
        self.write_count=0
        self.final=[]
    def confirmWrite(self,review):
        self.review=review
        return self.approved
    def enableNicfwUpload(self,original,staged):
        assert bytes.fromhex(original)==self.data
        self.gated=True
        self.staged=bytes.fromhex(staged)
    def disableWrites(self):
        self.gated=False
    def writeDriverHex(self,h,*args):
        b=bytes.fromhex(h)
        if b[:2]==b"\xaa\x40":
            assert self.gated
            address=int.from_bytes(b[2:6],"little")
            i=address-n.START
            assert i==self.write_count*n.BLOCK
            assert b==u.write_frame(address,self.staged[i:i+n.BLOCK])
            self.write_count+=1
            self.data[i:i+n.BLOCK]=b[6:-1]
            self.pending.extend(b"\0\0" if self.bad_ack else b"\xaa\x40")
        elif b in (b"\xaa\x48",b"\xaa\x50"):
            assert self.gated and self.write_count==488
            self.final.append(b)
            self.pending.extend(b)
        else:
            super().writeDriverHex(h,*args)

class UploadTests(unittest.TestCase):
    def test_prepared_image_preserves_every_other_byte(self):
        d=bytes(Bridge().data)
        staged,changes=u.prepare_channels(d,project(d,{"Name":"Test70T"}))
        self.assertEqual(len(changes),1)
        self.assertEqual(changes[0][0],1)
        self.assertEqual(sum(a!=b for a,b in zip(d,staged)),1)
        self.assertEqual(staged[4*n.RECORD+32+6],ord("T"))

    def test_supported_edits(self):
        d=bytes(Bridge().data)
        staged,changes=u.prepare_channels(d,project(d,{"Frequency":"145.625","Duplex":"-","Offset":"0.600","Tone":"Cross","CrossMode":"Tone->Tone","rToneFreq":"100.0","cToneFreq":"88.5","Mode":"NFM"}))
        o=4*n.RECORD
        import struct
        self.assertEqual(struct.unpack_from("<II",staged,o),(14562500,14502500))
        self.assertEqual(struct.unpack_from("<HH",staged,o+12),(885,1000))
        self.assertEqual(staged[o+18:o+20],bytes((0,1)))
        self.assertEqual(staged[o+20:o+32],d[o+20:o+32])
        self.assertEqual(staged[:o]+staged[o+62:],d[:o]+d[o+62:])
        self.assertEqual(len(changes),1)

    def test_creation_and_deletion(self):
        d=bytes(Bridge().data)
        new=project(d,{"Location":"2","Name":"NEW","Mode":"FM","Power":"","Frequency":"446.025","Duplex":"","Offset":"0","Tone":""})
        staged,changes=u.prepare_channels(d,new,"1")
        self.assertEqual(len(changes),2)
        o=4*n.RECORD
        self.assertEqual(staged[o:o+8],bytes(8))
        self.assertEqual(staged[o+24:o+26],bytes(2))
        self.assertEqual(staged[o+8:o+24],d[o+8:o+24])
        self.assertEqual(staged[o+26:o+62],d[o+26:o+62])
        radio=n.NicFW880(memmap.MemoryMapBytes(staged))
        self.assertTrue(radio.get_memory(1).empty)
        self.assertEqual(radio.get_memory(2).name,"NEW")
        self.assertEqual(radio.get_memory(2).freq,446025000)

    def test_reject_unsupported_changes(self):
        d=bytes(Bridge().data)
        for k,v in [("Frequency","950.555"),("Mode","AM"),("Tone","DTCS"),("Power","3.0W"),("TStep","5.0"),("Skip","S"),("Name","bad\nname")]:
            with self.subTest(k=k),self.assertRaises(ValueError):
                u.prepare_channels(d,project(d,{k:v}))
        with self.assertRaises(ValueError):
            u.prepare_channels(d,project(d),"1")

    def test_write_and_readback(self):
        b=WriteBridge()
        p=project(b.data,{"Name":"Test70T"})
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            write=root/"001";write.mkdir()
            self.assertEqual(u.write_radio(b,write,p,*u.DRIVER),1)
            self.assertEqual(b.write_count,488)
            self.assertEqual(b.final,[b"\xaa\x48",b"\xaa\x50"])
            self.assertFalse(b.gated)
            self.assertEqual(json.loads((write/"verification.json").read_text())["state"],"pending")
            fresh=root/"002";fresh.mkdir()
            universal.read_radio(b,str(fresh),*u.DRIVER)
            self.assertEqual(write_verification.compare_pending(u.DRIVER[2],fresh),"verified")
            self.assertEqual(json.loads((write/"verification.json").read_text())["state"],"verified")

    def test_bad_ack_aborts_before_finalizing(self):
        b=WriteBridge(bad_ack=True)
        with tempfile.TemporaryDirectory() as folder:
            target=Path(folder)/"001";target.mkdir()
            with self.assertRaisesRegex(Exception,"ACK missing"):
                u.write_radio(b,target,project(b.data,{"Name":"Test70T"}),*u.DRIVER)
            self.assertEqual(b.write_count,1)
            self.assertEqual(b.final,[])
            self.assertFalse(b.gated)
            self.assertFalse(json.loads((target/"verification.json").read_text())["acknowledged"])

    def test_cancel_no_write(self):
        b=WriteBridge(approved=False)
        with tempfile.TemporaryDirectory() as folder:
            target=Path(folder)/"001";target.mkdir()
            self.assertEqual(u.write_radio(b,target,project(b.data,{"Name":"Test70T"}),*u.DRIVER),-1)
            self.assertEqual(b.write_count,0)
            self.assertTrue((target/"original.img").exists())

if __name__=="__main__": unittest.main()
