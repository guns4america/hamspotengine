# SPDX-License-Identifier: GPL-3.0-or-later
"""USB nicFW880 channel programming preview derived from RMS capture.

The generic CHIRP driver remains read-only; only this reviewed path can
send the observed full-channel-area upload and final acknowledgements.
"""
import csv
import io
import struct
from decimal import Decimal, InvalidOperation
from pathlib import Path

from chirp import chirp_common, errors, memmap
import nicfw880 as n
import universal
import write_verification as verify

DRIVER = ("iRadio_UV-98_nicFW880", "iRadio", "UV-98 (nicFW880)")
NUMERIC = {"Frequency", "Offset", "rToneFreq", "cToneFreq",
           "DtcsCode", "RxDtcsCode", "TStep"}

def raw_image(path):
    return chirp_common.CloneModeRadio._strip_metadata(Path(path).read_bytes())[0]

def _same(key, proposed, before):
    if key in NUMERIC:
        try:
            return Decimal(proposed) == Decimal(before)
        except InvalidOperation:
            return False
    return proposed == before

MODES = {"FM": (0,0), "NFM": (0,1), "Auto": (3,2)}
# Observed RMS fresh-channel defaults: low power, automatic bandwidth,
# untouched group/settings fields. Physical validation required.
TEMPLATE = bytes.fromhex("00 00 00 00 00 00 00 00 00 00 03 02 00 03 00 00 c6 ab 00 ff ff ff ff ff")
TONE_KEYS = ("Tone","rToneFreq","cToneFreq","CrossMode","DtcsCode","RxDtcsCode","DtcsPolarity")
FREQ_KEYS = ("Frequency","Duplex","Offset")

def freq_units(value):
    d=Decimal(value)*100000
    if not d.is_finite() or d != d.to_integral_value():
        raise ValueError("Frequency must be aligned to 10 Hz")
    return int(d)

def approved_freq(v):
    # Conservative preview limits for newly edited VHF/UHF frequencies.
    return 13600000 <= v <= 17400000 or 40000000 <= v <= 48000000

def requested_frequencies(row):
    rx=freq_units(row["Frequency"])
    duplex=row["Duplex"]
    if duplex=="": tx=rx
    elif duplex=="+": tx=rx+freq_units(row["Offset"])
    elif duplex=="-": tx=rx-freq_units(row["Offset"])
    elif duplex=="split": tx=freq_units(row["Offset"])
    else: raise ValueError("Changing to receive-only is not yet verified")
    if not approved_freq(rx) or not approved_freq(tx):
        raise ValueError("New/changed frequencies must be in preview VHF/UHF ranges (136-174 or 400-480 MHz)")
    return rx,tx

def tone_value(value):
    d=Decimal(value)
    if not d.is_finite() or float(d) not in chirp_common.TONES:
        raise ValueError("Use standard CTCSS tones")
    return int(d*10)

def requested_tones(row):
    mode=row["Tone"]
    if not mode: return 0,0
    if mode=="Tone": return 0,tone_value(row["rToneFreq"])
    if mode=="TSQL":
        t=tone_value(row["cToneFreq"]); return t,t
    if mode=="Cross" and row["CrossMode"] in ("Tone->Tone","->Tone","Tone->"):
        tx,rx=row["CrossMode"].split("->")
        return tone_value(row["cToneFreq"]) if rx else 0,tone_value(row["rToneFreq"]) if tx else 0
    raise ValueError("DCS and other unverified tone modes cannot be written")

