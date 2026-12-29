// SPDX-License-Identifier: GPL-3.0-or-later
package com.guns4america.hamspot.engine;

import android.annotation.SuppressLint;
import android.bluetooth.*;
import android.content.Context;
import android.os.Build;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.util.Arrays;
import java.util.UUID;
import java.util.concurrent.TimeUnit;
import java.util.function.BooleanSupplier;

/** BLE UART transport; upload sessions require a complete-frame MTU and driver authorization. */
@SuppressLint("MissingPermission") // EngineActivity checks runtime permissions before discovery/connection.
final class BleSerialTransport implements SerialTransport {
    private static final int OK = BluetoothGatt.GATT_SUCCESS;
    static final UUID FF00 = shortUuid("ff00");
    static final UUID HM10 = shortUuid("ffe0");
    static final UUID NUS = UUID.fromString("6e400001-b5a3-f393-e0a9-e50e24dcca9e");
    private static final UUID CCCD = shortUuid("2902");

    private static UUID shortUuid(String id) {
        return UUID.fromString("0000" + id + "-0000-1000-8000-00805f9b34fb");
    }

    private final Object lock = new Object();
    private final BleRxBuffer buffer = new BleRxBuffer(65536);
    private final int expectedBaud;
    private final boolean uploadSession;
    private int minimumUploadFrame=37;
    private volatile boolean closed;
    private BluetoothGatt gatt;
    private volatile BluetoothGattCharacteristic rx;
    private BluetoothGattCharacteristic tx, controlTx;
    private volatile BluetoothGattCharacteristic controlRx;
    private BluetoothGattCharacteristic pendingDescriptor, pendingWrite;
    private final StringBuilder controlReply = new StringBuilder();
    private boolean resetPending, resetDisconnected, knownTidradio;
    private int measuredBaud = -1;
    private String controlStatus = "";
    private boolean connected, servicesDone, mtuDone, descriptorDone, writeDone;
    private int mtu = 23, serviceStatus, descriptorStatus, writeStatus, writeType;
    private String failure, profile;

    private BleSerialTransport(int expectedBaud, boolean uploadSession) { this.expectedBaud = expectedBaud; this.uploadSession = uploadSession; }

    static BleSerialTransport open(Context context, BluetoothDevice device, int expectedBaud)
            throws IOException { return open(context, device, expectedBaud, false); }

    static BleSerialTransport open(Context context, BluetoothDevice device, int expectedBaud, boolean uploadSession)
            throws IOException {
        return open(context,device,expectedBaud,uploadSession,false,37);
    }

    static BleSerialTransport open(Context context, BluetoothDevice device, int expectedBaud, boolean uploadSession, boolean externalOnly, int minimumUploadFrame)
            throws IOException {
        if (device == null) throw new IOException("Select a Bluetooth radio first");
        BleSerialTransport session = new BleSerialTransport(expectedBaud, uploadSession);
        boolean opened = false;
        try {
            session.connect(context, device);
            session.probeAdapter(device);
            session.minimumUploadFrame=minimumUploadFrame;
            if (uploadSession && (externalOnly || session.knownTidradio || (TidradioControl.isTidradio(device.getName()) && !"TIDRADIO".equalsIgnoreCase(device.getName()))) && (!session.knownTidradio || session.measuredBaud!=expectedBaud))
                throw new IOException("TD-BL adapter baud must be verified first. Read the selected radio before writing.");
            if (session.measuredBaud > 0 && session.measuredBaud != expectedBaud) {
                if (uploadSession || !session.knownTidradio || TidradioControl.code(expectedBaud) < 0)
                    throw new IOException("Adapter baud " + session.measuredBaud + " differs from radio baud " + expectedBaud + ". Use a compatible adapter or read first.");
                session.changeBaudAndReset(expectedBaud);
                session.close();
                try { Thread.sleep(6500); }
                catch (InterruptedException e) {
                    Thread.currentThread().interrupt();
                    throw new IOException("Bluetooth reconnection canceled", e);
                }
                session = new BleSerialTransport(expectedBaud, false);
                session.connect(context, device);
                session.probeAdapter(device);
                if (session.measuredBaud != expectedBaud)
                    throw new IOException("Could not verify adapter baud after reset. Expected " + expectedBaud + ", measured " + session.measuredBaud);
                session.controlStatus = "OEM baud corrected and verified";
            }
            if (uploadSession && !session.supportsUpload()) throw new IOException("Bluetooth packet size too small for a complete radio write frame (" + session.name() + "). Use USB instead.");
            opened = true;
            return session;
        } catch (SecurityException e) {
            throw new IOException("Bluetooth permission unavailable", e);
        } finally {
            if (!opened) session.close();
        }
    }

