// SPDX-License-Identifier: GPL-3.0-or-later
package com.guns4america.hamspot.engine;

import java.io.*;
import java.util.Arrays;
import java.util.concurrent.*;
import java.util.concurrent.atomic.AtomicBoolean;

/** Fixed-format serial byte stream for an already configured wireless UART adapter.
 * Reads are bounded and ordered; a timeout or transport failure closes the link.
 * A successful socket write does not authorize radio programming. */
final class BluetoothStreamTransport implements SerialTransport {
    private final InputStream in;
    private final OutputStream out;
    private final Closeable endpoint;
    private final int expectedBaud;
    private final String label;
    private final BleRxBuffer rx = new BleRxBuffer(65536);
    private final AtomicBoolean closed = new AtomicBoolean(false);
    private final ScheduledExecutorService watchdog = Executors.newSingleThreadScheduledExecutor(r -> {
        Thread t=new Thread(r,"HamSpot-SPP-watchdog");t.setDaemon(true);return t;
    });
    private final Object writeLock = new Object();
    private final Thread reader;
    BluetoothStreamTransport(InputStream in,OutputStream out,Closeable endpoint,int expectedBaud,String label) {
        this.in=in;this.out=out;this.endpoint=endpoint;this.expectedBaud=expectedBaud;this.label=label;
        reader=new Thread(this::receive,"HamSpot-SPP-reader");reader.setDaemon(true);reader.start();
    }
    private void receive(){
        byte[] data=new byte[1024];
        try {
            while(!closed.get()){
                int n=in.read(data);
                if(n<0)throw new EOFException("Bluetooth serial stream disconnected");
                if(n==0)continue;
                rx.offer(Arrays.copyOf(data,n));
                rx.check();
            }
        }catch(IOException|RuntimeException e){abort("Bluetooth serial read failed: "+e.getMessage());}
    }
    private void abort(String reason){
        rx.fail(reason);
        if(closed.compareAndSet(false,true)){
            try{endpoint.close();}catch(IOException ignored){}
            watchdog.shutdownNow();
            readerInterrupt();
        }
    }
    private void readerInterrupt(){if(Thread.currentThread()!=reader)reader.interrupt();}
    @Override public String name(){return label;}
    @Override public boolean supportsUpload(){return false;}
    @Override public boolean hasHardwareControlLines(){return false;}
    @Override public int read(byte[] destination,int timeoutMs)throws IOException{return rx.read(destination,timeoutMs);}
    @Override public void write(byte[] source,int timeoutMs)throws IOException{
        synchronized(writeLock){
            rx.check();
            ScheduledFuture<?> timeout;
            try{timeout=watchdog.schedule(()->abort("Bluetooth serial write timed out"),Math.max(1,timeoutMs),TimeUnit.MILLISECONDS);}
            catch(RejectedExecutionException e){throw new IOException("Bluetooth serial link closed",e);}
            try{
                out.write(source);out.flush();rx.check();
            }catch(IOException|RuntimeException e){abort("Bluetooth serial write failed: "+e.getMessage());rx.check();throw new IOException("Bluetooth serial write failed",e);}
            finally{timeout.cancel(false);}
        }
    }
    @Override public void setParameters(int baud,int bits,int stopBits,int parity)throws IOException{
        // Android USB serial constants: STOPBITS_1=1, PARITY_NONE=0.
        if(baud!=expectedBaud||bits!=8||stopBits!=1||parity!=0)
            throw new IOException("Bluetooth adapter cannot change serial baud/framing. Configure the adapter for the selected radio or use USB.");
    }
    @Override public void setDTR(boolean value)throws IOException{if(value)throw new IOException("Bluetooth adapter does not support DTR");}
    @Override public void setRTS(boolean value)throws IOException{if(value)throw new IOException("Bluetooth adapter does not support RTS");}
    @Override public void purgeHwBuffers(boolean write,boolean read)throws IOException{rx.check();if(read)rx.clear();}
    @Override public void close(){abort("Bluetooth serial link closed");}
}
