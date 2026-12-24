# SPDX-License-Identifier: GPL-3.0-or-later
"""Offline-only write preparation. No USB access and no sync_out."""
import csv
import hashlib
import io
import json
import os
from pathlib import Path
from chirp import chirp_common
from universal import selected_entry, driver_for
from driver_features import feature_info

def select_radio(driver_id, vendor, model):
    if not driver_id and vendor=="Baofeng" and model=="UV-5R":
        from chirp.drivers.uv5r import BaofengUV5RGeneric
        return BaofengUV5RGeneric
    if not driver_id and vendor=="Baofeng" and model=="UV-17R":
        from chirp.drivers.baofeng_uv17Pro import UV17Pro
        return UV17Pro
    return driver_for(selected_entry(driver_id,vendor,model))

def _snapshot(radio):
    f=radio.get_features()
    lo,hi=f.memory_bounds
    if f.has_sub_devices or lo<0 or hi>9999 or hi<lo:
        raise ValueError("Unsupported multi-device or channel layout")
    result={}
    for n in range(lo,hi+1):
        m=radio.get_memory(n)
        result[n]=None if m.empty else tuple(m.to_csv())
    return result

def _candidate(radio, old, row):
    f=radio.get_features()
    n=old.number
    if row["Mode"]=="DV" or any(row[k].strip() for k in ("URCALL","RPT1CALL","RPT2CALL")) or row["DVCODE"] not in ("","0"):
        raise ValueError("D-STAR fields require a dedicated image editor")
    m=old.dupe() if not old.empty else chirp_common.Memory(number=n)
    m.empty=False
    wanted={"freq":chirp_common.parse_freq(row["Frequency"])}
    if wanted["freq"]<=0:
        raise ValueError("Receive frequency must be positive")
    if f.has_name:
        wanted["name"]=row["Name"]
        if len(wanted["name"])>f.valid_name_length or any(c not in f.valid_characters for c in wanted["name"]):
            raise ValueError("Unsupported channel name or length")
    elif row["Name"]:
        raise ValueError("Radio does not support channel names")
    if f.has_mode:
        wanted["mode"]=row["Mode"]
    elif row["Mode"]!=m.mode:
        raise ValueError("Mode is fixed by this radio")
    wanted["duplex"]=row["Duplex"]
    if wanted["duplex"] in ("+","-","split"):
        wanted["offset"]=chirp_common.parse_freq(row["Offset"])
        if wanted["offset"]<0:
            raise ValueError("Negative offset")
    wanted["tmode"]=row["Tone"]
    tone=wanted["tmode"]
    if tone=="Cross":
        wanted["cross_mode"]=row["CrossMode"]
        tx,rx=wanted["cross_mode"].split("->")
    else:
        tx,rx={"Tone":("Tone",""),"TSQL":("Tone","Tone"),"TSQL-R":("","Tone"),"DTCS":("DTCS","DTCS"),"DTCS-R":("","DTCS"),"":("","")}.get(tone,("",""))
    if tx=="Tone" and tone!="TSQL": wanted["rtone"]=float(row["rToneFreq"])
    if rx=="Tone":
        wanted["ctone"]=float(row["cToneFreq"])
        if tone=="TSQL" and not f.has_ctone:
            wanted["rtone"]=wanted["ctone"]
    if tx=="DTCS" or rx=="DTCS":
        wanted["dtcs"]=int(row["DtcsCode"])
        if f.has_rx_dtcs and (tone=="Cross" and rx=="DTCS"):
            wanted["rx_dtcs"]=int(row["RxDtcsCode"])
        if f.has_dtcs_polarity: wanted["dtcs_polarity"]=row["DtcsPolarity"]
    if f.has_tuning_step: wanted["tuning_step"]=float(row["TStep"])
    if f.valid_skips: wanted["skip"]=row["Skip"]
    power=row["Power"].strip()
    if power and power!="None":
        options=[p for p in f.valid_power_levels if str(p)==power]
        if options: wanted["power"]=options[0]
        elif not f.valid_power_levels and not f.has_variable_power:
            raise ValueError("Radio does not expose a programmable power level")
        elif f.has_variable_power: wanted["power"]=chirp_common.parse_power(power)
        else: raise ValueError("Unsupported power level "+power)
    elif old.empty and f.valid_power_levels:
        raise ValueError("Choose a transmit power for a new channel")
    if f.has_comment: wanted["comment"]=row["Comment"]
    changed=old.empty or any(getattr(old,k)!=v for k,v in wanted.items())
    if not changed: return None,{},[]
    for k,v in wanted.items():
        if getattr(m,k)!=v: setattr(m,k,v)
    radio.check_set_memory_immutable_policy(old,m)
    warnings,errors=chirp_common.split_validation_msgs(radio.validate_memory(m))
    if errors: raise ValueError("; ".join(map(str,errors)))
    return m,wanted,list(map(str,warnings))