    private final BluetoothGattCallback callback = new BluetoothGattCallback() {
        @Override public void onConnectionStateChange(BluetoothGatt source, int status, int state) {
            synchronized (lock) {
                if (closed) return;
                if (state == BluetoothProfile.STATE_DISCONNECTED && resetPending) {
                    resetDisconnected = true; lock.notifyAll(); return;
                }
                if (status != OK || state == BluetoothProfile.STATE_DISCONNECTED) {
                    fail("Bluetooth disconnected (GATT status " + status + ")");
                } else if (state == BluetoothProfile.STATE_CONNECTED) {
                    connected = true;
                    lock.notifyAll();
                }
            }
        }
        @Override public void onServicesDiscovered(BluetoothGatt source, int status) {
            synchronized (lock) {
                if (closed) return;
                serviceStatus = status; servicesDone = true; lock.notifyAll();
            }
        }
        @Override public void onMtuChanged(BluetoothGatt source, int value, int status) {
            synchronized (lock) {
                if (closed) return;
                if (status == OK && value >= 23) mtu = value;
                mtuDone = true; lock.notifyAll();
            }
        }
        @Override public void onDescriptorWrite(BluetoothGatt source, BluetoothGattDescriptor d, int status) {
            synchronized (lock) {
                if (closed || pendingDescriptor == null || d.getCharacteristic() != pendingDescriptor ||
                        !CCCD.equals(d.getUuid())) return;
                descriptorStatus = status; descriptorDone = true; lock.notifyAll();
            }
        }
        @Override public void onCharacteristicWrite(BluetoothGatt source, BluetoothGattCharacteristic c, int status) {
            synchronized (lock) {
                if (closed || c != pendingWrite) return;
                writeStatus = status; writeDone = true; lock.notifyAll();
            }
        }
        @Override public void onCharacteristicChanged(BluetoothGatt source,
                BluetoothGattCharacteristic c, byte[] value) {
            receive(c, value);
        }
        @Override public void onCharacteristicChanged(BluetoothGatt source, BluetoothGattCharacteristic c) {
            if (Build.VERSION.SDK_INT < 33) receive(c, c.getValue());
        }
    };

    private void receive(BluetoothGattCharacteristic c, byte[] value) {
        if (closed || value == null) return;
        if (c == rx) buffer.offer(value);
        else if (c == controlRx) {
            synchronized (lock) {
                for (byte b : value) {
                    int v = b & 255;
                    if ((v == 10 || v == 13 || (v >= 32 && v <= 126)) && controlReply.length() < 512)
                        controlReply.append((char)v);
                }
                lock.notifyAll();
            }
        }
    }

    // Call only while holding lock. A link error is terminal; never retry a possibly sent frame.
    private void fail(String message) {
        if (failure == null) failure = message;
        buffer.fail(failure);
        lock.notifyAll();
    }

    private void check() throws IOException {
        if (failure != null) throw new IOException(failure);
        if (closed) throw new IOException("Bluetooth session closed");
        buffer.check();
    }

    private void await(BooleanSupplier done, int timeoutMs, String stage) throws IOException {
        long deadline = System.nanoTime() + TimeUnit.MILLISECONDS.toNanos(Math.max(1, timeoutMs));
        while (!done.getAsBoolean()) {
            check();
            long left = deadline - System.nanoTime();
            if (left <= 0) {
                fail("Bluetooth timed out: " + stage);
                throw new IOException(failure);
            }
            try { TimeUnit.NANOSECONDS.timedWait(lock, left); }
            catch (InterruptedException e) {
                Thread.currentThread().interrupt();
                fail("Bluetooth operation canceled");
                throw new IOException(failure, e);
            }
        }
        check();
    }

