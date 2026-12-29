// SPDX-License-Identifier: GPL-3.0-or-later
package com.guns4america.hamspot.engine;
public final class TidradioControlTest {
    private static void check(boolean ok) { if (!ok) throw new AssertionError(); }
    public static void main(String[] args) {
        check(TidradioControl.isTidradio("TIDRADIO KIT"));
        check(TidradioControl.isTidradio("TD-BL2"));
        check(!TidradioControl.isTidradio("TD-H8"));
        check(!TidradioControl.isTidradio(null));
        check(TidradioControl.baud("+BAUD: 115200bps\r\nOK") == 115200);
        check(TidradioControl.baud("\r\n+BAUD: 9600bps\r\nOK\r\n") == 9600);
        check(TidradioControl.baud("+BAUD: 38400bps") == -1);
        check(TidradioControl.baud("OK") == -1);
        check(TidradioControl.ok("\r\nOK\r\n"));
        check(!TidradioControl.ok("NOTOK"));
        check(TidradioControl.code(9600) == 2 && TidradioControl.code(38400) == 5 &&
              TidradioControl.code(57600) == 6 && TidradioControl.code(115200) == 7);
        check(TidradioControl.code(19200) == -1);
        System.out.println("TIDRADIO identity, baud reply, acknowledgement and supported-rate tests passed");
    }
}