def prepare_channels(original, project, deletion_text=""):
    if len(original) != n.END-n.START:
        raise ValueError("Invalid nicFW channel image")
    radio=n.NicFW880(memmap.MemoryMapBytes(original))
    reader=csv.DictReader(io.StringIO(project))
    if reader.fieldnames != chirp_common.Memory.CSV_FORMAT:
        raise ValueError("Expected HamSpot CHIRP CSV header")
    deletes=[int(x) for x in deletion_text.split(",") if x]
    if len(set(deletes))!=len(deletes) or any(not 1<=x<=999 for x in deletes):
        raise ValueError("Invalid or duplicate deletion slot")
    image=bytearray(original); seen=set(); changes=[]
    for row in reader:
        if None in row or any(v is None for v in row.values()):
            raise ValueError("Malformed memory row")
        slot=int(row["Location"])
        if not 1<=slot<=999 or slot in seen or slot in deletes:
            raise ValueError("Duplicate, invalid or explicitly deleted project slot")
        seen.add(slot)
        old=radio.get_memory(slot)
        base=dict(zip(chirp_common.Memory.CSV_FORMAT,old.to_csv()))
        start=(slot+3)*n.RECORD
        raw=original[start:start+n.RECORD]
        record=bytearray(raw if not old.empty else bytes(8)+TEMPLATE+b" "*30)
        name=row["Name"]
        if name!=name.strip() or len(name)>30 or any(not 32<=ord(c)<=126 for c in name):
            raise ValueError(f"Memory {slot}: invalid name (up to 30 printable ASCII characters)")
        def changed(keys): return any(not _same(k,row[k],base[k]) for k in keys)
        try:
            if old.empty or changed(FREQ_KEYS):
                struct.pack_into("<II",record,0,*requested_frequencies(row))
            if old.empty or changed(TONE_KEYS):
                old_tones=struct.unpack_from("<HH",raw,12)
                if not old.empty and any(v and v/10 not in chirp_common.TONES for v in old_tones):
                    raise ValueError("Existing unverified tone encoding must be preserved")
                struct.pack_into("<HH",record,12,*requested_tones(row))
            if old.empty or changed(("Mode",)):
                if row["Mode"] not in MODES or (not old.empty and tuple(raw[18:20]) not in MODES.values()):
                    raise ValueError("Modulation/bandwidth change is not verified")
                record[18:20]=bytes(MODES[row["Mode"]])
            if old.empty:
                if row["Power"] not in ("","None","3.0W","3W") or Decimal(row["TStep"])!=Decimal("12.5") or row["Skip"]:
                    raise ValueError("New channels use captured low power and default tuning step/scan settings")
            else:
                if row["Power"] not in ("","None",base["Power"]) or changed(("TStep","Skip")):
                    raise ValueError("Power, tuning step and scan changes are not verified")
            if any(row[k] for k in ("URCALL","RPT1CALL","RPT2CALL")) or row["DVCODE"] not in ("","0"):
                raise ValueError("Digital voice settings are not supported")
        except (ValueError,InvalidOperation,OverflowError) as e:
            raise ValueError(f"Memory {slot}: {e}") from e
        if old.empty or name!=old.name:
            record[32:62]=name.encode("ascii").ljust(30,b" ")
        if record!=raw:
            image[start:start+n.RECORD]=record
            after=n.NicFW880(memmap.MemoryMapBytes(bytes(image))).get_memory(slot)
            def describe(m): return f"{m.name!r} {m.freq/1e6:.5f} MHz {m.duplex}{m.offset/1e6:.5f} {m.mode}, {m.tmode or 'no tone'} TX {m.rtone:.1f} RX {m.ctone:.1f}"
            changes.append((slot,"empty" if old.empty else describe(old),describe(after)))
    for slot in deletes:
        old=radio.get_memory(slot)
        if old.empty: continue
        start=(slot+3)*n.RECORD
        image[start:start+8]=bytes(8)
        image[start+24:start+26]=bytes(2)
        changes.append((slot,old.name,"DELETE"))
    if not seen and not deletes: raise ValueError("No channels or explicit deletions in project")
    return bytes(image),changes

def write_frame(address, payload):
    if not n.START <= address < n.END or address % n.BLOCK or len(payload)!=n.BLOCK:
        raise ValueError("Invalid nicFW write block")
    body=struct.pack("<I",address)+payload
    return b"\xaa\x40"+body+bytes([sum(body)&255])