    private void connect(Context context, BluetoothDevice device) throws IOException {
        synchronized (lock) {
            gatt = device.connectGatt(context.getApplicationContext(), false, callback,
                    BluetoothDevice.TRANSPORT_LE);
            if (gatt == null) throw new IOException("Could not open Bluetooth connection");
            await(() -> connected, 15000, "connecting");
            if (!gatt.discoverServices()) throw new IOException("Could not discover Bluetooth services");
            await(() -> servicesDone, 10000, "discovering services");
            if (serviceStatus != OK) throw new IOException("Bluetooth service discovery failed: " + serviceStatus);
            chooseProfile();
            if (gatt.requestMtu(247)) await(() -> mtuDone, 6000, "negotiating packet size");
            subscribe(rx);
        }
    }

    // GATT operations are serialized under lock; callbacks match the active characteristic.
    private void subscribe(BluetoothGattCharacteristic characteristic) throws IOException {
        if (!gatt.setCharacteristicNotification(characteristic, true))
            throw new IOException("Could not enable Bluetooth notifications");
        BluetoothGattDescriptor descriptor = characteristic.getDescriptor(CCCD);
        if (descriptor == null) throw new IOException("Bluetooth UART notification descriptor missing");
        byte[] value = (characteristic.getProperties() & BluetoothGattCharacteristic.PROPERTY_NOTIFY) != 0
                ? BluetoothGattDescriptor.ENABLE_NOTIFICATION_VALUE
                : BluetoothGattDescriptor.ENABLE_INDICATION_VALUE;
        pendingDescriptor = characteristic;
        descriptorDone = false;
        boolean started;
        if (Build.VERSION.SDK_INT >= 33) {
            started = gatt.writeDescriptor(descriptor, value) == BluetoothStatusCodes.SUCCESS;
        } else {
            descriptor.setValue(value);
            started = gatt.writeDescriptor(descriptor);
        }
        if (!started) throw new IOException("Could not subscribe to Bluetooth UART");
        await(() -> descriptorDone, 6000, "subscribing to notifications");
        pendingDescriptor = null;
        if (descriptorStatus != OK)
            throw new IOException("Bluetooth notification subscription failed: " + descriptorStatus);
    }

    private boolean beginWrite(BluetoothGattCharacteristic characteristic, byte[] value, int type) {
        pendingWrite = characteristic;
        writeDone = false;
        if (Build.VERSION.SDK_INT >= 33)
            return gatt.writeCharacteristic(characteristic, value, type) == BluetoothStatusCodes.SUCCESS;
        characteristic.setWriteType(type);
        characteristic.setValue(value);
        return gatt.writeCharacteristic(characteristic);
    }

    private String command(String command) throws IOException {
        controlReply.setLength(0);
        if (!beginWrite(controlTx, (command + "\r\n").getBytes(StandardCharsets.US_ASCII),
                BluetoothGattCharacteristic.WRITE_TYPE_DEFAULT))
            throw new IOException("Adapter control write could not start");
        await(() -> writeDone, 3000, "writing adapter control command");
        pendingWrite = null;
        if (writeStatus != OK) throw new IOException("Adapter control write failed: " + writeStatus);
        // A missing OEM reply is non-fatal for fixed-baud variants.
        long deadline = System.nanoTime() + TimeUnit.MILLISECONDS.toNanos(1500);
        while (!TidradioControl.ok(controlReply.toString())) {
            check();
            long remaining = deadline - System.nanoTime();
            if (remaining <= 0) break;
            try { TimeUnit.NANOSECONDS.timedWait(lock, remaining); }
            catch (InterruptedException e) {
                Thread.currentThread().interrupt();
                throw new IOException("Adapter control query canceled", e);
            }
        }
        return controlReply.toString();
    }

