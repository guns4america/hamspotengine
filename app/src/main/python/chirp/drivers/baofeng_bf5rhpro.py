# HamSpot adaptation of NeumannTechTips/baofeng-5rh-pro-chirp commit c3e2493ad3ee6f8060beb4be0c74e35f4964c767 (GPL v2 or later); display name and read-only gate.
# Copyright 2025 Mike Iacovacci <ascendr@linuxmail.org>
#
# Baofeng BF-5RH-Pro (UV-5RH Pro) driver for CHIRP issue #11669
# Version 4.0.1 (October 2026)
#
# CREDITS
#   * Original driver (memory map, settings, channel logic): Mike Iacovacci.
#   * Versions 1-3 were written by earlier contributors to CHIRP issue #11669:
#     Mike Iacovacci (attachment 13201), Jonathan Deeds (attachment 13931)
#     and "unit m" (attachment 15492, the patch for firmware v2_0_09 /
#     hardware v1_0_4 whose handshake code this version builds on).
#   * Version 4.0.1: prompted, directed and hardware-tested by Devin Howe
#     (KB7YZA); code written by Claude, an AI assistant made by Anthropic.
#
# MODIFICATIONS IN THE NeumannTechTips/baofeng-5rh-pro-chirp REPOSITORY
#   2026-12-19: airband channels (108 to 136 MHz) are shown as AM.  The
#   radio switches to AM there by itself and stores no AM flag, so AM is
#   written as wide FM, as the vendor CPS does.  AM outside the airband is
#   rejected.  Checked against CPS 1.12 and firmware v1_0_10.
#   2026-12-19: zone lists are written in the vendor CPS positional layout
#   (position k = slot k of the zone, 0xFFFF when empty) instead of packed.
#   On firmware v1_0_10 the packed layout made the radio drop channels from
#   the zone.  Zones whose channels did not change are left untouched.
#   2026-12-19: deleting a channel sets its scan-skip bit, as CPS does for
#   empty slots (v4.0.1 cleared it, leaving a stray bit at 0x81A0).
#
# CHANGES IN VERSION 4.0.1
#   1. ZONES.  The radio keeps a zone table (image offsets 0x7A80..0x8080)
#      that lists which memory slots appear in each zone.  The radio only
#      shows slots that are in a zone list, so earlier drivers left every
#      channel outside the factory zone lists invisible on the radio.
#      CHIRP rows now map to zones the same way as the BF-F8HP-PRO:
#      rows 1-64 = Zone 1, 65-128 = Zone 2, ... 577-640 = Zone 10.
#      On upload the zone table is rebuilt in COMPACT mode: each zone lists
#      only its populated channels, in row order, with no blank entries.
#      Zones with no channels are omitted from the radio.
#   2. SETTINGS TAB restored.  The patched driver had lost get_settings and
#      set_settings, causing "'NoneType' object is not iterable".  It is now
#      table-driven and defensive, and only values the user actually changed
#      are written back.
#   3. Zone names are editable under Settings > Zones (16 characters).
#   4. Power is a 2-bit field (Low / Middle / High); set_memory now writes
#      the power level (earlier code ignored it).
#   5. Channel names are NUL-terminated strings, up to 16 characters (the
#      size of the radio's name field), like the radio's own software writes.
#   6. Frequencies on 6.25 / 12.5 kHz offsets (for example GMRS 462.5625) are
#      accepted when pasting from other radios.
#   7. Protocol layer cleaned up (no debug files, no unbound-variable errors,
#      upload refused if the image is the wrong size).
#   8. Settings > Device Info shows the driver version, to help bug reports.
#   9. The setting older drivers called "Tone Level" (stored 0-4, shown 1-5)
#      is the LCD Brightness; relabelled after testing on a real radio.
#  10. New "Key Beep" setting (bit 7 of 0x79A2: 1 = on, 0 = off), found by
#      comparing downloads made with the beep on and off.
#  11. NOAA weather settings corrected from downloads made with weather off /
#      WX1 / WX10 and the alert on / off: 0x799E = channel (WX1-WX10, kept
#      while weather is off), bit 4 of 0x79A6 = weather on, bit 3 of 0x79A5 =
#      weather alert.  The old "WX" and "Engineering Mode" labels did not
#      match any observed behaviour and were removed.  CHIRP shows weather
#      on + channel as one dropdown (Off, WX1 ... WX10) because the radio
#      treats them as one control; the alert is a separate checkbox.
#  12. "Double Waiting (s)" relabelled "Dual Watch" with the radio's own
#      choices (Off / Double Wait / Signal Wait = stored 0 / 1 / 2).
#  13. New "Power-on Display" setting (Picture / Message / Voltage = stored
#      0 / 1 / 2 in the low bits of 0x79A5), found by comparing downloads.
#      The old "Power-on Char" / "Power-on Voltage" labels (bits 7 / 6) never
#      changed and were replaced by unidentified-bit entries.
#  14. New "Power-on Message" setting (8 bytes at 0x79D0).  To show it, set
#      Power-on Display to "Message" and enter a message of up to 8
#      characters; it appears when the radio starts.  Typing it in CHIRP is
#      easier than on the radio: the radio's keypad editor produced Chinese
#      characters at first (pinyin input; the manual says the # key switches
#      between numeric, alphabetic and pinyin input).  A message that already
#      contains Chinese characters (GB2312) cannot be displayed in CHIRP: the
#      field is blank and the message is only replaced if text is typed in.
#  15. "Language" moved to the correct bit (bit 2 of 0x79A5, found by changing
#      the radio's language); the bit older drivers used never changed.
#  16. "Display Reverse" relabelled "LCD DIR" with the radio's own choices
#      (STAN / FAIL = stored 0 / 1, bit 3 of 0x79A6; the bit was correct).
#
# HARDWARE TEST STATUS (BF-5RH-Pro, firmware v2_0_09, hardware v1_0_4)
#   Verified on a real radio: download; upload of 212 channels in 6 zones
#   (a re-download matched byte-for-byte except the timestamp and the
#   current-zone byte); Settings tab opens; zone names; channel display mode
#   (0 = Freq, 3 = Freq. + Name) and backlight time read back correctly;
#   Settings changes made in CHIRP and uploaded (Brightness, Key Beep)
#   changed the radio as expected; Voice Announce Off / Chinese / English
#   all match the radio's Voice setting; the Key Beep bit was identified
#   from beep-on / beep-off downloads; a channel set to Middle power in
#   CHIRP and uploaded shows the Middle ("M") power indicator on the radio;
#   a 16-character channel name displays in full, including in the
#   "Freq. + Name" display mode; the NOAA weather bits were identified from
#   downloads, and several combinations of the NOAA Weather (Off / Channel)
#   dropdown and the NOAA Weather Alert checkbox, set in CHIRP and uploaded,
#   all set the radio correctly; the Dual Watch choices were checked one by
#   one against the radio's menu; the Power-on Display values were identified
#   from downloads made with each choice; the power-on message location was
#   found by changing the message on the radio, and a message typed in
#   CHIRP and uploaded appears at power-on; the Language bit was found by
#   switching the radio between English and Chinese; LCD DIR (STAN / FAIL)
#   was checked against downloads made with each choice.
#   NOT yet verified on hardware: DTMF / APRS / contacts edits; the
#   "Advanced (unverified)" settings group; and whether the radio reads the
#   zone-count byte at 0x7A80.  The power wattages are approximate and only
#   affect CHIRP's display.  Please back up your radio first.
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 2 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.

