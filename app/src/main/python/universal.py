# SPDX-License-Identifier: GPL-3.0-or-later
"""Driver-neutral CHIRP clone reader for Android serial transports."""
import builtins
import csv
import importlib
import json
import os
import time
from chirp import chirp_common, directory

builtins._ = lambda s: s

def catalog():
    with open(os.path.join(os.path.dirname(__file__), "driver_catalog.json"), encoding="utf-8") as f:
        return json.load(f)["radios"]

def selected_entry(driver_id, vendor, model):
    matches = [e for e in catalog() if e["id"] == driver_id and e["vendor"] == vendor and e["model"] == model and e["readPreview"]]
    if len(matches) != 1:
        raise ValueError("This exact CHIRP driver is not enabled for read preview")
    return matches[0]

def driver_for(entry):
    importlib.import_module(entry["module"])
    cls = directory.get_radio(entry["id"])
    if not issubclass(cls, chirp_common.CloneModeRadio):
        raise ValueError("Only clone-mode radio reads are enabled")
    return cls

def driver_info(driver_id, vendor, model):
    entry = selected_entry(driver_id, vendor, model)
    cls = driver_for(entry)
    return json.dumps({"name": cls.get_name(), "baud": cls.BAUD_RATE,
                       "instructions": str(cls.get_prompts().pre_download or ""),
                       "detectionFamily":entry.get("detectionFamily")})

def memory_rows(radio):
    features = radio.get_features()
    if features.has_sub_devices:
        raise ValueError("Multi-bank subdevices require a separate editor")
    lo, hi = features.memory_bounds
    if lo < 0 or hi < lo or hi > 9999:
        raise ValueError("Unsupported channel numbering")
    for n in range(lo, hi+1):
        memory = radio.get_memory(n)
        if not memory.empty:
            yield memory.to_csv()

class SerialPipe:
    """Small pyserial-compatible adapter; CHIRP owns serial settings."""
    def __init__(self, bridge, cls, upload=False):
        self.bridge = bridge
        self._upload = upload
        self.timeout = 0.5
        self.write_timeout = 2
        self.port = self.name = (str(bridge.transportName()) if hasattr(bridge, "transportName") else "HamSpot USB")
        self.is_open = True
        self._baudrate = cls.BAUD_RATE
        self._bytesize = 8
        self._parity = "N"
        self._stopbits = 1
        self._rts = False
        self._dtr = False
        self._configure()
        self._pending_uv17_read = None
        self._pending_tdh8_read = None
        self._tdh8_allowed_magic = None
        if cls.__module__=="chirp.drivers.tdh8" and cls.MODEL in ("TD-H8","TD-H8-HAM","TD-H8-GMRS"):
            from chirp.drivers.tdh8 import TDH8
            self._tdh8_allowed_magic={magic for t in TDH8.detected_models() for magic in t._idents}|{b"\x02",b"\x06"}
        self._ft65_read_only = cls.__module__=="chirp.drivers.ft4" and cls.MODEL in ("FT-65R","FT-65E")
        self._ft65_size = cls._memsize if self._ft65_read_only else 0
        self._uv17_header_check = cls.__module__ == "chirp.drivers.baofeng_uv17Pro" and cls.__name__ == "UV17Pro"
        # CHIRP's default initial assertions apply to physical serial cables.
        # Native BLE UART has no modem control pins. Explicit later requests
        # for asserted lines still fail in the transport (not silently ignored).
        if not hasattr(bridge, "hasHardwareControlLines") or bridge.hasHardwareControlLines():
            self.dtr = cls.WANTS_DTR
            self.rts = cls.WANTS_RTS
    def _configure(self):
        self.bridge.configureSerial(int(self._baudrate), int(self._bytesize), float(self._stopbits), str(self._parity))
    def _parameter(attr):
        def get(self): return getattr(self, "_" + attr)
        def set(self, value):
            setattr(self, "_" + attr, value)
            self._configure()
        return property(get, set)
    baudrate = _parameter("baudrate")
    bytesize = _parameter("bytesize")
    parity = _parameter("parity")
    stopbits = _parameter("stopbits")
    @property
    def dtr(self): return self._dtr
    @dtr.setter
    def dtr(self, value):
        self.bridge.setDtr(bool(value))
        self._dtr = bool(value)
    @property
    def rts(self): return self._rts
    @rts.setter
    def rts(self, value):
        self.bridge.setRts(bool(value))
        self._rts = bool(value)
    @property
    def rtscts(self): return False
    @rtscts.setter
    def rtscts(self, value):
        if value: raise ValueError("Hardware flow control is not implemented")
    @property
    def dsrdtr(self): return False
    @dsrdtr.setter
    def dsrdtr(self, value):
        if value: raise ValueError("DSR/DTR flow control is not implemented")
    def setBaudrate(self, value): self.baudrate=value
    def setParity(self, value): self.parity=value
    def setTimeout(self, value): self.timeout=value
    def setRTS(self, value=True): self.rts=value
    def setDTR(self, value=True): self.dtr=value
    def read(self, size=1):
        if size <= 0: return b""
        timeout = 30 if self.timeout is None else self.timeout
        deadline = time.monotonic() + timeout
        result = bytearray()
        while len(result) < size:
            count = min(size-len(result),8192)
            chunk = bytes.fromhex(str(self.bridge.readHex(count,max(1,int((deadline-time.monotonic())*1000)))))
            result.extend(chunk)
            if len(chunk) < count or time.monotonic() >= deadline:
                break
        request = self._pending_uv17_read
        if request is not None:
            self._pending_uv17_read = None
            if size != 68 or len(result) != 68 or result[0] not in (0x52,0x57) or result[1:4] != request[1:4]:
                raise ValueError("Corrupted UV-17Pro response at 0x"+request[1:3].hex())
        request=self._pending_tdh8_read
        if request is not None:
            self._pending_tdh8_read=None
            if size != 37 or len(result)!=37 or result[:4]!=b"W"+request[1:]:
                raise ValueError("Corrupted TD-H8 read response at 0x"+request[1:3].hex())
        return bytes(result)
    def write(self, data):
        if not isinstance(data, (bytes, bytearray)): raise TypeError("Expected bytes")
        if not data: return 0
        data=bytes(data)
        if self._ft65_read_only and not self._upload:
            address=int.from_bytes(data[1:3],"big") if len(data)==4 else -1
            block=len(data)==4 and data[0]==0x52 and data[3]==16 and address%16==0 and 0<=address<self._ft65_size
            if data not in (b"PROGRAM",b"\x02",b"END") and not block:
                raise ValueError("FT-65 preview permits clone read frames only")
        if self._tdh8_allowed_magic is not None and not self._upload:
            read_frame=len(data)==4 and data[0]==0x52 and data[3]==0x20 and int.from_bytes(data[1:3],"big")%32==0 and int.from_bytes(data[1:3],"big")<0x2000
            if data not in self._tdh8_allowed_magic and not read_frame:
                raise ValueError("TD-H8 preview permits identification and read frames only")
            self._pending_tdh8_read=data if read_frame else None
        send=self.bridge.writeExperimentalHex if self._upload else self.bridge.writeDriverHex
        send(data.hex(),max(1,int((self.write_timeout or 2)*1000)))
        if self._uv17_header_check and len(data)==4 and data[0]==0x52 and data[3]==0x40:
            self._pending_uv17_read=bytes(data)
        else:
            self._pending_uv17_read=None
        return len(data)
    @property
    def in_waiting(self): return self.bridge.availableBytes()
    def inWaiting(self): return self.in_waiting
    def reset_input_buffer(self):
        self._pending_uv17_read=None
        self._pending_tdh8_read=None
        self.bridge.resetInput()
    def reset_output_buffer(self): self.bridge.resetOutput()
    def flushInput(self): self.reset_input_buffer()
    def flushOutput(self): self.reset_output_buffer()
    def flush(self): pass
    def log(self, message): pass