    private void probeAdapter(BluetoothDevice device) throws IOException {
        synchronized (lock) {
            if (!"FF00 UART".equals(profile)) return;
            BluetoothGattService service = gatt.getService(FF00);
            boolean adapterIdentity = TidradioControl.isTidradio(device.getName());
            BluetoothGattCharacteristic in = service.getCharacteristic(shortUuid("ff21"));
            BluetoothGattCharacteristic out = service.getCharacteristic(shortUuid("ff22"));
            if (in == null || out == null || in.getDescriptor(CCCD) == null ||
                    (in.getProperties() & (BluetoothGattCharacteristic.PROPERTY_NOTIFY |
                     BluetoothGattCharacteristic.PROPERTY_INDICATE)) == 0 ||
                    (out.getProperties() & BluetoothGattCharacteristic.PROPERTY_WRITE) == 0) {
                controlStatus = "OEM baud channel absent";
                return;
            }
            // Do not probe a native radio or an arbitrary FF00 gadget.
            if (!adapterIdentity) {
                controlStatus = "OEM channel present, adapter identity not confirmed";
                return;
            }
            knownTidradio = true; controlRx = in; controlTx = out;
            subscribe(controlRx);
            String reply = command("AT+BAUD?");
            measuredBaud = TidradioControl.baud(reply);
            controlStatus = measuredBaud > 0 ? "OEM baud verified" : "OEM baud query unanswered";
            // Prefer acknowledged data writes on an identified external programmer.
            if ((tx.getProperties() & BluetoothGattCharacteristic.PROPERTY_WRITE) != 0)
                writeType = BluetoothGattCharacteristic.WRITE_TYPE_DEFAULT;
        }
    }

    private void changeBaudAndReset(int baud) throws IOException {
        synchronized (lock) {
            if (uploadSession || !knownTidradio || controlTx == null || TidradioControl.code(baud) < 0)
                throw new IOException("Adapter baud change not authorized");
            if (!TidradioControl.ok(command("AT+BAUD=" + TidradioControl.code(baud))))
                throw new IOException("Adapter did not acknowledge baud configuration");
            resetPending = true;
            controlReply.setLength(0);
            if (!beginWrite(controlTx, "AT+RST\r\n".getBytes(StandardCharsets.US_ASCII),
                    BluetoothGattCharacteristic.WRITE_TYPE_DEFAULT))
                throw new IOException("Adapter reset could not start");
            await(() -> writeDone || resetDisconnected, 4000, "resetting adapter baud");
            // Some TIDRADIO firmware drops the ATT link before Android receives the reset write ACK.
            // GATT 133 here is an uncertain reset, not a successful baud change.
            // open() must reconnect and verify the actual baud before any radio data is sent.
            if (!resetDisconnected && writeStatus != OK && writeStatus != 133)
                throw new IOException("Adapter reset failed: " + writeStatus);
            pendingWrite = null;
        }
    }

    private boolean select(UUID service, UUID receive, UUID transmit, String label) {
        BluetoothGattService s = gatt.getService(service);
        if (s == null) return false;
        BluetoothGattCharacteristic in = s.getCharacteristic(receive);
        BluetoothGattCharacteristic out = s.getCharacteristic(transmit);
        if (in == null || out == null || in.getDescriptor(CCCD) == null) return false;
        int readProperties = in.getProperties(), writeProperties = out.getProperties();
        if ((readProperties & (BluetoothGattCharacteristic.PROPERTY_NOTIFY |
                BluetoothGattCharacteristic.PROPERTY_INDICATE)) == 0 ||
                (writeProperties & (BluetoothGattCharacteristic.PROPERTY_WRITE |
                BluetoothGattCharacteristic.PROPERTY_WRITE_NO_RESPONSE)) == 0) return false;
        rx = in; tx = out; profile = label;
        writeType = (writeProperties & BluetoothGattCharacteristic.PROPERTY_WRITE_NO_RESPONSE) != 0
                ? BluetoothGattCharacteristic.WRITE_TYPE_NO_RESPONSE
                : BluetoothGattCharacteristic.WRITE_TYPE_DEFAULT;
        return true;
    }