import logging
import random
import struct
import time
from datetime import datetime

from chirp import chirp_common, directory, memmap
from chirp import bitwise, errors
from chirp.settings import RadioSetting, RadioSettingGroup, \
    RadioSettingValueInteger, RadioSettingValueList, \
    RadioSettingValueBoolean, RadioSettingValueString, \
    RadioSettings, RadioSettingValueMap

LOG = logging.getLogger(__name__)

DRIVER_VERSION = "4.0.1-nt.3"

MEM_FORMAT = """
# seekto 0x0050;
struct{
    char        soft_ver[7];
    u8          pad_0x57;
    char        hard_ver[6];
    u8          pad_0x5e_f[2];
    char        last_prog[16];
} dev_info;

# seekto 0x0080;
struct{
    lbcd        rx_freq[4];
    lbcd        tx_freq[4];
    bbcd        rx_tone[2];
    bbcd        tx_tone[2];
    u8          unk_0x0d[4];
    u8          power:2,
                bandwidth:1,
                unk1_0x10:3,
                invert:1,
                talkaround:1;
    u8          pttid_mode:4,
                sqlch_mode:4;
    u8          signaling:4,
                jump_mode:4;
    u8          unk_0x13:2,
                launch_banned:1,
                unk1_0x13:5;
    u8          unk_0x14_18[5];
    u8          dtmf;
    u8          twotone;
    u8          unk_0x1b[1];
    u8          mdc;
    u8          unk_0x1d[1];
    u8          emerg_sys;
    u8          unk_0x1f[1];
    char        name[16];
} memory[640];

# seekto 0x7980;
struct{
    u8          band_a_wrkmode;
    u8          band_b_wrkmode;
    u8          unk_0x82_0x85[4];
    u8          band_a_workzone;
    u8          band_b_workzone;
    u8          backlight_tm;
    u8          tone_lvl;
    u8          band_a_chandisp:4,
                band_b_chandisp:4;
    u8          dbl_waiting;
    u8          main_band;
    u8          squelch;
    u8          vox_lvl;
    u8          vox_dly_detect;
    u8          power_save_off;
    u8          power_save_time;
    u8          lone_wrk_remind;
    u8          lone_wrk_resp;
    u8          apo;
    u8          tot;
    u8          tot_alert;
    u8          unk_0x97;
    u8          gps_zone;
    u8          unk_0x99;
    u8          hz1750;
    u8          unk_0x9b_9d[3];
    u8          noaa_chan;
    u8          unk_0x_9f;
    u8          vox:1,
                aprs:1,
                alone_worker:1,
                falling_alarm:1,
                voice_announce:2,
                unk_0xa0:1,
                busy_lock:1;
    u8          auto_keypad;
    u8          beep:1,
                unk_0xa2:7;
    u8          unk_0xa3;
    u8          gps;
    u8          unk_0xa5_b7:1,
                unk_0xa5_b6:1,
                unk_0xa5_b5:1,
                unk_0xa5_b4:1,
                weather_alert:1,
                language:1,
                power_on_display:2;
    u8          tail_mode:3,
                weather_on:1,
                disp_reverse:1,
                unk_0xa6:2,
                enhance_func:1;
} settings;

# seekto 0x79b0;
struct{
    u8      pf1_short;
    u8      pf2_short;
    u8      pf1_long;
    u8      pf2_long;
}prog_key;

# seekto 0x79c0;
struct{
    u8      power_on_pwd[8];
    u8      program_pwd[8];
    u8      power_on_char[8];
} power_on;

# seekto 0x7a20;
struct{
    lbit      bitfield[640];
} chan_empty;

# seekto 0x7a80;
struct{
    u8          zone_cnt;
} zone_hdr;

# seekto 0x7a90;
struct{
    u8          count;
    u8          pad;
    u8          chan[128];
    u8          pad2[6];
    char        name[16];
} zones[10];

# seekto 0x8102;
struct{
    lbcd        lower_freq[2];
    u8          sc_pad[2];
    lbcd        upper_freq[2];
} scan_freq;

# seekto 0x8180;
struct{
    u8      scan_mode;
    u8      flyback;
    u8      rx_recovery;
    u8      tx_recovery;
    u8      channel_rtn;
    u8      priority;
    u8      unk_0x8186[1];
    u8      prio_scan_chan;
    u8      scan_range;
} scan_menu;

# seekto 0x81a0;
struct{
    lbit      bitfield[640];
} scan_skip;

# seekto 0x8200;
struct{
    u8      dtmf_ani;
    u8      sending_rate;
    u8      first_tm_code;
    u8      precarrier_tm;
    u8      delay_tm;
    u8      ptt_pause_tm;
    u8      dtmf_st;
    u8      auto_reset_tm;
    u8      sepr_opts;
    u8      group_num;
    u8      decode_resp;
    u8      unk_0xb_f[5];
    u8      self_id[3];
    u8      unk_0x13_17[5];
    u8      ptt_id[16];
    u8      ptt_id_offline[16];
    u8      stun[11];
    u8      pad_0x43_47[5];
    u8      kill[11];
}dtmf;

# seekto 0x8260;
struct{
    u8      entry[16];
} dtmf_list[16];

# seekto 0x9e00;
struct{
    char        selfid[6];
    u8          self_ssid;
    u8          self_pad;
    char        targetid[6];
    u8          target_ssid;
    u8          target_pad;
    u8          precarrier_tm;
    u8          code_dly_tm;

} aprs_menu;

# seekto 0x9e18;
struct{
    char        entry[6];
    u8          ssid;
    u8          unused;
} ssid_tbl[8];

# seekto 0xa010;
struct{
    u8          code;
    u8          unused2;
    char        name[14];
} contacts[80];
"""

# Protocol addresses of the eleven 4 KiB blocks that make up the image.
ADDRS = [0x000000, 0x100000, 0x200000, 0x300000,
         0x400000, 0x500000, 0x600000, 0x700000,
         0x800000, 0x900000, 0xa00000]
BLK_SZ = 0x1000
IMAGE_SZ = BLK_SZ * len(ADDRS)

ZONE_MAX = 10       # zones in the radio
ZONE_SLOTS = 64     # memory slots reserved per zone (CHIRP rows)
MEM_COUNT = ZONE_MAX * ZONE_SLOTS
ZONE_NAME_LEN = 16

# From the vendor CPS: 12 x 0x00 followed by 4 x 0xFF.
T_INFO = bytes(12) + bytes([0xFF, 0xFF, 0xFF, 0xFF])
# Default (empty) program password is 8 x 0xFF before the seed XOR.
DEFAULT_PWD = bytes([0xFF] * 8)

VALID_CHARSET = "".join(chr(i) for i in range(32, 127))
DTMF_CHARS = "0123456789ABCD*#"


# --------------------------------------------------------------------------
# Serial protocol
# --------------------------------------------------------------------------

def raw_send(serial, data, exlen):
    serial.write(data)
    return serial.read(exlen)


