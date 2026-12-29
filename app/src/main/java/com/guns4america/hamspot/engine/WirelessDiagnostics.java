// SPDX-License-Identifier: GPL-3.0-or-later
package com.guns4america.hamspot.engine;

import java.util.Locale;

/** Report only transport metadata, never serial frames, device names or addresses. */
final class WirelessDiagnostics {
    private WirelessDiagnostics(){}
    static String failureCategory(String message,String stage){
        String m=message==null?"":message.toLowerCase(Locale.ROOT);
        if(m.contains("no supported bluetooth serial service"))return "No supported UART service discovered";
        if(m.contains("different model")||m.contains("exact selected radio model"))return "Radio identity differs from selected model";
        if(m.contains("baud")||m.contains("framing")||m.contains("dtr")||m.contains("rts"))return "Serial configuration or hardware control lines unsupported";
        if(m.contains("permission"))return "Bluetooth permission unavailable";
        if(m.contains("subscription")||m.contains("notification")||m.contains("descriptor"))return "BLE notification subscription failed";
        if(m.contains("mtu")||m.contains("packet size"))return "BLE packet size negotiation or frame size failed";
        if(m.contains("timed out")||m.contains("timeout"))return "Timed out";
        if(m.contains("disconnect"))return "Connection lost";
        if(m.contains("pair")||m.contains("spp connection"))return "Classic SPP connection or pairing failed";
        if(m.contains("discovery")||m.contains("discover"))return "Service discovery failed";
        if(m.contains("handshake")||m.contains("acknowledg")||m.contains("identify")||m.contains("respond"))return "Radio handshake or acknowledgement failed";
        return stage.equals("Adapter connection / service discovery")?"Adapter connection failed":"Transfer did not complete; consult the on-screen error";
    }
    static String format(boolean classic,String evidence,int baud,boolean upload,String transport,String stage,boolean ok,int count,String followup,String error,int tx,int rx,int timeouts,long elapsed){
        String outcome=!ok?"Failed":upload?(count<0?"Canceled before upload":count==0?"No changes needed":"Upload completed; see verification status"):"Read completed";
        String response=rx>0?"Bytes received; "+(!ok?"driver did not complete":"driver operation completed"):"No bytes received";
        return "Last Bluetooth attempt: "+(upload?"Write":"Read")+" / "+(classic?"Classic SPP":"BLE")
            +"\n"+evidence+"\nDriver expects "+baud+" baud, 8N1 (adapter baud shown in transport when verified)"
            +"\nConnected transport: "+transport+"\nResult: "+outcome
            +(!ok?"\nStage: "+stage+(error.isEmpty()?"":" - "+error):"")
            +"\nRadio response: "+response+"\nTX "+tx+" B / RX "+rx+" B / short or timed-out reads "+timeouts
            +"\nElapsed: "+(elapsed/1000.0)+" s"
            +(followup.isEmpty()?"":"\nFollow-up verification: "+followup);
    }
}
