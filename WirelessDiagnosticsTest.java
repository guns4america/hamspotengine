// SPDX-License-Identifier: GPL-3.0-or-later
package com.guns4america.hamspot.engine;
public final class WirelessDiagnosticsTest {
    private static void check(boolean ok){if(!ok)throw new AssertionError("Diagnostic assertion failed");}
    public static void main(String[] args){
        String error=WirelessDiagnostics.failureCategory("No supported Bluetooth serial service. Discovered: private-value", "Adapter connection / service discovery");
        check(error.equals("No supported UART service discovered"));
        String report=WirelessDiagnostics.format(false,"Advertised: Nordic UART",9600,false,"Not connected","Adapter connection / service discovery",false,-1,"",error,0,0,0,1250);
        check(report.contains("Result: Failed")&&report.contains("No bytes received")&&report.contains("adapter baud shown in transport when verified")&&!report.contains("private-value"));
        report=WirelessDiagnostics.format(true,"Paired; SPP service not confirmed",115200,false,"Bluetooth Classic SPP","Backup and identity checks",true,24,"","",12,32000,1,2000);
        check(report.contains("Read completed")&&report.contains("RX 32000 B")&&report.contains("115200 baud"));
        report=WirelessDiagnostics.format(false,"Advertised: FF00 UART",9600,true,"Bluetooth LE (FF00 UART, MTU 247)","Radio driver / clone transfer",true,1,"verified","",100,200,0,1500);
        check(report.contains("see verification status")&&report.contains("Follow-up verification: verified"));
        check(WirelessDiagnostics.failureCategory("secret 01:23:45:67:89:ab","Radio driver / clone transfer").equals("Transfer did not complete; consult the on-screen error"));
        System.out.println("WirelessDiagnosticsTest passed");
    }
}