def wakeup(serial, xor):
    """CPS handshake 1+2: send T_Info; fall back to 115200 baud if needed."""
    header_sync = b'PROGRAM' + bytes([xor])

    serial.write(T_INFO)
    time.sleep(0.5)
    serial.timeout = 2.0
    resp = serial.read(16)
    LOG.debug("HANDSHAKE1 response (%d bytes): %s",
              len(resp), resp.hex() if resp else 'empty')

    if len(resp) >= 1 and resp[0] == 0x41:
        serial.write(header_sync)
        return

    LOG.debug("No clean ACK at %d baud, retrying at 115200", serial.baudrate)
    try:
        if hasattr(serial, "close"):
            serial.close()
        serial.baudrate = 115200
        if hasattr(serial, "open"):
            serial.open()
        serial.dtr = True
        serial.rts = True
        time.sleep(0.1)
        serial.reset_input_buffer()
        serial.write(header_sync)
    except Exception as e:
        err = f"Radio Wakeup baud switch failed: {e}"
        LOG.error(err)
        raise errors.RadioError(err)


def exit_prog(serial, xor):
    ba = [b ^ xor for b in b'END\x00']
    try:
        resp = raw_send(serial, bytes(ba), 1)
        if len(resp) > 0 and (resp[0] ^ xor) != 0x41:
            LOG.warning("Exit Prog expect 0x41 got %s", resp.hex())
    except Exception as e:
        LOG.warning("Exit prog error: %s", e)


def _expect_ack(resp, xor, what):
    if len(resp) < 1 or (resp[0] ^ xor) != 0x41:
        err = f"{what} expected 0x41 got {resp!r}"
        LOG.error(err)
        raise errors.RadioError(err)


def do_init(serial, xor):
    """CPS handshake 3-6 (PROGRAM ack, password, INFORMATION, mode)."""
    _expect_ack(raw_send(serial, b'', 1), xor, "Init HANDSHAKE3")

    pwd_bytes = bytes([b ^ xor for b in DEFAULT_PWD])
    _expect_ack(raw_send(serial, pwd_bytes, 1), xor,
                "Init HANDSHAKE4 (password)")

    xs = bytes([xor ^ ord(c) for c in 'INFORMATION'])
    resp = raw_send(serial, xs, 16)
    if len(resp) < 16:
        err = f"Init HANDSHAKE5 short response: got {len(resp)} bytes"
        LOG.error(err)
        raise errors.RadioError(err)
    radio_id = bytes([b ^ xor for b in resp[:6]])
    id_str = radio_id.decode('ascii', errors='replace').rstrip('\x00')
    LOG.debug("Radio identified as: %s", id_str)
    if id_str != 'BF-5RH':
        err = f"Radio Mismatch: expected BF-5RH, got '{id_str}'"
        LOG.error(err)
        raise errors.RadioError(err)

    # NOTE: 'R' is sent for both download and upload.  This is what the
    # community patch does and it works on fw v2_0_09 / hw v1_0_4.
    _expect_ack(raw_send(serial, bytes([xor ^ 0x52]), 1), xor,
                "Init HANDSHAKE6")


def read_block(serial, xor, addr, blk_len):
    i_cmd = (0x52000000 + addr) ^ (0x01010101 * xor)
    resp = raw_send(serial, struct.pack('>L', i_cmd), blk_len + 4)
    if len(resp) < blk_len + 4:
        raise errors.RadioError(
            f"Short read at 0x{addr:06x}: {len(resp)} of {blk_len + 4}")
    i_resp = struct.unpack('>L', resp[:4])[0]
    if i_resp != ((0x57000000 + addr) ^ (0x01010101 * xor)):
        err = "Read block echo failed"
        LOG.error(err)
        raise errors.RadioError(err)
    return resp[4:]


def write_block(serial, xor, addr, data, blk_len):
    i_cmd = (0x57000000 + addr) ^ (0x01010101 * xor)
    resp = raw_send(serial, struct.pack('>L', i_cmd) + data, 1)
    if len(resp) < 1 or (resp[0] ^ xor) != 0x41:
        err = ("Write block ack failed at 0x%06x, expected 0x41 got %s" %
               (addr, resp[0] if resp else 'empty'))
        LOG.error(err)
        raise errors.RadioError(err)
    return blk_len


def do_download(radio):
    data = b''
    serial = radio.pipe
    xor = random.randint(1, 255)
    try:
        serial.timeout = 5.0
        status = chirp_common.Status()
        status.msg = "Connecting to Radio..."
        radio.status_fn(status)

        wakeup(serial, xor)
        do_init(serial, xor)

        serial.timeout = 5.0  # 4096-byte blocks need >2 seconds at 19200 baud.
        status.max = IMAGE_SZ
        status.msg = "Downloading..."
        for addr in ADDRS:
            resp = read_block(serial, xor, addr, BLK_SZ)
            data += bytes([b ^ xor for b in resp])
            status.cur += len(resp)
            radio.status_fn(status)
    except errors.RadioError:
        raise
    except Exception as e:
        LOG.error("Error downloading: %s", e)
        raise errors.RadioError(f"Error during download: {e}")
    finally:
        exit_prog(serial, xor)

    return memmap.MemoryMapBytes(data)


def do_upload(radio):
    serial = radio.pipe
    xor = random.randint(1, 255)
    try:
        if len(radio._mmap) < IMAGE_SZ:
            raise errors.RadioError(
                "Image is %d bytes, expected %d - refusing to upload" %
                (len(radio._mmap), IMAGE_SZ))
        radio._memobj.dev_info.last_prog = \
            datetime.now().strftime("%Y.%m.%d %H:%M")

        serial.timeout = 5.0
        status = chirp_common.Status()
        status.msg = "Connecting to Radio..."
        radio.status_fn(status)

        wakeup(serial, xor)
        do_init(serial, xor)

        serial.timeout = 5.0  # 4096-byte blocks need >2 seconds at 19200 baud.
        status.max = IMAGE_SZ
        status.msg = "Uploading..."
        for i, addr in enumerate(ADDRS):
            blk = radio._mmap[BLK_SZ * i:BLK_SZ * (i + 1)]
            enc = bytes([b ^ xor for b in blk])
            status.cur += write_block(serial, xor, addr, enc, BLK_SZ)
            radio.status_fn(status)
    except errors.RadioError:
        raise
    except Exception as e:
        LOG.error("Error uploading: %s", e)
        raise errors.RadioError(f"Error during upload: {e}")
    finally:
        exit_prog(serial, xor)


# --------------------------------------------------------------------------
# Helpers
# --------------------------------------------------------------------------

def _cstr(arr):
    """NUL-terminated char array -> printable str (right-stripped)."""
    out = []
    for c in arr:
        ch = str(c)
        if ch == '\x00':
            break
        out.append(ch if ch in VALID_CHARSET else ' ')
    return ''.join(out).rstrip()


def _set_cstr(obj, field, text, size, pad='\x00'):
    text = ''.join(c if c in VALID_CHARSET else ' ' for c in text)[:size]
    setattr(obj, field, list(text.ljust(size, pad)))


def _val_to_int(v):
    """Convert any RadioSettingValue to the integer stored in the image."""
    if isinstance(v, RadioSettingValueMap):
        return int(v.get_mem_val())
    if isinstance(v, RadioSettingValueList):
        return v.get_options().index(v.get_value())
    if isinstance(v, RadioSettingValueBoolean):
        return 1 if v.get_value() else 0
    return int(v.get_value())


def _idx(value, n):
    v = int(value)
    return v if 0 <= v < n else 0


def _add_list(grp, path, label, options, cur):
    rs = RadioSettingValueList(options, current_index=_idx(cur, len(options)))
    grp.append(RadioSetting(path, label, rs))