    private void chooseProfile() throws IOException {
        // Explicit UART profiles only. Never transmit to arbitrary GATT characteristics.
        if (select(FF00, shortUuid("ff01"), shortUuid("ff02"), "FF00 UART")) return;
        if (select(NUS, UUID.fromString("6e400003-b5a3-f393-e0a9-e50e24dcca9e"),
                UUID.fromString("6e400002-b5a3-f393-e0a9-e50e24dcca9e"), "Nordic UART")) return;
        if (select(HM10, shortUuid("ffe1"), shortUuid("ffe1"), "HM-10 UART")) return;
        StringBuilder services = new StringBuilder();
        for (BluetoothGattService s : gatt.getServices()) {
            if (services.length() > 450) break;
            services.append(s.getUuid()).append(' ');
        }
        throw new IOException("No supported Bluetooth serial service. Discovered: " + services);
    }

    @Override public String name() {
        return "Bluetooth LE (" + profile + ", MTU " + mtu +
                (controlStatus.isEmpty() ? "" : ", " + controlStatus) +
                (measuredBaud > 0 ? ", adapter " + measuredBaud + " baud" : "") + ")";
    }
    @Override public boolean supportsUpload() { return uploadSession && profile != null && mtu - 3 >= minimumUploadFrame; }
    boolean externalProgrammer() { return knownTidradio; }
    @Override public boolean hasHardwareControlLines() { return false; }
    @Override public int read(byte[] target, int timeoutMs) throws IOException {
        return buffer.read(target, timeoutMs);
    }
    @Override public void write(byte[] source, int timeoutMs) throws IOException {
        synchronized (lock) {
            check();
            int payload = Math.min(512, mtu - 3);
            if (knownTidradio && !uploadSession) payload = Math.min(payload, 20);
            // During guarded TD-H8 uploads the entire 37-byte block must fit one GATT write.
            if (uploadSession && source.length > payload) throw new IOException("Bluetooth upload frame exceeds negotiated packet size");
            long deadline = System.nanoTime() + TimeUnit.MILLISECONDS.toNanos(Math.max(1, timeoutMs));
            for (int offset = 0; offset < source.length; ) {
                check();
                int remaining = (int) TimeUnit.NANOSECONDS.toMillis(deadline - System.nanoTime());
                if (remaining <= 0) {
                    fail("Bluetooth serial write timed out");
                    throw new IOException(failure);
                }
                int end = Math.min(source.length, offset + payload);
                byte[] frame = Arrays.copyOfRange(source, offset, end);
                boolean started = beginWrite(tx, frame, writeType);
                if (!started) {
                    fail("Bluetooth serial write could not start");
                    throw new IOException(failure);
                }
                await(() -> writeDone, remaining, "sending serial bytes");
                if (writeStatus != OK) {
                    fail("Bluetooth serial write failed: " + writeStatus);
                    throw new IOException(failure);
                }
                pendingWrite = null;
                offset = end;
            }
        }
    }

    @Override public void setParameters(int baud, int bits, int stopBits, int parity) throws IOException {
        // Native BLE UART has a fixed serial configuration; don't silently accept driver changes.
        if (baud != expectedBaud || bits != 8 || stopBits != 1 || parity != 0)
            throw new IOException("Bluetooth UART cannot change serial baud/framing");
    }
    @Override public void setDTR(boolean value) throws IOException {
        if (value) throw new IOException("Bluetooth UART does not support DTR");
    }
    @Override public void setRTS(boolean value) throws IOException {
        if (value) throw new IOException("Bluetooth UART does not support RTS");
    }
    @Override public void purgeHwBuffers(boolean write, boolean read) throws IOException {
        // Writes are synchronous, so there is no local output queue to purge.
        if (read) buffer.clear();
    }
    @Override public void close() {
        BluetoothGatt connection;
        synchronized (lock) {
            if (closed) return;
            closed = true; fail("Bluetooth session closed"); connection = gatt; gatt = null;
        }
        if (connection != null) {
            try { connection.disconnect(); } catch (Exception ignored) {}
            try { connection.close(); } catch (Exception ignored) {}
        }
    }
}