def write_image(pipe, image, report):
    if len(image)!=n.END-n.START or pipe.baudrate!=n.BAUD:
        raise ValueError("Invalid nicFW image or unnegotiated serial connection")
    for address in range(n.START,n.END,n.BLOCK):
        offset=address-n.START
        pipe.write(write_frame(address,image[offset:offset+n.BLOCK]))
        if n.read_exact(pipe,2)!=b"\xaa\x40":
            raise errors.RadioError("nicFW: write ACK missing at 0x%X; do not retry automatically" % address)
        report(offset+n.BLOCK,len(image),"Uploading reviewed nicFW channel image")
    for command in (b"\xaa\x48",b"\xaa\x50"):
        pipe.write(command)
        if n.read_exact(pipe,2)!=command:
            raise errors.RadioError("nicFW: final write acknowledgement missing; read back before retry")

def reconcile_previous(folder, actual):
    # A failed or interrupted transfer leaves the pending marker intact. A
    # subsequent fresh read must prove the staged or original image matches.
    for previous in sorted(folder.parent.iterdir(),key=lambda p:p.name,reverse=True):
        if previous==folder or not previous.is_dir():
            continue
        status=previous/"verification.json"
        staged=previous/"prepared.img"
        if not status.is_file() or not staged.is_file():
            continue
        import json
        state=json.loads(status.read_text(encoding="utf8"))
        if state.get("transport")!="nicfw_usb":
            continue
        follow=previous/"followup_verification.json"
        if state.get("state") in ("verified","not_applied"):
            return
        if state.get("state")!="pending":
            raise ValueError("Resolve the previous nicFW upload before writing again")
        expected=raw_image(staged)
        if actual==expected:
            result={"state":"verified","transport":"nicfw_usb","differentBytes":0}
            verify.save_report(follow,result)
            verify.save_report(status,result)
            return
        if actual==raw_image(previous/"original.img") and not state.get("acknowledged"):
            verify.save_report(status,{"state":"not_applied","transport":"nicfw_usb"})
            return
        raise ValueError("Previous nicFW upload has unresolved readback differences. Inspect the radio and original backup; do not retry blindly.")

def write_radio(bridge, folder, project, driver_id, vendor, model, deletion_text=""):
    if (driver_id,vendor,model)!=DRIVER or not bridge.hasHardwareControlLines():
        raise ValueError("nicFW preview requires exact UV-98 nicFW selection and USB cable")
    folder=Path(folder)
    universal.read_radio(bridge,str(folder),*DRIVER,exact=True)
    original=raw_image(folder/"original.img")
    reconcile_previous(folder,original)
    staged,changes=prepare_channels(original,project,deletion_text)
    if not changes:
        return 0
    prepared=n.NicFW880(memmap.MemoryMapBytes(staged))
    prepared.save_mmap(str(folder/"prepared.img"))
    lines=["EXPERIMENTAL nicFW USB channel upload.",
           f"{len(changes)} channel slots will change. Unlisted slots and unsupported settings are preserved.",
           "RMS-compatible full channel-area write; no firmware or calibration data.",
           "Before tapping Upload, turn the radio OFF then ON while leaving the USB cable attached. Do not switch radios. We will re-read and abort if the memory differs from the original backup."]
    lines.extend(f"Memory {slot}: {before!r} -> {after!r}" for slot,before,after in changes)
    if not bridge.confirmWrite("\n".join(lines)):
        return -1
    # Re-negotiate from 38400 after the explicitly requested power cycle.
    pipe=universal.SerialPipe(bridge,n.NicFW880)
    current=n.NicFW880(pipe)
    current.status_fn=lambda s:bridge.report(int(s.cur),int(s.max),str(s.msg))
    current.sync_in()
    if current.get_mmap().get_packed()!=original:
        raise ValueError("The radio image changed during review. No write attempted; read again and review.")
    bridge.enableNicfwUpload(original.hex(),staged.hex())
    try:
        verify.save_report(folder/"verification.json",{"state":"pending","transport":"nicfw_usb","acknowledged":False})
        write_image(pipe,staged,bridge.report)
        verify.save_report(folder/"verification.json",{"state":"pending","transport":"nicfw_usb","acknowledged":True})
    finally:
        bridge.disableWrites()
    return len(changes)
