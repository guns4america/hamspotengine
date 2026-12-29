// SPDX-License-Identifier: GPL-3.0-or-later
package com.guns4america.hamspot.engine;

import java.io.IOException;

/** Independent authorization for the observed nicFW channel-area upload. */
final class NicfwWriteGate {
    static final int START=0x50200, END=0x5f600, SIZE=END-START, BLOCK=128;
    private final byte[] approved;
    private int next=START, finalStage=0;

    NicfwWriteGate(String originalHex,String approvedHex) throws IOException {
        byte[] original=decode(originalHex);
        approved=decode(approvedHex);
        boolean changed=false;
        for(int offset=0;offset<SIZE;){
            int record=offset/62, slot=record-3;
            int len=Math.min(62,SIZE-offset);
            if(!same(original,approved,offset,0,len)){
                changed=true;
                if(slot<1||slot>999||len!=62)throw new IOException("nicFW VFO/tail changes denied");
                validateRecord(original,approved,offset);
            }
            offset+=len;
        }
        if(!changed)throw new IOException("nicFW no reviewed changes");
    }

    private static boolean same(byte[] a,byte[] b,int p,int first,int end){
        for(int i=first;i<end;i++)if(a[p+i]!=b[p+i])return false;
        return true;
    }
    private static long u32(byte[] b,int p){
        return (b[p]&255L)|((b[p+1]&255L)<<8)|((b[p+2]&255L)<<16)|((b[p+3]&255L)<<24);
    }
    private static boolean empty(byte[] b,int p){long rx=u32(b,p);return rx==0||rx==0xffffffffL;}
    private static boolean freq(long f){return (f>=13600000&&f<=17400000)||(f>=40000000&&f<=48000000);}
    private static boolean tone(int v){
        if(v==0)return true;
        switch(v){
            case 670:case 693:case 719:case 744:case 770:case 797:case 825:case 854:case 885:
            case 915:case 948:case 974:case 1000:case 1035:case 1072:case 1109:case 1148:
            case 1188:case 1230:case 1273:case 1318:case 1365:case 1413:case 1462:case 1514:
            case 1567:case 1598:case 1622:case 1655:case 1679:case 1713:case 1738:case 1773:
            case 1799:case 1835:case 1862:case 1899:case 1928:case 1966:case 1995:case 2035:
            case 2065:case 2107:case 2181:case 2257:case 2291:case 2336:case 2418:case 2503:case 2541:return true;
            default:return false;
        }
    }
    private static boolean tones(byte[] b,int p){
        return tone((b[p+12]&255)|((b[p+13]&255)<<8))&&tone((b[p+14]&255)|((b[p+15]&255)<<8));
    }
    private static boolean mode(byte[] b,int p){
        int a=b[p+18]&255,c=b[p+19]&255;
        return (a==0&&(c==0||c==1))||(a==3&&c==2);
    }
    private static boolean name(byte[] b,int p){
        for(int i=32;i<62;i++){int c=b[p+i]&255;if(c<32||c>126)return false;}
        return true;
    }
    private static final int[] NEW_DEFAULTS={0,0,0,0,0,0,0,0,0,0,3,2,0,3,0,0,198,171,0,255,255,255,255,255};
    private static void validateRecord(byte[] old,byte[] next,int p)throws IOException{
        if(empty(next,p)){
            // Exact observed RMS deletion: clear RX/TX and two activation bytes, preserve all else.
            if(empty(old,p)||u32(next,p)!=0||u32(next,p+4)!=0||next[p+24]!=0||next[p+25]!=0||
               !same(old,next,p,8,24)||!same(old,next,p,26,62))
                throw new IOException("nicFW unauthorized deletion layout");
            return;
        }
        if(empty(old,p)){
            if(!freq(u32(next,p))||!freq(u32(next,p+4))||!tones(next,p)||!mode(next,p)||!name(next,p))
                throw new IOException("nicFW invalid new channel");
            for(int i=8;i<32;i++){
                if(i>=12&&i<=15||i==18||i==19)continue;
                if((next[p+i]&255)!=NEW_DEFAULTS[i-8])throw new IOException("nicFW unauthorized new-channel settings");
            }
            return;
        }
        if(!same(old,next,p,0,8)&&(!freq(u32(next,p))||!freq(u32(next,p+4))))
            throw new IOException("nicFW unsupported frequency change");
        if(!same(old,next,p,12,16)&&(!tones(old,p)||!tones(next,p)))
            throw new IOException("nicFW unsupported tone change");
        if(!same(old,next,p,18,20)&&(!mode(old,p)||!mode(next,p)))
            throw new IOException("nicFW unsupported mode change");
        if(!same(old,next,p,32,62)&&!name(next,p))throw new IOException("nicFW invalid name");
        if(!same(old,next,p,8,12)||!same(old,next,p,16,18)||!same(old,next,p,20,32))
            throw new IOException("nicFW protected channel settings changed");
    }

    private static byte[] decode(String hex)throws IOException{
        if(hex==null||hex.length()!=SIZE*2)throw new IOException("Invalid nicFW approved image size");
        byte[] bytes=new byte[SIZE];
        for(int i=0;i<SIZE;i++){
            int a=Character.digit(hex.charAt(2*i),16),b=Character.digit(hex.charAt(2*i+1),16);
            if(a<0||b<0)throw new IOException("Invalid nicFW approved image");
            bytes[i]=(byte)((a<<4)|b);
        }
        return bytes;
    }

    static boolean isReadFrame(byte[] b){
        if(b.length!=7||b[0]!=(byte)0xaa||b[1]!=0x30||b[6]!=0)return false;
        int address=address(b);
        return address>=START&&address<END&&address%BLOCK==0;
    }

    private static int address(byte[] b){
        return (b[2]&255)|((b[3]&255)<<8)|((b[4]&255)<<16)|((b[5]&255)<<24);
    }

    void authorize(byte[] frame)throws IOException{
        if(next<END){
            if(frame.length!=135||frame[0]!=(byte)0xaa||frame[1]!=0x40||address(frame)!=next)
                throw new IOException("nicFW unexpected or out-of-order write block");
            int sum=0;
            for(int i=2;i<6;i++)sum+=frame[i]&255;
            for(int i=0;i<BLOCK;i++){
                if(frame[i+6]!=approved[next-START+i])throw new IOException("nicFW block differs from approved image");
                sum+=frame[i+6]&255;
            }
            if((sum&255)!=(frame[134]&255))throw new IOException("nicFW invalid write checksum");
            next+=BLOCK;
        }else{
            int expected=finalStage==0?0x48:finalStage==1?0x50:-1;
            if(frame.length!=2||frame[0]!=(byte)0xaa||((int)frame[1]&255)!=expected||expected<0)
                throw new IOException("nicFW unauthorized final command");
            finalStage++;
        }
    }
}