def _set_ft65_memory(radio,old,m,wanted):
    """Keep unrelated raw fields even when CHIRP normalizes existing offsets."""
    if old.empty:
        radio.set_memory(m)
        return
    idx=old.number-1
    record=radio._memobj.memory[idx]
    tx=radio._memobj.txfreqs[idx]
    before=record.get_raw()
    before_tx=tx.get_raw()
    changed={key for key,value in wanted.items() if getattr(old,key)!=value}
    radio.set_memory(m)
    fields=set()
    rf_changed=bool(changed&{"freq","duplex","offset"})
    if rf_changed:fields.update(("freq","duplex","offset"))
    if changed&{"tmode","rtone","ctone","dtcs","rx_dtcs","cross_mode","dtcs_polarity"}:
        fields.update(("tx_ctcss","rx_ctcss","tx_dcs","rx_dcs","sql_type"))
    if "mode" in changed:fields.add("tx_width")
    if "power" in changed:fields.add("tx_pwr")
    if "tuning_step" in changed:fields.add("step")
    values={field:(record.freq.get_raw() if field=="freq" else int(getattr(record,field))) for field in fields}
    record.set_raw(before)
    for field,value in values.items():
        if field=="freq":record.freq.set_raw(value)
        else:setattr(record,field,value)
    if not rf_changed:tx.set_raw(before_tx)


def prepare_image(base, output, text, driver_id, vendor, model, deletions=()):
    cls=select_radio(driver_id,vendor,model)
    raw=Path(base).read_bytes()
    _,meta=cls._strip_metadata(raw)
    if meta:
        if (meta.get("vendor"),meta.get("model"))!=(cls.VENDOR,cls.MODEL) or meta.get("variant","")!=cls.VARIANT:
            raise ValueError("Saved image belongs to a different radio model or variant")
    elif driver_id or model!="UV-5R" or not cls.match_model(raw,str(base)):
        raise ValueError("A model-identified original radio image is required; read the radio again")
    digest=hashlib.sha256(raw).hexdigest()
    radio=cls(str(base))
    original=_snapshot(radio)
    reader=csv.DictReader(io.StringIO(text))
    if reader.fieldnames!=chirp_common.Memory.CSV_FORMAT: raise ValueError("Expected HamSpot CHIRP CSV header")
    seen=set(); expected={}; warnings=[]; changes=[]
    for row in reader:
        if None in row or any(v is None for v in row.values()): raise ValueError("Malformed CSV row")
        n=int(row["Location"])
        if n in seen or n not in original: raise ValueError("Duplicate or out-of-range memory %d"%n)
        seen.add(n)
        try:
            old=radio.get_memory(n)
            m,wanted,notes=_candidate(radio,old,row)
            if m is None: continue
            if driver_id=="Yaesu_FT-65R":_set_ft65_memory(radio,old,m,wanted)
            else:radio.set_memory(m)
            expected[n]=wanted
            warnings.extend("Memory %d: %s"%(n,note) for note in notes)
        except Exception as exc:
            raise ValueError("Memory %d: %s"%(n,exc)) from exc
    deleted=set()
    if isinstance(deletions,str):
        deletions=[int(x) for x in deletions.split(",") if x]
    for n in deletions:
        if n in seen or n in deleted or n not in original:
            raise ValueError("Conflicting, duplicate or out-of-range deletion %d"%n)
        deleted.add(n)
        if original[n] is not None:
            old=radio.get_memory(n)
            old.empty=True
            radio.set_memory(old)
    if not seen and not deleted: raise ValueError("No listed memories to prepare")
    folder=Path(output)
    folder.mkdir(parents=True,exist_ok=False)
    temp=folder/"candidate.img"
    try:
        radio.save_mmap(str(temp))
        staged=cls(str(temp))
        after=_snapshot(staged)
        for n,before in original.items():
            if n in deleted:
                if after[n] is not None: raise ValueError("Memory %d was not erased"%n)
                if before is not None:
                    changes.append({"memory":n,"before":list(before),"after":None,"fields":{"Delete":[before[1],"Empty"]}})
                continue
            if n not in expected:
                if after[n]!=before: raise ValueError("Driver changed an unlisted/unchanged memory %d"%n)
                continue
            actual=staged.get_memory(n)
            if actual.empty: raise ValueError("Memory %d was not encoded"%n)
            for field,value in expected[n].items():
                if getattr(actual,field)!=value:
                    raise ValueError("Memory %d: driver encoded %s as %r instead of %r"%(n,field,getattr(actual,field),value))
            before_values=original[n]
            fields=chirp_common.Memory.CSV_FORMAT
            actual_values=after[n]
            if len(actual_values)!=len(fields) or (before_values is not None and len(before_values)!=len(fields)):
                raise ValueError("Unsupported memory CSV layout")
            diff={k: [before_values[i] if before_values else "", actual_values[i]]
                  for i,k in enumerate(fields) if k!="Location" and (before_values is None or before_values[i]!=actual_values[i])}
            if diff: changes.append({"memory":n,"before":list(before_values) if before_values else None,"after":list(actual_values),"fields":diff})
        if hashlib.sha256(Path(base).read_bytes()).hexdigest()!=digest:
            raise ValueError("Original image changed during preparation")
        report={"model":vendor+" "+model,"baseSha256":digest,"listed":len(seen),"changed":len(changes),
                "preserved":len(original)-len(changes),"warnings":warnings,"changes":changes,
                "uploadAllowed":False}
        (folder/"review.json").write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf8")
        os.replace(temp,folder/"prepared.img")
        return json.dumps(report,ensure_ascii=False)
    finally:
        if temp.exists(): temp.unlink()