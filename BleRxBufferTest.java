// SPDX-License-Identifier: GPL-3.0-or-later
package com.guns4america.hamspot.engine;

import java.io.IOException;
import java.util.Arrays;
import java.util.concurrent.*;

public final class BleRxBufferTest {
    static void assertTrue(boolean value) { if (!value) throw new AssertionError(); }
    static void expectFailure(BleRxBuffer b, String reason) throws Exception {
        try { b.read(new byte[1], 50); throw new AssertionError("expected failure"); }
        catch (IOException e) { assertTrue(e.getMessage().contains(reason)); }
    }
    public static void main(String[] args) throws Exception {
        BleRxBuffer b = new BleRxBuffer(8);
        b.offer(new byte[]{1,2,3,4,5,6});
        byte[] target = new byte[4];
        assertTrue(b.read(target, 10)==4 && Arrays.equals(target,new byte[]{1,2,3,4}));
        b.offer(new byte[]{7,8,9,10,11,12});
        byte[] all = new byte[8];
        assertTrue(b.read(all, 10)==8 && Arrays.equals(all,new byte[]{5,6,7,8,9,10,11,12}));
        assertTrue(b.read(target, 15)==0);
        b.offer(new byte[]{1,2}); b.clear(); assertTrue(b.read(target, 10)==0);
        ExecutorService executor = Executors.newSingleThreadExecutor();
        try {
            Future<Integer> notified = executor.submit(()->b.read(target, 500));
            b.offer(new byte[]{21,22}); assertTrue(notified.get(1,TimeUnit.SECONDS)==2 && target[0]==21 && target[1]==22);
            Future<Integer> disconnected = executor.submit(()->b.read(target, 5000));
            b.fail("disconnected");
            try { disconnected.get(1,TimeUnit.SECONDS);throw new AssertionError("expected disconnect"); }
            catch (ExecutionException ex) { assertTrue(ex.getCause() instanceof IOException); }
            expectFailure(b,"disconnected");
        } finally { executor.shutdownNow(); }
        BleRxBuffer overflow = new BleRxBuffer(2);
        overflow.offer(new byte[]{1,2,3});
        expectFailure(overflow,"overflow");
        overflow.offer(new byte[]{4});
        expectFailure(overflow,"overflow");
        System.out.println("BLE FIFO: order, wraparound, timeout, purge, notification, disconnection and overflow passed");
    }
}