def _add_map(grp, path, label, opmap, cur):
    vals = [v for _, v in opmap]
    cur = int(cur)
    if cur not in vals:
        cur = vals[0]
    grp.append(RadioSetting(path, label, RadioSettingValueMap(opmap, cur)))


def _add_bool(grp, path, label, cur):
    grp.append(RadioSetting(path, label,
                            RadioSettingValueBoolean(bool(int(cur)))))


def _add_int(grp, path, label, lo, hi, cur, step=1):
    cur = min(max(int(cur), lo), hi)
    grp.append(RadioSetting(
        path, label, RadioSettingValueInteger(lo, hi, cur, step)))


def _add_str(grp, path, label, maxlen, text, charset, callback=None, *args):
    rs = RadioSettingValueString(0, maxlen, text, autopad=False,
                                 charset=charset)
    rset = RadioSetting(path, label, rs)
    if callback:
        rset.set_apply_callback(callback, *args)
    grp.append(rset)


def _dtmf_decode(arr):
    """Accept both 0-15 codes and ASCII; 0xFF ends the string."""
    out = []
    for c in arr:
        v = int(c)
        if v == 0xff:
            break
        if 0 <= v < len(DTMF_CHARS):
            out.append(DTMF_CHARS[v])
        elif chr(v) in "ABCD*#0123456789":
            out.append(chr(v))
        elif chr(v) == 'E':
            out.append('*')
        elif chr(v) == 'F':
            out.append('#')
    return ''.join(out)


def _dtmf_encode(obj, field, text, size):
    vals = [0xff] * size
    n = 0
    for ch in text:
        if ch in DTMF_CHARS and n < size:
            vals[n] = DTMF_CHARS.index(ch)
            n += 1
    setattr(obj, field, vals)


