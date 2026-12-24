# SPDX-License-Identifier: GPL-3.0-or-later
"""Reviewed FT-65R clone upload with independent packet and image guards."""
import json
from pathlib import Path
import time
import csv
import io
from chirp.drivers import ft4
from chirp import chirp_common
import prepare
import universal

DRIVER="Yaesu_FT-65R"
IMAGE_SIZE=0x2150

class ApprovedPipe(universal.SerialPipe):
    def __init__(self, bridge, cls, raw):
        super().__init__(bridge, cls)
        self.raw=raw
        self.next_addr=16
        self.ended=False

    def write(self,data):
        data=bytes(data)
        if data.startswith(b"W"):
            addr=self.next_addr
            body=addr.to_bytes(2,"big")+b"\x10"+self.raw[addr:addr+16]
            expected=b"W"+body+bytes([ft4.checkSum8(body)])+b"\x06"
            if self.ended or addr>=IMAGE_SIZE or data!=expected:
                raise ValueError("FT-65R packet differs from reviewed clone image")
            self.bridge.writeDriverHex(data.hex(),max(1,int((self.write_timeout or 2)*1000)))
            self.next_addr+=16
            return len(data)
        if data==b"END" and self.next_addr!=16:
            if self.next_addr!=IMAGE_SIZE or self.ended:
                raise ValueError("Incomplete FT-65R clone upload")
            self.ended=True
        return super().write(data)

def build_image(cls,base,staged_path,report,output):
    original=cls(str(base))
    staged=cls(str(staged_path))
    if original.subtype!=staged.subtype:
        raise ValueError("FT-65R subtype changed during preparation")
    before=bytes(original.get_mmap().get_packed())
    changed={c["memory"] for c in report["changes"]}
    for c in report["changes"]:
        n=c["memory"]
        idx=n-1
        old,new=original._memobj.memory[idx],staged._memobj.memory[idx]
        fields=set(c["fields"])
        if c["after"] is None:
            ft4.store_bit(original._memobj.enable,idx,False)
            continue
        if c["before"] is None:
            old.set_raw(new.get_raw())
            original._memobj.names[idx].set_raw(staged._memobj.names[idx].get_raw())
            original._memobj.txfreqs[idx].set_raw(staged._memobj.txfreqs[idx].get_raw())
            ft4.store_bit(original._memobj.enable,idx,True)
            ft4.store_bit(original._memobj.scan,idx,ft4.retrieve_bit(staged._memobj.scan,idx))
            continue
        if "Name" in fields:
            original._memobj.names[idx].set_raw(staged._memobj.names[idx].get_raw())
        if "Skip" in fields:
            ft4.store_bit(original._memobj.scan,idx,ft4.retrieve_bit(staged._memobj.scan,idx))
        if fields-{"Name","Skip"}:
            unknown=(int(old.unused),int(old.unknown1),int(old.unknown2))
            old.set_raw(new.get_raw())
            old.unused,old.unknown1,old.unknown2=unknown
            if fields&{"Frequency","Duplex","Offset"}:
                original._memobj.txfreqs[idx].set_raw(staged._memobj.txfreqs[idx].get_raw())
    raw=bytes(original.get_mmap().get_packed())
    allowed=set()
    bits={}
    for n in changed:
        idx=n-1
        for base_addr,width in ((0x10,16),(0x1000,8),(0x1700,4)):
            allowed.update(range(base_addr+idx*width,base_addr+(idx+1)*width))
        for base_addr in (0xe50,0xe70):
            off=base_addr+idx//8
            bits[off]=bits.get(off,0)|(1<<(idx%8))
    if len(raw)!=IMAGE_SIZE or len(before)!=IMAGE_SIZE:
        raise ValueError("Unexpected FT-65R clone size")
    for i,(a,b) in enumerate(zip(before,raw)):
        if i not in allowed and (a^b)&~bits.get(i,0):
            raise ValueError("Unexpected change outside reviewed FT-65R memory fields")
    original.save_mmap(str(output))
    verified=cls(str(output))
    if prepare._snapshot(verified)!=prepare._snapshot(staged):
        raise ValueError("Preserving unrelated FT-65R data conflicts with reviewed edits")
    return verified,raw

def write_radio(bridge,folder,project,driver_id,vendor,model,deletion_text=""):
    if (driver_id,vendor,model)!=(DRIVER,"Yaesu","FT-65R"):
        raise ValueError("Only exact FT-65R upload is enabled")
    deletions=[int(x) for x in deletion_text.split(",") if x]
    for row in csv.DictReader(io.StringIO(project)):
        tone=row.get("Tone","")
        if (tone=="DTCS" or tone=="Cross" and "DTCS" in row.get("CrossMode","")) and row.get("DtcsPolarity","NN")!="NN":
            raise ValueError("FT-65R does not support reversed DCS polarity")
    folder=Path(folder)
    cls=prepare.select_radio(driver_id,vendor,model)
    universal.read_radio(bridge,str(folder),driver_id,vendor,model,True)
    base=folder/"original.img"
    report=json.loads(prepare.prepare_image(str(base),str(folder/"review"),project,driver_id,vendor,model,deletions))
    if not report["changed"]:return 0
    if report["warnings"]:
        raise ValueError("Resolve FT-65R driver warnings before uploading: "+"; ".join(report["warnings"]))
    verified,raw=build_image(cls,base,folder/"review"/"prepared.img",report,folder/"upload.img")
    lines=["%d changed memories; %d preserved. Full clone image will be sent."%(report["changed"],report["preserved"])]
    for c in report["changes"]:
        lines.append("Memory %d%s: "%(c["memory"]," (DELETE)" if c["after"] is None else " (ADD)" if c["before"] is None else "")+"; ".join("%s %s -> %s"%(k,*v) for k,v in c["fields"].items()))
    if not bridge.confirmWrite("\n".join(lines)):return -1
    subtype=verified.subtype
    bridge.enableFT65Upload(raw.hex())
    try:
        # Use CHIRP's exact clone handshake, checksum/echo/ACK handling and
        # official block sequence (skip the radio identity block at 0).
        pipe=ApprovedPipe(bridge,cls,raw)
        verified.pipe=pipe
        status=ft4.startcomms(verified,ft4.COMM_DIRECTION_TO)
        if verified.subtype!=subtype:
            raise ValueError("FT-65R regional subtype changed; no upload attempted")
        for i in range(1,verified.numblocks):
            ft4.putblock(pipe,16*i,raw[16*i:16*(i+1)])
            bridge.report(i,verified.numblocks,"Uploading reviewed FT-65R clone image")
        ft4.sendcmd(pipe,b"END",0)
        if not pipe.ended:raise ValueError("FT-65R clone upload did not finish")
    finally:
        bridge.disableWrites()
    state="pending"
    try:
        bridge.report(0,0,"Upload acknowledged; verifying fresh readback")
        time.sleep(1)
        bridge.resetInput()
        readback=folder/"readback"
        readback.mkdir()
        universal.read_radio(bridge,str(readback),driver_id,vendor,model,True)
        actual=cls(str(readback/"original.img"))
        state="verified" if actual.subtype==subtype and bytes(actual.get_mmap().get_packed())==raw else "mismatch"
    except Exception:
        pass
    (folder/"verification.json").write_text(json.dumps({"state":state}),encoding="utf8")
    return report["changed"]
