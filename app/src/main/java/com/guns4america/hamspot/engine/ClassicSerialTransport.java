// SPDX-License-Identifier: GPL-3.0-or-later
package com.guns4america.hamspot.engine;

import android.annotation.SuppressLint;
import android.bluetooth.BluetoothDevice;
import android.bluetooth.BluetoothSocket;
import java.io.IOException;
import java.util.UUID;
import java.util.concurrent.*;
import java.util.concurrent.atomic.AtomicBoolean;

/** Paired, standard RFCOMM Serial Port Profile only; no raw channel guessing. */
@SuppressLint("MissingPermission")
final class ClassicSerialTransport {
    private static final UUID SPP=UUID.fromString("00001101-0000-1000-8000-00805f9b34fb");
    private ClassicSerialTransport(){}
    static SerialTransport open(BluetoothDevice device,int baud)throws IOException{
        if(device==null)throw new IOException("Select a paired Bluetooth adapter first");
        if(device.getBondState()!=BluetoothDevice.BOND_BONDED)throw new IOException("Pair the Bluetooth serial adapter in Android settings first");
        BluetoothSocket socket=device.createRfcommSocketToServiceRecord(SPP);
        AtomicBoolean timedOut=new AtomicBoolean(false);
        ScheduledExecutorService timer=Executors.newSingleThreadScheduledExecutor(r->{Thread t=new Thread(r,"HamSpot-SPP-connect");t.setDaemon(true);return t;});
        ScheduledFuture<?> deadline=timer.schedule(()->{timedOut.set(true);try{socket.close();}catch(IOException ignored){}},15000,TimeUnit.MILLISECONDS);
        boolean opened=false;
        try{
            socket.connect();
            if(timedOut.get()||Thread.currentThread().isInterrupted())throw new IOException("Bluetooth SPP connection canceled or timed out");
            deadline.cancel(false);
            SerialTransport transport=new BluetoothStreamTransport(socket.getInputStream(),socket.getOutputStream(),socket,baud,"Bluetooth Classic SPP");
            opened=true;
            return transport;
        }catch(IOException e){
            throw new IOException(timedOut.get()?"Bluetooth SPP connection timed out. Make sure the paired adapter supports Serial Port Profile.":"Bluetooth SPP connection failed: "+e.getMessage()+". Check the adapter and pairing.",e);
        }finally{
            deadline.cancel(false);timer.shutdownNow();
            if(!opened)try{socket.close();}catch(IOException ignored){}
        }
    }
}