@directory.register
class BF5RHPro(chirp_common.CloneModeRadio):
    """Baofeng BF-5RH Pro GPS"""
    VENDOR = "Baofeng"
    MODEL = "UV-5RH Pro"
    BAUD_RATE = 19200
    NAME_LEN = 16       # size of the radio's name field (NUL-terminated)
    # Radio menu offers Low / Middle / High (stored as 0 / 1 / 2).  Only
    # Low=0 and High=2 have been seen in real images; Middle=1 is inferred.
    # Wattages are approximate and used by CHIRP for display only.
    POWER_LEVELS = [chirp_common.PowerLevel("Low", watts=1.00),
                    chirp_common.PowerLevel("Middle", watts=5.00),
                    chirp_common.PowerLevel("High", watts=10.00)]
    VALID_MODES = ["NFM", "FM", "AM"]
    # The radio switches to AM by itself below 136 MHz (airband).  There is
    # no AM flag in the channel record: an airband channel is stored as wide
    # FM, and CPS simply labels it AM.  AM confirmed on the radio on firmware v1_0_10 below 121 MHz only; 136 MHz
    # is the start of the radio's VHF band.
    AIRBAND = (108000000, 136000000)
    VALID_BANDS = [(108000000, 174000000), (220000000, 260000000),
                   (350000000, 390000000), (400000000, 520000000)]
    VALID_TONES = (63.0, ) + chirp_common.TONES
    VALID_DCS = (17, 50, 645) + chirp_common.DTCS_CODES
    VALID_CHARSET = VALID_CHARSET
    VALID_DTMF = list(DTMF_CHARS) + [' ']

    WX_CHANNELS = ["WX1 (162.550)", "WX2 (162.400)", "WX3 (162.475)",
                   "WX4 (162.425)", "WX5 (162.450)", "WX6 (162.500)",
                   "WX7 (162.525)", "WX8 (161.650)", "WX9 (161.775)",
                   "WX10 (163.275)"]

    SSID_OPMAP = [('None', 255)] + [('0', 0)] + \
        [('-%d' % i, i) for i in range(1, 16)]

    # ------------------------------------------------------------------
    # CHIRP plumbing
    # ------------------------------------------------------------------
    def get_features(self):
        rf = chirp_common.RadioFeatures()
        rf.has_settings = True
        rf.has_bank = False
        rf.has_tuning_step = False
        # Memory frequencies are stored in 10 Hz units, so 12.5 kHz-offset
        # channels (e.g. GMRS 462.5625) are valid.  Tell CHIRP not to reject
        # them when pasting from other radios.
        rf.valid_tuning_steps = [2.5, 5.0, 6.25, 10.0, 12.5, 20.0, 25.0,
                                 50.0, 100.0]
        try:
            rf.has_nostep_tuning = True
        except Exception:
            pass        # attribute not present in this CHIRP version
        rf.has_name = True
        rf.valid_name_length = self.NAME_LEN
        rf.valid_characters = self.VALID_CHARSET
        rf.has_offset = True
        rf.has_mode = True
        rf.has_dtcs = True
        rf.has_rx_dtcs = True
        rf.has_dtcs_polarity = True
        rf.has_ctone = True
        rf.has_cross = True
        rf.valid_tones = self.VALID_TONES
        rf.valid_dtcs_codes = self.VALID_DCS
        rf.can_odd_split = False
        rf.can_delete = True
        rf.valid_modes = self.VALID_MODES
        rf.valid_duplexes = ["", "-", "+", "off"]
        rf.valid_tmodes = ["", "Tone", "TSQL", "DTCS", "Cross"]
        rf.valid_cross_modes = [
            "Tone->DTCS", "DTCS->Tone", "->Tone", "Tone->Tone",
            "->DTCS", "DTCS->", "DTCS->DTCS"]
        rf.valid_power_levels = self.POWER_LEVELS
        rf.valid_skips = ["", "S"]
        rf.valid_bands = self.VALID_BANDS
        rf.memory_bounds = (1, MEM_COUNT)
        return rf

    def validate_memory(self, mem):
        # The radio stores frequencies in 10 Hz units and accepts 6.25 / 12.5
        # kHz-offset channels (e.g. GMRS 462.5625).  CHIRP's generic
        # tuning-step check rejects them when pasting from other radios, so
        # drop only those messages and keep every other validation result.
        msgs = super().validate_memory(mem)
        msgs = [m for m in msgs
                if 'tuning step' not in str(m).lower()
                and 'khz step' not in str(m).lower()]
        if mem.mode == "AM" and not self._in_airband(mem.freq):
            msgs.append(chirp_common.ValidationError(
                "AM is only available from 108 to 136 MHz (airband)"))
        elif self._in_airband(mem.freq) and mem.mode != "AM":
            msgs.append(chirp_common.ValidationWarning(
                "The radio always receives AM from 108 to 136 MHz"))
        return msgs

    def _in_airband(self, freq):
        return self.AIRBAND[0] <= freq < self.AIRBAND[1]

    def process_mmap(self):
        self._memobj = bitwise.parse(MEM_FORMAT, self._mmap)

    def sync_in(self):
        try:
            data = do_download(self)
        except Exception as e:
            err = f'Error during download {e}'
            LOG.error(err)
            raise errors.RadioError(err)
        self._mmap = data
        self.process_mmap()

    def sync_out(self):
        raise errors.RadioError("HamSpot experimental UV-5RH Pro is read-only pending hardware verification")
        try:
            self._rebuild_zones()
            do_upload(self)
        except Exception as e:
            raise errors.RadioError(f"Error during upload {e}")

    @classmethod
    def match_model(cls, filedata, filename):
        # new drivers identified by metadata
        return False

    # ------------------------------------------------------------------
    # Zones
    #
    # CHIRP row N (1-based) lives in memory slot N-1.  Slots 0-63 belong to
    # Zone 1, 64-127 to Zone 2, and so on.  The radio only displays slots that
    # are listed in a zone, so the table is rebuilt from the populated slots
    # every time the image is sent to the radio (positional layout).
    # ------------------------------------------------------------------
    def _zone_names_by_range(self):
        """Existing zone names, keyed by CHIRP zone (slot // 64)."""
        names = {}
        for s in range(ZONE_MAX):
            zs = self._memobj.zones[s]
            cnt = int(zs.count)
            if 0 < cnt <= ZONE_SLOTS:
                first = (int(zs.chan[0]) << 8) | int(zs.chan[1])
                if first < MEM_COUNT:
                    nm = _cstr(zs.name)
                    if nm:
                        names.setdefault(first // ZONE_SLOTS, nm)
        return names

    def _zone_slots(self, z):
        """Populated slot numbers (0-based) of CHIRP zone z, in order."""
        lo = z * ZONE_SLOTS
        return [i for i in range(lo, lo + ZONE_SLOTS)
                if not self.get_empty(i)]

    def _rebuild_zones(self):
        used = [(z, s) for z in range(ZONE_MAX)
                for s in [self._zone_slots(z)] if s]
        if not used:
            LOG.warning("No channels programmed; leaving zone table alone")
            return
        names = self._zone_names_by_range()
        names.update(getattr(self, '_zone_name_edits', {}))

        for n in range(ZONE_MAX):
            zs = self._memobj.zones[n]
            if n < len(used):
                z, slots = used[n]
                # POSITIONAL layout, as the vendor CPS writes it: position k
                # holds slot (z * 64 + k) when that slot is populated, else
                # 0xFFFF.  Firmware v1_0_10 drops entries that are packed
                # into other positions (seen on a real radio, 2026-12-19).
                want = [(z * ZONE_SLOTS + k)
                        if (z * ZONE_SLOTS + k) in slots else 0xffff
                        for k in range(ZONE_SLOTS)]
                have = [(int(zs.chan[2 * k]) << 8) | int(zs.chan[2 * k + 1])
                        for k in range(ZONE_SLOTS)]
                if want == have:
                    # Unchanged zone: leave the record exactly as the radio
                    # or CPS wrote it (the meaning of its count byte is not
                    # yet known; CPS has written counts lower than the
                    # number of listed channels).  Only a renamed zone
                    # gets its new name.
                    edits = getattr(self, '_zone_name_edits', {})
                    if z in edits:
                        _set_cstr(zs, 'name', edits[z], ZONE_NAME_LEN)
                    continue
                zs.pad = 0xff
                zs.count = len(slots)
                for k in range(ZONE_SLOTS):
                    v = want[k]
                    zs.chan[2 * k] = v >> 8          # big-endian pair
                    zs.chan[2 * k + 1] = v & 0xff
                _set_cstr(zs, 'name', names.get(z) or "Zone %d" % (z + 1),
                          ZONE_NAME_LEN)
            else:
                zs.count = 0
                for k in range(2 * ZONE_SLOTS):
                    zs.chan[k] = 0xff
                setattr(zs, 'name', [chr(0)] * ZONE_NAME_LEN)
        self._memobj.zone_hdr.zone_cnt = len(used)
        LOG.debug("Zone table rebuilt: %s",
                  [(z + 1, len(s)) for z, s in used])

    # ------------------------------------------------------------------
    # Memories
    # ------------------------------------------------------------------
    def get_memory(self, number):
        mem = chirp_common.Memory()
        mem.number = number
        _mem = self._memobj.memory[number - 1]
        mem.freq = int(_mem.rx_freq) * 10
        if self.get_empty(number - 1):
            mem.empty = True
            return mem

        mem.name = _cstr(_mem.name)
        mem.power = self.POWER_LEVELS[_idx(_mem.power, len(self.POWER_LEVELS))]
        if self._in_airband(mem.freq):
            mem.mode = "AM"
        else:
            mem.mode = self.VALID_MODES[_mem.bandwidth]
        mem.skip = 'S' if self.get_skip(number - 1) else ""

        rx, tx = int(_mem.rx_freq), int(_mem.tx_freq)
        if tx == rx:
            mem.duplex = ''
            mem.offset = 0
        elif tx == 0:
            mem.duplex = 'off'
            mem.offset = 0
        elif tx > rx:
            mem.duplex = '+'
            mem.offset = (tx - rx) * 10
        else:
            mem.duplex = '-'
            mem.offset = (rx - tx) * 10

        self.get_tones(_mem, mem)

        mem.extra = RadioSettingGroup("Extra", "extra")
        _add_bool(mem.extra, "invert", "TX Invert", _mem.invert)
        _add_bool(mem.extra, "talkaround", "Talkaround", _mem.talkaround)
        _add_map(mem.extra, "pttid_mode", "PTT/5-Tone ID",
                 [('Off', 0), ('PTT BOT', 1), ('PTT EOT', 2),
                  ('PTT Both', 3), ('5-Tone BOT', 4),
                  ('5-Tone EOT', 8), ('5-Tone Both', 12)], _mem.pttid_mode)
        _add_map(mem.extra, "sqlch_mode", "Squelch Mode",
                 [('Off', 0), ('CTDCS', 1), ('Optional', 2), ('Both', 3)],
                 _mem.sqlch_mode)
        _add_map(mem.extra, "signaling", "Signaling",
                 [('Off', 0), ('DTMF', 2), ('2-Tone', 4), ('5-Tone', 6),
                  ('MDC', 8), ('BIIS', 12)], _mem.signaling)
        _add_map(mem.extra, "jump_mode", "Jump Freq.",
                 [('Off', 0), ('Normal', 1), ('Strict', 2)], _mem.jump_mode)
        _add_bool(mem.extra, "launch_banned", "Launch Banned",
                  _mem.launch_banned)
        _add_list(mem.extra, "dtmf", "DTMF Index",
                  [str(i) for i in range(16 + 1)], _mem.dtmf)
        _add_list(mem.extra, "twotone", "2-Tone Index",
                  [str(i) for i in range(16 + 1)], _mem.twotone)
        _add_list(mem.extra, "mdc", "MDC Index",
                  [str(i) for i in range(5 + 1)], _mem.mdc)
        _add_list(mem.extra, "emerg_sys", "Emergency System",
                  [str(i) for i in range(10 + 1)], _mem.emerg_sys)
        return mem

    def set_memory(self, mem):
        idx = mem.number - 1
        _mem = self._memobj.memory[idx]

        if mem.empty:
            self.set_empty(idx, 1)
            self.set_skip(idx, 1)       # CPS leaves empty slots skipped
            _mem.fill_raw(b'\x00')
            return

        if self.get_empty(idx):
            _mem.fill_raw(b'\x00')      # new channel: start from clean record
            self.set_empty(idx, 0)

        _mem.rx_freq = mem.freq // 10

        if mem.duplex == '+':
            _mem.tx_freq = (mem.freq + mem.offset) // 10
        elif mem.duplex == '-':
            _mem.tx_freq = (mem.freq - mem.offset) // 10
        elif mem.duplex == 'off':
            _mem.tx_freq = 0
        else:
            _mem.tx_freq = mem.freq // 10

        _set_cstr(_mem, 'name', mem.name.rstrip(), 16)
        self.set_skip(idx, 1 if mem.skip == 'S' else 0)
        if mem.mode == "AM":
            _mem.bandwidth = 1   # stored as wide FM, as CPS does
        else:
            _mem.bandwidth = self.VALID_MODES.index(mem.mode)
        _mem.power = (self.POWER_LEVELS.index(mem.power)
                      if mem.power in self.POWER_LEVELS else 2)
        self.set_tone(_mem, mem)

        for setting in mem.extra:
            setattr(_mem, setting.get_name(), _val_to_int(setting.value))

    def get_tones(self, _mem, mem):
        def decode(el):
            val = int(el)
            msb = el.get_raw()[0]
            if val == 16665 or val == 0:
                return ("", 0, None)
            if 0x80 <= msb < 0xc0:
                return ("DTCS", val % 8000, "N")
            if msb >= 0xc0:
                return ("DTCS", val % 12000, "R")
            return ("Tone", val / 10, None)
        chirp_common.split_tone_decode(
            mem, decode(_mem.tx_tone), decode(_mem.rx_tone))

    def set_tone(self, _mem, mem):
        ((txmode, txval, txpol),
         (rxmode, rxval, rxpol)) = chirp_common.split_tone_encode(mem)

        def encode(el, mode, val, pol):
            if mode == "":
                # factory images use 0x0000 for "no tone"; 0xFFFF also works.
                # Leave an existing "none" alone, otherwise write 0xFFFF.
                if int(el) not in (0, 16665):
                    el.set_raw(b'\xff\xff')
            elif mode == "Tone":
                el.set_value(int(val * 10))
            elif mode == "DTCS" and pol == "N":
                el.set_value(int(val + 8000))
            elif mode == "DTCS" and pol == "R":
                el.set_raw(bytes([(val // 100) + 0xc0,
                                  int("%02i" % (val % 100), 16)]))
        encode(_mem.tx_tone, txmode, txval, txpol)
        encode(_mem.rx_tone, rxmode, rxval, rxpol)

    def get_skip(self, chan_n):
        return self._memobj.scan_skip['bitfield'][chan_n].get_value()

    def set_skip(self, chan_n, value):
        self._memobj.scan_skip['bitfield'][chan_n].set_value(value)

    def get_empty(self, chan_n):
        return self._memobj.chan_empty['bitfield'][chan_n].get_value()

    def set_empty(self, chan_n, value):
        self._memobj.chan_empty['bitfield'][chan_n].set_value(value)

    # ------------------------------------------------------------------
    # Settings
    # ------------------------------------------------------------------
    def get_settings(self):
        top = RadioSettings()
        for build in (self._g_info, self._g_zones, self._g_basic,
                      self._g_extra, self._g_scan, self._g_progkey,
                      self._g_dtmf, self._g_dtmf_list, self._g_aprs,
                      self._g_ssid, self._g_contacts, self._g_raw):
            try:
                build(top)
            except Exception:
                LOG.exception("Settings group %s failed", build.__name__)
        return top

    def _g_info(self, top):
        di = self._memobj.dev_info
        grp = RadioSettingGroup("info", "Device Info")
        top.append(grp)
        for name, label, arr in (
                ("soft_ver", "Software Version", di.soft_ver),
                ("hard_ver", "Hardware Version", di.hard_ver),
                ("last_prog", "Last Programmed", di.last_prog)):
            rs = RadioSettingValueString(0, 16, _cstr(arr), autopad=False,
                                         charset=VALID_CHARSET)
            rs.set_mutable(False)
            grp.append(RadioSetting("dev_info." + name, label, rs))
        rs = RadioSettingValueString(0, 64, DRIVER_VERSION, autopad=False,
                                     charset=VALID_CHARSET)
        rs.set_mutable(False)
        grp.append(RadioSetting("driver_version", "Driver Version", rs))

    def _cb_zone_name(self, setting, zone):
        if not hasattr(self, '_zone_name_edits'):
            self._zone_name_edits = {}
        self._zone_name_edits[zone] = str(setting.value).strip()

    def _g_zones(self, top):
        grp = RadioSettingGroup("zones", "Zones")
        top.append(grp)
        names = self._zone_names_by_range()
        for z in range(ZONE_MAX):
            n = len(self._zone_slots(z))
            label = "Zone %d name (rows %d-%d, %d channels)" % (
                z + 1, z * ZONE_SLOTS + 1, (z + 1) * ZONE_SLOTS, n)
            _add_str(grp, "zone_name_%d" % z, label, ZONE_NAME_LEN,
                     names.get(z, "Zone %d" % (z + 1)), VALID_CHARSET,
                     self._cb_zone_name, z)

    def _cb_poweron_msg(self, setting):
        vals = [ord(c) if c in VALID_CHARSET else 32
                for c in str(setting.value)[:8]]
        vals += [0] * (8 - len(vals))
        self._memobj.power_on.power_on_char = vals

    def _cb_weather(self, setting):
        """Off = weather bit cleared, channel byte left alone (the radio
        remembers the last channel); WXn = weather bit set + channel n-1."""
        idx = setting.value.get_options().index(setting.value.get_value())
        _s = self._memobj.settings
        if idx == 0:
            _s.weather_on = 0
        else:
            _s.weather_on = 1
            _s.noaa_chan = idx - 1

    def _g_basic(self, top):
        s = "settings."
        _s = self._memobj.settings
        grp = RadioSettingGroup("settings", "Settings")
        top.append(grp)

        _add_int(grp, s + "squelch", "Squelch Level", 0, 9, _s.squelch)
        _add_bool(grp, s + "vox", "VOX", _s.vox)
        a = ['n/a'] + [str(i / 10) for i in range(10, 101, 5)]
        b = [0] + list(range(10, 100 + 1, 5))
        _add_map(grp, s + "vox_dly_detect", "VOX Delay Detect(s)",
                 list(zip(a, b)), _s.vox_dly_detect)
        _add_int(grp, s + "vox_lvl", "Vox Level", 0, 9, _s.vox_lvl)
        _add_map(grp, s + "tone_lvl", "Brightness (LCD, 1-5)",
                 [('1', 0), ('2', 1), ('3', 2), ('4', 3), ('5', 4)],
                 _s.tone_lvl)
        _add_list(grp, s + "power_on_display", "Power-on Display",
                  ['Picture', 'Message', 'Voltage'], _s.power_on_display)
        # Power-on message: 8 bytes at 0x79D0, NUL-terminated.  The radio's
        # pinyin input stores Chinese as GB2312 (2 bytes per character), which
        # CHIRP cannot display.  Such a message is left alone unless the user
        # types a replacement into the (blank) field.  The field holds at most
        # 8 characters.
        raw = [int(c) for c in self._memobj.power_on.power_on_char]
        msg = raw[:raw.index(0)] if 0 in raw else raw
        if all(32 <= b < 127 for b in msg):
            _add_str(grp, "power_on_message", "Power-on Message", 8,
                     ''.join(chr(b) for b in msg), VALID_CHARSET,
                     self._cb_poweron_msg)
        else:
            _add_str(grp, "power_on_message", "Power-on Message", 8, "",
                     VALID_CHARSET, self._cb_poweron_msg)
        # Weather: bit 4 of 0x79A6 = weather on, 0x799E = channel (kept while
        # off), bit 3 of 0x79A5 = weather alert.  The radio treats "on" and
        # "channel" as ONE control (Weather On/Off = Off, WX1 ... WX10), so
        # CHIRP shows them as one dropdown.
        cur = 0
        if int(_s.weather_on) and int(_s.noaa_chan) < len(self.WX_CHANNELS):
            cur = 1 + int(_s.noaa_chan)
        rs = RadioSetting("weather_combo", "NOAA Weather (Off / Channel)",
                          RadioSettingValueList(["Off"] + self.WX_CHANNELS,
                                                current_index=cur))
        rs.set_apply_callback(self._cb_weather)
        grp.append(rs)
        _add_bool(grp, s + "weather_alert", "NOAA Weather Alert",
                  _s.weather_alert)
        _add_bool(grp, s + "gps", "GPS", _s.gps)
        _add_list(grp, s + "gps_zone", "GPS Zone",
                  [str(i) for i in range(-12, 13)], _s.gps_zone)
        _add_bool(grp, s + "aprs", "APRS", _s.aprs)
        _add_list(grp, s + "voice_announce", "Voice Announce",
                  ['Off', 'Chinese', 'English'], _s.voice_announce)
        _add_bool(grp, s + "beep", "Key Beep", _s.beep)
        disp = ['Freq', 'Name', 'Number', 'Freq. + Name']
        _add_list(grp, s + "band_a_chandisp", "Band A Chan. Display", disp,
                  _s.band_a_chandisp)
        _add_list(grp, s + "band_b_chandisp", "Band B Chan. Display", disp,
                  _s.band_b_chandisp)
        _add_list(grp, s + "main_band", "Main Band", ['A', 'B'], _s.main_band)
        _add_list(grp, s + "band_a_wrkmode", "Band A Mode", ['VFO', 'MR'],
                  _s.band_a_wrkmode)
        _add_list(grp, s + "band_b_wrkmode", "Band B Mode", ['VFO', 'MR'],
                  _s.band_b_wrkmode)
        zones = [str(i) for i in range(1, ZONE_MAX + 1)]
        _add_list(grp, s + "band_a_workzone",
                  "Band A Zone (radio zone number)", zones,
                  _s.band_a_workzone)
        _add_list(grp, s + "band_b_workzone",
                  "Band B Zone (radio zone number)", zones,
                  _s.band_b_workzone)
        a = ['always'] + [str(i) for i in range(5, 31)]
        b = [0] + list(range(5, 31))
        _add_map(grp, s + "backlight_tm", "Backlight Time(s)",
                 list(zip(a, b)), _s.backlight_tm)
        _add_list(grp, s + "power_save_off", "Power Save Off",
                  ['Off', '1:1', '1:2', '1:4'], _s.power_save_off)
        _add_list(grp, s + "power_save_time", "Power Save Time",
                  ['5', '10', '15', '20', '25'], _s.power_save_time)
        _add_list(grp, s + "dbl_waiting", "Dual Watch",
                  ['Off', 'Double Wait', 'Signal Wait'], _s.dbl_waiting)
        _add_list(grp, s + "apo", "APO (min)",
                  ['Off', '30', '60', '120', '240', '480'], _s.apo)
        _add_list(grp, s + "tot", "TOT (s)",
                  [str(i) for i in range(0, 211, 15)], _s.tot)
        _add_list(grp, s + "tot_alert", "TOT Alert (s)",
                  [str(i) for i in range(0, 11)], _s.tot_alert)
        _add_map(grp, s + "tail_mode", "Tail Mode",
                 [("Off", 0), ("55Hz", 1), ("120deg", 2), ("180deg", 3),
                  ("240deg", 4)], _s.tail_mode)

    def _g_extra(self, top):
        s = "settings."
        _s = self._memobj.settings
        grp = RadioSettingGroup("exsettings", "Extra Settings")
        top.append(grp)
        _add_list(grp, s + "hz1750", "1750Hz",
                  ['1000Hz', '1450Hz', '1750Hz', '2100Hz'], _s.hz1750)
        _add_bool(grp, s + "falling_alarm", "Falling Alarm",
                  _s.falling_alarm)
        _add_bool(grp, s + "alone_worker", "Alone Worker", _s.alone_worker)
        _add_bool(grp, s + "enhance_func", "Enhance Function",
                  _s.enhance_func)
        _add_list(grp, s + "disp_reverse", "LCD DIR",
                  ['STAN', 'FAIL'], _s.disp_reverse)
        _add_list(grp, s + "language", "Language", ['English', 'Chinese'],
                  _s.language)
        _add_int(grp, s + "lone_wrk_remind", "Lone Worker Remind (s)",
                 0, 255, _s.lone_wrk_remind)
        _add_int(grp, s + "lone_wrk_resp", "Lone Worker Response (min)",
                 0, 255, _s.lone_wrk_resp)

    def _g_scan(self, top):
        sf = self._memobj.scan_freq
        sm = self._memobj.scan_menu
        grp = RadioSettingGroup("scanmenu", "Scan Settings")
        top.append(grp)
        # Stored as BCD in units of 100 kHz (1360 = 136.0 MHz).
        _add_int(grp, "scan_freq.lower_freq",
                 "Scan Lower Limit (x100 kHz, 1360 = 136.0 MHz)",
                 1080, 5200, int(sf.lower_freq))
        _add_int(grp, "scan_freq.upper_freq",
                 "Scan Upper Limit (x100 kHz, 1740 = 174.0 MHz)",
                 1080, 5200, int(sf.upper_freq))
        _add_list(grp, "scan_menu.scan_mode", "Scan Mode",
                  ['TO', 'CO', 'SO'], sm.scan_mode)
        a = [str(i / 10) for i in range(5, 51)]
        _add_map(grp, "scan_menu.flyback", "Flyback Time",
                 list(zip(a, range(5, 51))), sm.flyback)
        a = [str(i / 10) for i in range(1, 51)]
        opmap = list(zip(a, range(1, 51)))
        _add_map(grp, "scan_menu.rx_recovery", "RX Recovery Delay (s)",
                 opmap, sm.rx_recovery)
        _add_map(grp, "scan_menu.tx_recovery", "TX Recovery Delay (s)",
                 opmap, sm.tx_recovery)
        _add_list(grp, "scan_menu.channel_rtn", "Channel Return",
                  ['selected', 'selected + current', 'last call received',
                   'last use ', 'priority', 'priority + current'],
                  sm.channel_rtn)
        _add_bool(grp, "scan_menu.priority", "Priority", sm.priority)
        _add_map(grp, "scan_menu.prio_scan_chan", "Priority Scan Channel",
                 [(str(i + 1), i) for i in range(64)], sm.prio_scan_chan)
        _add_list(grp, "scan_menu.scan_range", "Scan Range",
                  ['All', 'Memory Scan'], sm.scan_range)

    def _g_progkey(self, top):
        pk = self._memobj.prog_key
        grp = RadioSettingGroup("progkey", "Program Key")
        top.append(grp)
        opmap = [("None", 0), ("Scan On/Off", 1), ("Monitor", 2),
                 ("FM Radio", 4), ("Emergency", 5), ("GPS", 6),
                 ("Freq. Measuring", 7), ("1750Hz", 9),
                 ("Falling Alarm", 10), ("One Touch Call", 11),
                 ("Zone Change", 12), ("Battery Indicator", 13),
                 ("Tx Power", 14), ("VOX On/Off", 15)]
        for f, label in (("pf1_short", "PF1 Short"), ("pf1_long", "PF1 Long"),
                         ("pf2_short", "PF2 Short"), ("pf2_long", "PF2 Long")):
            _add_map(grp, "prog_key." + f, label, opmap, getattr(pk, f))

    def _cb_dtmf(self, setting, obj, field, size):
        _dtmf_encode(obj, field, str(setting.value), size)

    def _cb_digits(self, setting, obj, field, size):
        digits = [int(c) for c in str(setting.value) if c.isdigit()][:size]
        setattr(obj, field, digits + [0] * (size - len(digits)))

    def _g_dtmf(self, top):
        d = self._memobj.dtmf
        grp = RadioSettingGroup("dtmf", "DTMF Settings")
        top.append(grp)
        p = "dtmf."
        _add_bool(grp, p + "dtmf_ani", "DTMF ANI", d.dtmf_ani)
        _add_list(grp, p + "sending_rate", "Sending Rate (ms)",
                  ['50', '100', '200', '300', '500'], d.sending_rate)
        times = [str(i) for i in range(0, 2501, 10)]
        _add_list(grp, p + "first_tm_code", "First Time Code (ms)", times,
                  d.first_tm_code)
        _add_list(grp, p + "precarrier_tm", "Precarrier Time (ms)", times,
                  d.precarrier_tm)
        _add_map(grp, p + "delay_tm", "Delay Time(ms)",
                 [(str(i * 10), i) for i in range(1, 251)], d.delay_tm)
        _add_list(grp, p + "ptt_pause_tm", "PTT Pause Time (s)",
                  [str(i) for i in range(0, 76, 5)], d.ptt_pause_tm)
        _add_bool(grp, p + "dtmf_st", "DTMF-ST", d.dtmf_st)
        _add_int(grp, p + "auto_reset_tm", "Auto Reset Time (s)", 10, 25,
                 d.auto_reset_tm)
        sep = [("A", 0xa), ("B", 0xb), ("C", 0xc), ("D", 0xd), ("*", 0xe),
               ("#", 0xf)]
        _add_map(grp, p + "sepr_opts", "Separator Option", sep, d.sepr_opts)
        _add_map(grp, p + "group_num", "Group Option", sep, d.group_num)
        _add_list(grp, p + "decode_resp", "Decode Response",
                  ['None', 'Tone', 'Tone Reply'], d.decode_resp)
        cur = ''.join(str(int(c)) for c in d.self_id if int(c) <= 9)
        _add_str(grp, p + "self_id", "Self ID", 3, cur, "0123456789",
                 self._cb_digits, d, 'self_id', 3)
        for field, label, size in (("ptt_id", "PTT ID Online", 16),
                                   ("ptt_id_offline", "PTT ID Offline", 16),
                                   ("stun", "STUN", 11),
                                   ("kill", "KILL", 11)):
            _add_str(grp, p + field, label, size,
                     _dtmf_decode(getattr(d, field)), self.VALID_DTMF,
                     self._cb_dtmf, d, field, size)

    def _g_dtmf_list(self, top):
        grp = RadioSettingGroup("dtmf_mem", "DTMF Encode List")
        top.append(grp)
        for i in range(16):
            ent = self._memobj.dtmf_list[i]
            _add_str(grp, "dtmf_list[%d].entry" % i, "Entry%d" % (i + 1), 16,
                     _dtmf_decode(ent.entry), self.VALID_DTMF,
                     self._cb_dtmf, ent, 'entry', 16)

    def _cb_callsign(self, setting, obj, field):
        _set_cstr(obj, field, str(setting.value).upper(), 6, ' ')

    def _g_aprs(self, top):
        a = self._memobj.aprs_menu
        grp = RadioSettingGroup("aprs", "APRS Settings")
        top.append(grp)
        cs = chirp_common.CHARSET_ALPHANUMERIC
        _add_str(grp, "aprs_menu.selfid", "Self ID", 6, _cstr(a.selfid).strip(),
                 cs, self._cb_callsign, a, 'selfid')
        _add_str(grp, "aprs_menu.targetid", "Target ID", 6,
                 _cstr(a.targetid).strip(), cs, self._cb_callsign, a,
                 'targetid')
        _add_map(grp, "aprs_menu.self_ssid", "Self SSID", self.SSID_OPMAP,
                 a.self_ssid)
        _add_map(grp, "aprs_menu.target_ssid", "Target SSID", self.SSID_OPMAP,
                 a.target_ssid)
        times = [str(i) for i in range(0, 2551, 10)]
        _add_list(grp, "aprs_menu.precarrier_tm", "Precarrier Time (ms)",
                  times, a.precarrier_tm)
        _add_list(grp, "aprs_menu.code_dly_tm", "Code Delay Time (ms)",
                  times, a.code_dly_tm)

    def _g_ssid(self, top):
        grp = RadioSettingGroup("ssid", "APRS List")
        top.append(grp)
        cs = chirp_common.CHARSET_ALPHANUMERIC
        for i in range(8):
            e = self._memobj.ssid_tbl[i]
            _add_map(grp, "ssid_tbl[%d].ssid" % i, "%d: SSID" % (i + 1),
                     self.SSID_OPMAP, e.ssid)
            _add_str(grp, "ssid_tbl[%d].entry" % i, "Call Sign", 6,
                     _cstr(e.entry).strip(), cs, self._cb_callsign, e,
                     'entry')

    def _cb_contact(self, setting, obj):
        _set_cstr(obj, 'name', str(setting.value), 14)

    def _g_contacts(self, top):
        grp = RadioSettingGroup("contacts", "Contacts List")
        top.append(grp)
        for i in range(80):
            c = self._memobj.contacts[i]
            _add_int(grp, "contacts[%d].code" % i, "%d:" % (i + 1), 0, 255,
                     c.code)
            _add_str(grp, "contacts[%d].name" % i, "Name", 14, _cstr(c.name),
                     VALID_CHARSET, self._cb_contact, c)

    def _g_raw(self, top):
        """Fields whose meaning is not confirmed; edit with care."""
        _s = self._memobj.settings
        grp = RadioSettingGroup("rawset", "Advanced (unverified)")
        top.append(grp)
        _add_bool(grp, "settings.busy_lock", "Busy Lock (?)", _s.busy_lock)
        for bit in (7, 6, 5, 4):
            name = "unk_0xa5_b%d" % bit
            _add_bool(grp, "settings." + name,
                      "Unidentified bit (0x79A5 bit %d) (?)" % bit,
                      getattr(_s, name))
        _add_int(grp, "settings.auto_keypad", "Auto Keypad Lock raw (?)",
                 0, 255, _s.auto_keypad)

    def _resolve(self, name):
        """'dtmf_list[3].entry' -> (memobj element, 'entry')."""
        obj = self._memobj
        toks = name.split(".")
        for tok in toks[:-1]:
            if '[' in tok:
                t, i = tok.split("[")
                obj = getattr(obj, t)[int(i.rstrip("]"))]
            else:
                obj = getattr(obj, tok)
        return obj, toks[-1]

    def set_settings(self, settings):
        for element in settings:
            if not isinstance(element, RadioSetting):
                self.set_settings(element)
                continue
            try:
                if not element.value.get_mutable():
                    continue
                if not element.value.changed():
                    continue          # never touch values the user left alone
                if element.has_apply_callback():
                    element.run_apply_callback()
                    continue
                obj, field = self._resolve(element.get_name())
                setattr(obj, field, _val_to_int(element.value))
            except Exception:
                LOG.error("Failed applying setting %s", element.get_name())
                raise
        if getattr(self, '_zone_name_edits', None):
            self._rebuild_zones()