def resolve_detected(entry, requested_cls, detected):
    if detected is requested_cls:
        return entry
    family=entry.get("detectionFamily")
    # Only a family-root selection can resolve to another member. An exact
    # variant selection is never silently changed; do not allow related H3.
    if family!="TIDRADIO_TD-H8" or entry["id"]!=family:
        try:
            detected_id=directory.get_driver(detected)
        except (KeyError, AttributeError, IndexError, TypeError):
            detected_id=None
        detected_entry=next((e for e in catalog() if e["id"]==detected_id),None)
        label=(detected_entry["vendor"]+" "+detected_entry["model"]) if detected_entry else "unrecognized model"
        hint=" Choose plain TD-H8 for automatic detection of supported variants." if family=="TIDRADIO_TD-H8" else " Choose the exact detected radio."
        raise ValueError("CHIRP detected a different model: "+label+" (selected "+entry["vendor"]+" "+entry["model"]+")."+hint)
    from chirp.drivers.tdh8 import TDH8
    if detected not in TDH8.detected_models():
        raise ValueError("Detected radio is not in the TD-H8 family")
    detected_id=directory.get_driver(detected)
    eligible=[e for e in catalog() if e["id"]==detected_id and e.get("detectionFamily")==family and e["readPreview"] and e["fixture"] and not e.get("alias")]
    if len(eligible)!=1:
        raise ValueError("Detected "+detected_id+"; that variant is not enabled for read preview yet")
    return eligible[0]

def read_radio(bridge, folder, driver_id, vendor, model, exact=False):
    requested=selected_entry(driver_id, vendor, model)
    cls=driver_for(requested)
    manager=getattr(cls,"_DETECTED_BY",None) or cls
    if requested.get("detectionFamily")=="TIDRADIO_TD-H8":
        from chirp.drivers.tdh8 import TDH8
        manager=TDH8
    pipe=SerialPipe(bridge, manager)
    try:
        detected=manager.detect_from_serial(pipe)
    except NotImplementedError:
        detected=cls
    if exact and detected is not cls:
        raise ValueError("Upload requires the exact selected radio model")
    entry=resolve_detected(requested,cls,detected)
    bridge.report(0,0,"Detected "+entry["vendor"]+" "+entry["model"])
    radio=detected(pipe)
    radio.status_fn=lambda s: bridge.report(int(s.cur),int(s.max),str(s.msg))
    radio.sync_in()
    if entry["fixture"] and entry["bounds"] is not None and list(radio.get_features().memory_bounds)!=entry["bounds"]:
        raise ValueError("Downloaded channel range differs from the detected driver fixture")
    candidate=os.path.join(folder,"unverified.img")
    radio.save_mmap(candidate)
    rows=list(memory_rows(radio))
    tmp=os.path.join(folder,"memories.tmp")
    with open(tmp,"w",encoding="utf-8",newline="") as output:
        writer=csv.writer(output)
        writer.writerow(chirp_common.Memory.CSV_FORMAT)
        writer.writerows(rows)
    identity={"id":entry["id"],"vendor":entry["vendor"],"model":entry["model"],"requestedId":requested["id"],"family":entry.get("detectionFamily")}
    with open(os.path.join(folder,"identity.json"),"w",encoding="utf8") as output:
        json.dump(identity,output)
    os.replace(tmp,os.path.join(folder,"memories.csv"))
    os.replace(candidate,os.path.join(folder,"original.img"))
    return len(rows)
