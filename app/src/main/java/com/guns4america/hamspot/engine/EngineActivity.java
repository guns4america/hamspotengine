// SPDX-License-Identifier: GPL-3.0-or-later
package com.guns4america.hamspot.engine;

import android.app.*;
import android.os.*;
import android.content.*;
import android.hardware.usb.*;
import android.graphics.Color;
import android.net.Uri;
import androidx.core.content.FileProvider;
import java.util.concurrent.atomic.AtomicBoolean;
import android.view.*;
import android.widget.*;
import com.chaquo.python.Python;
import com.chaquo.python.android.AndroidPlatform;
import com.hoho.android.usbserial.driver.*;
import java.io.*;
import java.util.*;
import java.util.concurrent.*;
import java.util.Locale;

public class EngineActivity extends Activity {
    private static final String ACTION="com.guns4america.hamspot.engine.USB_PERMISSION";
    private UsbManager usb;
    private UsbSerialDriver selected;
    private Spinner cables;
    private TextView status, backup;
    private ProgressBar progress;
    private Button read, refresh, exportCsv, exportImage, returnCsv;
    private boolean returningCsv; private Button retry, conflictSettings;
    private volatile boolean destroyed;
    private static final AtomicBoolean USB_ACTIVE=new AtomicBoolean(false);
    private CheckBox standardLines,relaxedTiming;
    private final ExecutorService executor=Executors.newSingleThreadExecutor();
    private final ArrayList<UsbSerialDriver> choices=new ArrayList<>();
    private boolean busy=false, ready=false;
    private File latest;
    private final BroadcastReceiver receiver=new BroadcastReceiver(){
        @Override public void onReceive(Context c, Intent i){
            if(!ACTION.equals(i.getAction()) || !busy) return;
            if(selected!=null && usb.hasPermission(selected.getDevice())) runRead();
            else finishRead("USB permission denied. Try again.",false);
        }
    };
    private TextView txt(String s,int size){TextView t=new TextView(this);t.setText(s);t.setTextSize(size);t.setTextColor(Color.rgb(222,238,247));return t;}
    private int dp(int n){return Math.round(n*getResources().getDisplayMetrics().density);}
    private android.graphics.drawable.GradientDrawable surface(int color,int stroke,int radius){android.graphics.drawable.GradientDrawable d=new android.graphics.drawable.GradientDrawable();d.setColor(color);d.setCornerRadius(dp(radius));if(stroke!=0)d.setStroke(dp(1),stroke);return d;}
    private Button button(String label,Runnable action){Button b=new Button(this);b.setText(label);b.setAllCaps(false);b.setTextSize(15);b.setMinHeight(dp(48));b.setPadding(dp(16),dp(8),dp(16),dp(8));boolean primary=label.equals("Read radio")||label.equals("Retry read")||label.equals("Use latest read in HamSpot");android.graphics.drawable.StateListDrawable states=new android.graphics.drawable.StateListDrawable();states.addState(new int[]{-android.R.attr.state_enabled},surface(0xff243442,0,16));states.addState(new int[]{android.R.attr.state_pressed},surface(0xff247b9e,0,16));states.addState(new int[]{},surface(primary?0xff36b9e9:0xff203747,primary?0:0xff38566a,16));b.setBackground(states);android.content.res.ColorStateList colors=new android.content.res.ColorStateList(new int[][]{new int[]{-android.R.attr.state_enabled},new int[]{}},new int[]{0xff8295a4,primary?0xff082332:0xffdceef7});b.setTextColor(colors);b.setOnClickListener(v->action.run());return b;}
    private void add(LinearLayout ll,View v){LinearLayout.LayoutParams p=new LinearLayout.LayoutParams(-1,-2);p.bottomMargin=(int)(12*getResources().getDisplayMetrics().density);ll.addView(v,p);}
    @Override public void onCreate(Bundle b){
        super.onCreate(b);
        usb=(UsbManager)getSystemService(USB_SERVICE);
        returningCsv=Intent.ACTION_GET_CONTENT.equals(getIntent().getAction())&&"text/csv".equals(getIntent().getType());
        if(Build.VERSION.SDK_INT>=33)registerReceiver(receiver,new IntentFilter(ACTION),Context.RECEIVER_NOT_EXPORTED);
        else registerReceiver(receiver,new IntentFilter(ACTION));
        ScrollView scroll=new ScrollView(this);
        LinearLayout ll=new LinearLayout(this);ll.setOrientation(LinearLayout.VERTICAL);ll.setPadding(dp(16),dp(20),dp(16),dp(20));ll.setBackgroundColor(Color.rgb(13,25,38));
                scroll.setFillViewport(true);scroll.setBackgroundColor(Color.rgb(13,25,38));
        scroll.setOnApplyWindowInsetsListener((v,insets)->{
            if(Build.VERSION.SDK_INT>=30){android.graphics.Insets bars=insets.getInsets(WindowInsets.Type.systemBars());v.setPadding(bars.left,bars.top,bars.right,bars.bottom);}
            else v.setPadding(insets.getSystemWindowInsetLeft(),insets.getSystemWindowInsetTop(),insets.getSystemWindowInsetRight(),insets.getSystemWindowInsetBottom());
            return insets;
        });
        scroll.addView(ll);setContentView(scroll);scroll.requestApplyInsets();
        TextView heading=txt("HamSpot  /  Programmer",24);heading.setTypeface(null,android.graphics.Typeface.BOLD);heading.setTextColor(0xff36b9e9);add(ll,heading);
        add(ll,txt("Powered by CHIRP • Read-only preview",16));
        TextView radioTitle=txt("Baofeng UV-5R",21);radioTitle.setTypeface(null,android.graphics.Typeface.BOLD);radioTitle.setPadding(dp(16),dp(16),dp(16),dp(16));radioTitle.setBackground(surface(0xff203747,0xff38566a,16));add(ll,radioTitle);
        add(ll,txt("Connect the programming cable, power on the radio, and select a quiet channel. If RepeaterBook is connected to USB, open its Android notification and select Disconnect before reading. Close other programming apps and their engines if needed.",15));
        cables=new Spinner(this);cables.setPadding(dp(12),dp(12),dp(12),dp(12));cables.setBackground(surface(0xff203747,0xff38566a,12));add(ll,cables);
        refresh=button("Refresh USB devices",()->scan());add(ll,refresh);
        standardLines=new CheckBox(this);standardLines.setText("Standard serial control (DTR / RTS)");standardLines.setTextColor(Color.rgb(222,238,247));standardLines.setChecked(false);add(ll,standardLines);
        relaxedTiming=new CheckBox(this);relaxedTiming.setText("Relaxed startup timing");relaxedTiming.setTextColor(Color.rgb(222,238,247));relaxedTiming.setChecked(true);add(ll,relaxedTiming);
        read=button("Read radio",()->confirm());add(ll,read);
        retry=button("Retry read",()->{scan();if(!choices.isEmpty())confirm();});add(ll,retry);retry.setVisibility(View.GONE);
        conflictSettings=button("Open RepeaterBook app settings",()->{try{startActivity(new Intent(android.provider.Settings.ACTION_APPLICATION_DETAILS_SETTINGS,Uri.parse("package:com.zbm2.repeaterbook")));}catch(Exception e){startActivity(new Intent(android.provider.Settings.ACTION_SETTINGS));}});add(ll,conflictSettings);conflictSettings.setVisibility(View.GONE);
        progress=new ProgressBar(this,null,android.R.attr.progressBarStyleHorizontal);progress.setMax(100);progress.setProgressTintList(android.content.res.ColorStateList.valueOf(0xff36b9e9));add(ll,progress);
        status=txt("Loading the official CHIRP driver…",16);status.setPadding(dp(16),dp(14),dp(16),dp(14));status.setBackground(surface(0xff203747,0xff38566a,16));add(ll,status);
        backup=txt("Original radio images are retained on this device. Export them for safekeeping.",15);add(ll,backup);
        if(returningCsv){returnCsv=button("Use latest read in HamSpot",()->returnLatestCsv());add(ll,returnCsv);}
        exportCsv=button("Export memories (CHIRP CSV)",()->export("memories.csv","text/csv",21));add(ll,exportCsv);
        exportImage=button("Export original radio image",()->export("original.img","application/octet-stream",22));add(ll,exportImage);
        add(ll,txt("Writing is not implemented. CHIRP is licensed under GPLv3. Source revision 8e8626a6fe53. See project source and COPYING.",14));
        File directory=new File(getNoBackupFilesDir(),"reads");
        File[] past=directory.listFiles(f->f.isDirectory()&&new File(f,"original.img").isFile());
        if(past!=null&&past.length>0){Arrays.sort(past,Comparator.comparingLong(File::lastModified).reversed());latest=past[0];}
        scan();
        executor.execute(()->{try {
            if(!Python.isStarted())Python.start(new AndroidPlatform(this));
            String driver=Python.getInstance().getModule("engine").callAttr("self_test").toString();
            runOnUiThread(()->{ready=true;status.setText("Ready: "+driver);update();});
        }catch(Throwable e){runOnUiThread(()->{status.setText("Engine initialization failed: "+e.getMessage());update();});}});
    }
    private void scan(){
        if(busy)return;
        choices.clear();choices.addAll(UsbSerialProber.getDefaultProber().findAllDrivers(usb));
        ArrayList<String> names=new ArrayList<>();
        for(UsbSerialDriver d:choices){UsbDevice device=d.getDevice();names.add((device.getProductName()==null?"USB serial cable":device.getProductName())+String.format(Locale.US," (%04X:%04X)",device.getVendorId(),device.getProductId()));}
        if(names.isEmpty())names.add("No USB serial cable detected");
        ArrayAdapter<String> adapter=new ArrayAdapter<>(this,android.R.layout.simple_spinner_dropdown_item,names);cables.setAdapter(adapter);update();
    }
    private void update(){read.setEnabled(ready&&!busy&&!choices.isEmpty());refresh.setEnabled(!busy);cables.setEnabled(!busy);if(standardLines!=null)standardLines.setEnabled(!busy);if(relaxedTiming!=null)relaxedTiming.setEnabled(!busy);exportImage.setEnabled(!busy&&latest!=null&&new File(latest,"original.img").isFile());exportCsv.setEnabled(!busy&&latest!=null&&new File(latest,"memories.csv").isFile());if(returnCsv!=null)returnCsv.setEnabled(!busy&&latest!=null&&new File(latest,"original.img").isFile()&&new File(latest,"memories.csv").isFile());}
    private void confirm(){new AlertDialog.Builder(this).setTitle("Read UV-5R?").setMessage("Read only. No radio memory changes will be sent. Keep the cable connected until done.").setNegativeButton("Cancel",null).setPositiveButton("Read radio",(d,w)->begin()).show();}
    private void begin(){
        if(busy||choices.isEmpty())return;
        selected=choices.get(cables.getSelectedItemPosition());retry.setVisibility(View.GONE);conflictSettings.setVisibility(View.GONE);busy=true;progress.setProgress(0);update();
        if(usb.hasPermission(selected.getDevice()))runRead();
        else {status.setText("Waiting for USB permission…");try{usb.requestPermission(selected.getDevice(),PendingIntent.getBroadcast(this,0,new Intent(ACTION).setPackage(getPackageName()),PendingIntent.FLAG_IMMUTABLE|PendingIntent.FLAG_UPDATE_CURRENT));}catch(Exception e){finishRead(e.toString(),false);}}
    }
    private void runRead(){
        status.setText("Connecting at 9,600 baud…");
        final UsbSerialDriver driver=selected;
        final boolean assertLines=standardLines.isChecked();
        final boolean pace=relaxedTiming.isChecked();
        if(!USB_ACTIVE.compareAndSet(false,true)){finishRead("Another engine read is still releasing USB. Try again shortly.",false);return;}
        executor.execute(()->{
            UsbDeviceConnection connection=null;UsbSerialPort port=null;SerialBridge bridge=null;
            File folder=null;int count=-1;String failure=null;
            try{
                if(destroyed)throw new IOException("Read canceled");
                connection=usb.openDevice(driver.getDevice());if(connection==null)throw new IOException("USB device unavailable");
                port=driver.getPorts().get(0);port.open(connection);port.setParameters(9600,8,UsbSerialPort.STOPBITS_1,UsbSerialPort.PARITY_NONE);
                try{port.setDTR(assertLines);port.setRTS(assertLines);}catch(UnsupportedOperationException ignored){}
                try{port.purgeHwBuffers(true,true);}catch(UnsupportedOperationException ignored){}
                Thread.sleep(180);
                bridge=new SerialBridge(port,pace);
                folder=new File(getNoBackupFilesDir(),"reads/"+System.currentTimeMillis()+"-"+UUID.randomUUID());
                if(!folder.mkdirs())throw new IOException("Cannot create backup folder");
                count=Python.getInstance().getModule("engine").callAttr("read_uv5r",bridge,folder.getAbsolutePath()).toInt();
            }catch(Throwable e){
                final String diagnostics=bridge==null?"":bridge.summary();
                failure="Read failed: "+e.getMessage()+"\n"+diagnostics;
                android.util.Log.w("HamSpotEngine",failure);
            }finally{
                // Close both resources before reporting completion or enabling a new operation.
                if(port!=null)try{port.close();}catch(Exception e){android.util.Log.w("HamSpotEngine","Serial close failed",e);}
                try{if(connection!=null)connection.close();}finally{USB_ACTIVE.set(false);}
                USB_ACTIVE.set(false);
            }
            final File result=folder;final int n=count;final String error=failure;
            runOnUiThread(()->{
                if(destroyed)return;
                if(result!=null&&new File(result,"original.img").isFile())latest=result;
                if(error==null){
                    progress.setProgress(100);
                    finishRead("Read complete: "+n+" memories. Original backup saved. USB released.",true);
                }else finishRead(error,false);
            });
        });
    }
    private void returnLatestCsv(){
        if(!returningCsv||busy||latest==null)return;
        try{
            File source=new File(latest,"memories.csv");
            if(!source.isFile()||!new File(latest,"original.img").isFile())throw new IOException("Read and back up a radio first");
            if(source.length()>5_000_000)throw new IOException("CSV too large");
            File shareDir=new File(getCacheDir(),"radio_csv/"+UUID.randomUUID());
            if(!shareDir.mkdirs())throw new IOException("Cannot prepare CSV");
            File dest=new File(shareDir,"UV5R-memories.csv");
            try(InputStream in=new FileInputStream(source);OutputStream out=new FileOutputStream(dest)){
                byte[] buffer=new byte[8192];for(int n;(n=in.read(buffer))>=0;)out.write(buffer,0,n);
            }
            Uri uri=FileProvider.getUriForFile(this,getPackageName()+".csv",dest);
            Intent data=new Intent().setDataAndType(uri,"text/csv").addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION);
            data.setClipData(ClipData.newRawUri("Radio memories",uri));
            setResult(RESULT_OK,data);finish();
        }catch(Exception e){status.setText("Cannot return CSV: "+e.getMessage());}
    }
    private void finishRead(String text,boolean success){busy=false;status.setText(text);if(!success){progress.setProgress(0);retry.setVisibility(View.VISIBLE);if(text.startsWith("Read failed:")){conflictSettings.setVisibility(View.VISIBLE);status.append("\n\nPossible USB conflict: RepeaterBook or another app may be accessing the cable. Open the RepeaterBook notification and select Disconnect, then tap Retry read. If that does not work, force-stop the competing app in Android settings or reconnect the cable. This warning does not confirm USB ownership.");}}update();}
    public class SerialBridge {
        private final UsbSerialPort port;
        private final ArrayDeque<Byte> queue=new ArrayDeque<>();
        private int tx=0,rx=0,emptyReads=0,pacedWrites;private String firstHeader="";private boolean blockStarted=false;private StringBuilder handshake=new StringBuilder();
        public String summary(){return "USB TX "+tx+" B / RX "+rx+" B / timeouts "+emptyReads+"\nHandshake: "+handshake+"\nFirst block header: "+firstHeader;}
        SerialBridge(UsbSerialPort p,boolean pace){port=p;pacedWrites=pace?64:0;}
        public void writeHex(String hex)throws IOException{
            if(destroyed)throw new IOException("Read canceled");
            byte[] b=new byte[hex.length()/2];for(int i=0;i<b.length;i++)b[i]=(byte)Integer.parseInt(hex.substring(i*2,i*2+2),16);
            // Second independent read-only gate.
            if(b.length!=1&&(b.length!=4||b[0]!=0x53))throw new IOException("Write commands are disabled");
            if(b.length==4)blockStarted=true;
            // Relax only startup USB write pacing; preserve CHIRP protocol
            // timing. Reference: PocketCHIRP GPL engine, b0c751ebe313.
            if(pacedWrites>0){pacedWrites--;SystemClock.sleep(50);}
            port.write(b,2000);tx+=b.length;
            if(!blockStarted&&handshake.length()<256)handshake.append(" >").append(hex);
        }
        public String readHex(int count,int timeout)throws IOException{
            if(destroyed)throw new IOException("Read canceled");
            if(count<1||count>8192)throw new IOException("Invalid read size");
            long deadline=SystemClock.elapsedRealtime()+Math.max(1,timeout);StringBuilder out=new StringBuilder();int n=0;
            byte[] buffer=new byte[256];
            while(n<count){
                if(destroyed)throw new IOException("Read canceled");
                if(!queue.isEmpty()){out.append(String.format(Locale.US,"%02x",queue.removeFirst()&255));n++;continue;}
                long remaining=deadline-SystemClock.elapsedRealtime();if(remaining<=0)break;
                int received=port.read(buffer,(int)Math.min(remaining,250));for(int j=0;j<received;j++)queue.addLast(buffer[j]);
            }
            rx+=n;
            if(blockStarted&&count==4&&firstHeader.isEmpty())firstHeader=out.toString();
            if(n<count)emptyReads++;
            if(!blockStarted&&handshake.length()<256)handshake.append(" <").append(n==0?"timeout":out.toString());
            return out.toString();
        }
        public void report(int current,int max,String message){if(current>0)pacedWrites=0;runOnUiThread(()->{progress.setProgress(max<=0?0:Math.min(100,current*100/max));status.setText(message+" · "+current+" / "+max);});}
    }
    private void export(String name,String mime,int code){if(latest==null)return;Intent i=new Intent(Intent.ACTION_CREATE_DOCUMENT).setType(mime).addCategory(Intent.CATEGORY_OPENABLE).putExtra(Intent.EXTRA_TITLE,"UV5R-"+name);startActivityForResult(i,code);}
    @Override protected void onActivityResult(int code,int result,Intent data){super.onActivityResult(code,result,data);if(result!=RESULT_OK||data==null||latest==null)return;try(InputStream in=new FileInputStream(new File(latest,code==21?"memories.csv":"original.img"));OutputStream out=getContentResolver().openOutputStream(data.getData())){if(out==null)throw new IOException("Cannot open destination");byte[] b=new byte[8192];for(int n;(n=in.read(b))>=0;)out.write(b,0,n);status.setText("File exported.");}catch(Exception e){status.setText("Export failed: "+e.getMessage());}}
    @Override public void onBackPressed(){if(busy){Toast.makeText(this,"Wait for the read to finish.",Toast.LENGTH_SHORT).show();return;}super.onBackPressed();}
    @Override protected void onDestroy(){destroyed=true;unregisterReceiver(receiver);executor.shutdownNow();super.onDestroy();}
}
