// SPDX-License-Identifier: GPL-3.0-or-later
package com.guns4america.hamspot.engine;

import java.util.Locale;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/** TIDRADIO OEM UART control, distinct from radio serial traffic. */
final class TidradioControl {
    private TidradioControl() {}
    private static final Pattern BAUD = Pattern.compile("(?i)\\+BAUD:\\s*(\\d{3,7})\\s*(?:bps)?");
    static boolean isTidradio(String name) {
        if (name == null) return false;
        String value = name.toUpperCase(Locale.ROOT);
        return value.equals("TIDRADIO") || value.contains("TIDRADIO KIT") || value.contains("TIDRADIO BL") || value.contains("TIDRADIO PROGRAM") || value.contains("TIDRADIO ADAPTER") || value.contains("TID RADIO KIT") ||
               value.contains("TD-BL") || value.contains("TD BL") || value.contains("TDBL");
    }
    static int baud(String reply) {
        Matcher match = BAUD.matcher(reply);
        if (!match.find() || !ok(reply)) return -1;
        try { return Integer.parseInt(match.group(1)); }
        catch (NumberFormatException e) { return -1; }
    }
    static boolean ok(String text) {
        return Pattern.compile("(?:^|[\\r\\n])OK(?:$|[\\r\\n])").matcher(text.trim()).find();
    }
    static int code(int baud) {
        switch (baud) {
            case 9600: return 2;
            case 38400: return 5;
            case 57600: return 6;
            case 115200: return 7;
            default: return -1;
        }
    }
}