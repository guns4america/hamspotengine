# SPDX-License-Identifier: GPL-3.0-or-later
"""First guarded CHIRP driver-controlled upload: exact TD-H8, one name."""
import json
import pathlib
import time
import prepare
import universal
import write_verification

ROOT="TIDRADIO_TD-H8"
class ApprovedPipe(universal.SerialPipe):
    def __init__(self,bridge,cls,raw):
        super().__init__(bridge,cls)
        self.raw=raw
        self.next_addr=0
        self.ended=False
    def write(self,data):
        data=bytes(data)
        if data.startswith(b"W"):
            addr=self.next_addr
            payload=self.raw[addr+8:addr+40]
            expected=b"W"+addr.to_bytes(2,"big")+b"\x20"+payload+bytes([sum(payload)&255])
            if addr>=0x1f00 or data!=expected or self.ended:
                raise ValueError("Unexpected TD-H8 upload packet")
            self.bridge.writeDriverHex(data.hex(),2000)
            self.next_addr+=32
            return len(data)
        if data==b"E":
            if self.next_addr!=0x1f00 or self.ended:
                raise ValueError("Incomplete TD-H8 image transfer")
            self.bridge.writeDriverHex(data.hex(),2000)
            self.ended=True
            return 1
        return super().write(data)

def _copy_bytes(target,source):
    target.set_raw(source.get_raw())

def build_image(cls,base,staged_path,report,candidate):
    original=cls(str(base))
    staged=cls(str(staged_path))
    allowed={"Name","Frequency","Duplex","Offset","Tone","rToneFreq","cToneFreq","DtcsCode","DtcsPolarity","RxDtcsCode","CrossMode","Mode","Power","Skip"}
    for change in report["changes"]:
        n=change["memory"]
        fields=set(change["fields"])
        old,new=original._get_mem(n),staged._get_mem(n)
        if change["after"] is None or change["before"] is None:
            _copy_bytes(old,new)
            original._memobj.usedflags[n-1]=int(staged._memobj.usedflags[n-1])
            if change["after"] is not None:
                _copy_bytes(original._get_nam(n).name,staged._get_nam(n).name)
                original._memobj.scanadd[n-1]=int(staged._memobj.scanadd[n-1])
            continue
        if not fields<=allowed:
            raise ValueError("Unsupported TD-H8 changes: "+str(fields-allowed))
        if "Name" in fields: _copy_bytes(original._get_nam(n).name,staged._get_nam(n).name)
        if fields&{"Frequency","Duplex","Offset"}:
            _copy_bytes(old.rxfreq,new.rxfreq)
            _copy_bytes(old.txfreq,new.txfreq)
        if fields&{"Tone","rToneFreq","cToneFreq","DtcsCode","DtcsPolarity","RxDtcsCode","CrossMode"}:
            _copy_bytes(old.txtone,new.txtone)
            _copy_bytes(old.rxtone,new.rxtone)
        if "Mode" in fields: old.wide=int(new.wide)
        if "Power" in fields: old.lowpower=int(new.lowpower)
        if "Skip" in fields: original._memobj.scanadd[n-1]=int(staged._memobj.scanadd[n-1])
    raw=original.get_mmap().get_packed()
    if len(raw)!=7944 or raw[:8]!=cls.ident_mode:
        raise ValueError("Unexpected TD-H8 clone image format")
    original.save_mmap(str(candidate))
    verified=cls(str(candidate))
    if prepare._snapshot(verified)!=prepare._snapshot(staged):
        raise ValueError("Preserving unrelated channel data conflicts with reviewed edits")
    return verified,raw

def write_radio(bridge,folder,project,driver_id,vendor,model,deletion_text=""):
    if (driver_id,vendor,model)!=(ROOT,"TIDRADIO","TD-H8"):
        raise ValueError("Only exact normal-mode TD-H8 upload is enabled")
    deletions=[int(x) for x in deletion_text.split(",") if x]
    folder=pathlib.Path(folder)
    cls=prepare.select_radio(driver_id,vendor,model)
    universal.read_radio(bridge,str(folder),driver_id,vendor,model,True)
    base=folder/"original.img"
    report=json.loads(prepare.prepare_image(str(base),str(folder/"review"),project,driver_id,vendor,model,deletions))
    if not report["changed"]: return 0
    if report["warnings"]:
        raise ValueError("Resolve driver warnings before uploading: "+"; ".join(report["warnings"]))
    verified,raw=build_image(cls,base,folder/"review"/"prepared.img",report,folder/"upload.img")
    lines=["%d changed memories; %d preserved. Full clone image will be sent."%(report["changed"],report["preserved"])]
    for c in report["changes"]:
        lines.append("Memory %d%s: "%(c["memory"]," (DELETE)" if c["after"] is None else " (ADD)" if c["before"] is None else "")+"; ".join("%s %s -> %s"%(k,*v) for k,v in c["fields"].items()))
    if not bridge.confirmWrite("\n".join(lines)):
        return -1
    separate=hasattr(bridge,"requiresSeparateVerification") and bridge.requiresSeparateVerification()
    if separate:
        # Save the durable recovery marker before any memory packet can be sent.
        write_verification.begin_ble_upload(folder,str(bridge.verificationDeviceKey()),report["changed"])
    try:
        bridge.enableDriverUpload(raw.hex())
        pipe=ApprovedPipe(bridge,cls,raw)
        verified.pipe=pipe
        verified.status_fn=lambda s:bridge.report(int(s.cur),int(s.max),str(s.msg))
        verified.sync_out()
        if not pipe.ended: raise ValueError("Driver did not complete upload")
    except BaseException:
        if separate and not bridge.hasAttemptedMemoryWrite():
            write_verification.mark_ble_not_started(folder)
        raise
    finally:
        bridge.disableWrites()
    if separate:
        write_verification.mark_ble_acknowledged(folder)
        return report["changed"]
    state="pending"
    try:
        bridge.report(0,0,"Upload acknowledged; verifying fresh readback")
        time.sleep(1)
        bridge.resetInput()
        readback=folder/"readback"
        readback.mkdir()
        universal.read_radio(bridge,str(readback),driver_id,vendor,model,True)
        actual=cls(str(readback/"original.img"))
        state="verified" if actual.get_mmap().get_packed()==raw else "mismatch"
    except Exception:
        pass
    (folder/"verification.json").write_text(json.dumps({"state":state}),encoding="utf8")
    return report["changed"]
