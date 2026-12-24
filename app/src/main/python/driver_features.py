# SPDX-License-Identifier: GPL-3.0-or-later
"""Portable CHIRP feature metadata for HamSpot. The connected driver's validation wins."""
def feature_info(radio):
    f = radio.get_features()
    return dict(nameLength=f.valid_name_length, characters=f.valid_characters,
                modes=list(f.valid_modes), duplexes=list(f.valid_duplexes),
                tones=list(f.valid_tmodes), cross=list(f.valid_cross_modes),
                ctcss=[float(x) for x in f.valid_tones],
                dcs=[str(x).zfill(3) for x in f.valid_dtcs_codes],
                polarity=list(f.valid_dtcs_pols), steps=[float(x) for x in f.valid_tuning_steps],
                skips=list(f.valid_skips), power=[str(p) for p in f.valid_power_levels],
                bands=[list(b) for b in f.valid_bands], hasName=f.has_name,
                hasMode=f.has_mode, hasOffset=f.has_offset, hasStep=f.has_tuning_step,
                hasCtcss=f.has_ctone, hasDcs=f.has_dtcs, hasRxDcs=f.has_rx_dtcs,
                hasPolarity=f.has_dtcs_polarity, hasCross=f.has_cross,
                hasComment=f.has_comment, hasBank=f.has_bank,
                variablePower=f.has_variable_power)