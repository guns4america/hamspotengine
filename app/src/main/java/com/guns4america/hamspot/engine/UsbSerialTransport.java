// SPDX-License-Identifier: GPL-3.0-or-later
package com.guns4america.hamspot.engine;

import android.hardware.usb.UsbDeviceConnection;
import android.hardware.usb.UsbManager;
import com.hoho.android.usbserial.driver.UsbSerialDriver;
import com.hoho.android.usbserial.driver.UsbSerialPort;
import java.io.IOException;

final class UsbSerialTransport implements SerialTransport {
    private final UsbDeviceConnection connection;
    private final UsbSerialPort port;

    private UsbSerialTransport(UsbDeviceConnection connection, UsbSerialPort port) {
        this.connection = connection;
        this.port = port;
    }

    static UsbSerialTransport open(UsbManager manager, UsbSerialDriver driver, int baud,
                                   boolean assertLines) throws IOException {
        if (driver == null) throw new IOException("USB cable unavailable");
        UsbDeviceConnection connection = manager.openDevice(driver.getDevice());
        if (connection == null) throw new IOException("USB device unavailable");
        UsbSerialPort port = null;
        boolean success = false;
        try {
            port = driver.getPorts().get(0);
            port.open(connection);
            port.setParameters(baud, 8, UsbSerialPort.STOPBITS_1, UsbSerialPort.PARITY_NONE);
            try { port.setDTR(assertLines); port.setRTS(assertLines); }
            catch (UnsupportedOperationException ignored) {}
            try { port.purgeHwBuffers(true, true); }
            catch (UnsupportedOperationException ignored) {}
            success = true;
            return new UsbSerialTransport(connection, port);
        } finally {
            if (!success) {
                try { if (port != null) port.close(); } catch (Exception ignored) {}
                connection.close();
            }
        }
    }

    @Override public String name() { return "USB"; }
    @Override public boolean supportsUpload() { return true; }
    @Override public boolean hasHardwareControlLines() { return true; }
    @Override public int read(byte[] target, int timeoutMs) throws IOException { return port.read(target, timeoutMs); }
    @Override public void write(byte[] source, int timeoutMs) throws IOException { port.write(source, timeoutMs); }
    @Override public void setParameters(int baud, int bits, int stopBits, int parity) throws IOException {
        port.setParameters(baud, bits, stopBits, parity);
    }
    @Override public void setDTR(boolean value) throws IOException { port.setDTR(value); }
    @Override public void setRTS(boolean value) throws IOException { port.setRTS(value); }
    @Override public void purgeHwBuffers(boolean write, boolean read) throws IOException { port.purgeHwBuffers(write, read); }
    @Override public void close() throws IOException {
        try { port.close(); } finally { connection.close(); }
    }
}
