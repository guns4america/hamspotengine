// SPDX-License-Identifier: GPL-3.0-or-later
package com.guns4america.hamspot.engine;

import java.io.IOException;
import java.util.concurrent.TimeUnit;

/** Bounded FIFO for asynchronous BLE notifications, preserving serial byte order. */
final class BleRxBuffer {
    private final byte[] data;
    private int head, size;
    private String failure;
    BleRxBuffer(int capacity) {
        if (capacity <= 0) throw new IllegalArgumentException("capacity");
        data = new byte[capacity];
    }
    synchronized void offer(byte[] value) {
        if (failure != null || value == null || value.length == 0) return;
        if (value.length > data.length - size) {
            fail("Bluetooth receive buffer overflow");
            return;
        }
        for (byte b : value) {
            data[(head + size) % data.length] = b;
            size++;
        }
        notifyAll();
    }
    synchronized int read(byte[] target, int timeoutMs) throws IOException {
        if (target.length == 0) return 0;
        long deadline = System.nanoTime() + TimeUnit.MILLISECONDS.toNanos(Math.max(1, timeoutMs));
        while (size == 0 && failure == null) {
            long left = deadline - System.nanoTime();
            if (left <= 0) return 0;
            try { TimeUnit.NANOSECONDS.timedWait(this, left); }
            catch (InterruptedException e) {
                Thread.currentThread().interrupt();
                throw new IOException("Bluetooth read canceled", e);
            }
        }
        check();
        int count = Math.min(size, target.length);
        for (int i = 0; i < count; i++) {
            target[i] = data[head];
            head = (head + 1) % data.length;
            size--;
        }
        return count;
    }
    synchronized void clear() throws IOException { check(); head = 0; size = 0; }
    synchronized void fail(String reason) {
        if (failure == null) failure = reason;
        head = 0; size = 0;
        notifyAll();
    }
    synchronized void check() throws IOException {
        if (failure != null) throw new IOException(failure);
    }
}
