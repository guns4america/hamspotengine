// SPDX-License-Identifier: GPL-3.0-or-later
package com.guns4america.hamspot.engine;
import java.io.*;
import java.util.Arrays;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.TimeUnit;

public final class BluetoothStreamTransportTest {
    static void check(boolean condition){if(!condition)throw new AssertionError();}
    interface IOAction { void run()throws IOException; }
    static void reject(IOAction op,String message)throws Exception {
        try{op.run();throw new AssertionError("Expected failure: "+message);}
        catch(IOException e){check(e.getMessage().contains(message));}
    }
    static final class BlockingOutput extends OutputStream {
        final CountDownLatch closed=new CountDownLatch(1);
        @Override public void write(int b)throws IOException {
            try{if(!closed.await(3,TimeUnit.SECONDS))throw new AssertionError("watchdog did not close stream");}
            catch(InterruptedException e){Thread.currentThread().interrupt();}
            throw new IOException("closed");
        }
    }
    public static void main(String[] args)throws Exception {
        PipedOutputStream remote=new PipedOutputStream();
        PipedInputStream in=new PipedInputStream(remote,4096);
        ByteArrayOutputStream out=new ByteArrayOutputStream();
        try(BluetoothStreamTransport link=new BluetoothStreamTransport(in,out,()->{in.close();remote.close();},9600,"test-SPP")){
            check(!link.supportsUpload()&&!link.hasHardwareControlLines());
            check(link.name().equals("test-SPP"));
            link.setParameters(9600,8,1,0);link.setDTR(false);link.setRTS(false);
            reject(()->link.setParameters(115200,8,1,0),"cannot change");
            reject(()->link.setParameters(9600,7,1,0),"cannot change");
            reject(()->link.setDTR(true),"DTR");reject(()->link.setRTS(true),"RTS");
            check(link.read(new byte[8],30)==0);
            remote.write(new byte[]{1,2,3,4});remote.flush();
            byte[] actual=new byte[4];int count=0;
            while(count<4){byte[] piece=new byte[4-count];int n=link.read(piece,500);check(n>0);System.arraycopy(piece,0,actual,count,n);count+=n;}
            check(Arrays.equals(actual,new byte[]{1,2,3,4}));
            link.write(new byte[]{5,6,7},500);check(Arrays.equals(out.toByteArray(),new byte[]{5,6,7}));
            remote.close();reject(()->link.read(new byte[8],1000),"disconnected");
        }
        PipedOutputStream remote2=new PipedOutputStream();PipedInputStream in2=new PipedInputStream(remote2);
        BlockingOutput blocked=new BlockingOutput();
        try(BluetoothStreamTransport link=new BluetoothStreamTransport(in2,blocked,()->{blocked.closed.countDown();in2.close();remote2.close();},9600,"test-SPP")){
            reject(()->link.write(new byte[]{1},50),"timed out");
            reject(()->link.read(new byte[1],50),"timed out");
        }
        System.out.println("SPP stream: ordered bytes, timeout, write deadline, fixed framing, no control lines, no upload and disconnect passed");
    }
}
