// SPDX-License-Identifier: GPL-3.0-or-later
package com.guns4america.hamspot.engine;
import java.util.Arrays;
import java.util.HexFormat;
import java.io.IOException;

public class NicfwWriteGateTest {
    static String hex(byte[] b){return HexFormat.of().formatHex(b);}
    static byte[] block(byte[] image,int address){
        byte[] frame=new byte[135];
        frame[0]=(byte)0xaa;frame[1]=0x40;
        for(int i=0;i<4;i++)frame[i+2]=(byte)(address>>(8*i));
        System.arraycopy(image,address-NicfwWriteGate.START,frame,6,128);
        int sum=0;
        for(int i=2;i<134;i++)sum+=frame[i]&255;
        frame[134]=(byte)sum;
        return frame;
    }
    interface Checked {void run() throws IOException;}
    static void rejects(Checked t)throws Exception{
        try{t.run();throw new AssertionError("Unauthorized operation accepted");}
        catch(IOException expected){}
    }
    public static void main(String[] args)throws Exception{
        byte[] old=new byte[NicfwWriteGate.SIZE];
        Arrays.fill(old,(byte)0xff);
        int p=4*62;
        old[p]=1;old[p+1]=2;old[p+2]=3;old[p+3]=4;
        Arrays.fill(old,p+32,p+62,(byte)' ');
        old[p+32]='A';
        byte[] staged=old.clone();staged[p+32]='B';
        byte[] invalid=staged.clone();invalid[p]=2;
        rejects(()->new NicfwWriteGate(hex(old),hex(invalid)));
        byte[] added=staged.clone();added[p+62+32]='C';
        rejects(()->new NicfwWriteGate(hex(old),hex(added)));
        byte[] protectedField=staged.clone();protectedField[p+21]=3;
        rejects(()->new NicfwWriteGate(hex(old),hex(protectedField)));
        byte[] deleted=old.clone();Arrays.fill(deleted,p,p+8,(byte)0);deleted[p+24]=0;deleted[p+25]=0;
        new NicfwWriteGate(hex(old),hex(deleted));
        byte[] invalidDeletion=deleted.clone();invalidDeletion[p+32]='X';
        rejects(()->new NicfwWriteGate(hex(old),hex(invalidDeletion)));
        NicfwWriteGate gate=new NicfwWriteGate(hex(old),hex(staged));
        rejects(()->gate.authorize(new byte[]{(byte)0xaa,0x48}));
        rejects(()->gate.authorize(block(staged,NicfwWriteGate.START+128)));
        byte[] corrupt=block(staged,NicfwWriteGate.START);corrupt[134]++;
        rejects(()->gate.authorize(corrupt));
        for(int address=NicfwWriteGate.START;address<NicfwWriteGate.END;address+=128){
            if(address==NicfwWriteGate.START+256)rejects(()->gate.authorize(block(old,NicfwWriteGate.START+256)));
            gate.authorize(block(staged,address));
        }
        rejects(()->gate.authorize(new byte[]{(byte)0xaa,0x50}));
        gate.authorize(new byte[]{(byte)0xaa,0x48});
        gate.authorize(new byte[]{(byte)0xaa,0x50});
        rejects(()->gate.authorize(new byte[]{(byte)0xaa,0x50}));
        System.out.println("nicFW independent write authorization passed");
    }
}
