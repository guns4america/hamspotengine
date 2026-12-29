// SPDX-License-Identifier: GPL-3.0-or-later
package com.guns4america.hamspot.engine;

import android.app.*;
import android.os.*;
import android.content.*;
import android.hardware.usb.*;
import android.bluetooth.*;
import android.bluetooth.le.*;
import android.Manifest;
import android.content.pm.PackageManager;
import android.annotation.SuppressLint;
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

@SuppressLint("MissingPermission") // Bluetooth operations are gated by runtime permission checks.
public class EngineActivity extends Activity {
    private com.google.android.play.core.appupdate.AppUpdateManager playUpdates;
    private com.google.android.play.core.appupdate.AppUpdateInfo playInfo;
    private Button playUpdateButton;
    private Button openHamSpotButton;
    private TextView companionStatus;
    private boolean receiverRegistered;
    private String hamSpotPackage(){return getPackageName().endsWith(".preview")?"com.guns4america.hamspot.preview":"com.guns4america.hamspot";}
    private boolean companionAvailable(){try{return getPackageManager().getApplicationInfo(hamSpotPackage(),0).enabled;}catch(PackageManager.NameNotFoundException e){return false;}}
    private void refreshCompanion(){
        if(openHamSpotButton==null)return;
        boolean installed=companionAvailable();
        openHamSpotButton.setText(installed?"Open HamSpot programming":getPackageName().endsWith(".preview")?"Install HamSpot Preview":"Install HamSpot");
        companionStatus.setText(installed?"HamSpot connected: installed and available":getPackageName().endsWith(".preview")?"Matching HamSpot Preview is not installed. Ask the developer for the preview build.":"HamSpot is not installed or is disabled.");
    }
    private void openHamSpot(){
        if(companionAvailable()){
            try{
                Intent i=new Intent("com.guns4america.hamspot.OPEN_PROGRAMMING").setClassName(hamSpotPackage(),"com.guns4america.hamspot.MainActivity").addFlags(Intent.FLAG_ACTIVITY_NEW_TASK|Intent.FLAG_ACTIVITY_CLEAR_TOP|Intent.FLAG_ACTIVITY_SINGLE_TOP);
                startActivity(i);return;
            }catch(ActivityNotFoundException|SecurityException e){Toast.makeText(this,"Unable to open HamSpot. Check that it is enabled.",Toast.LENGTH_LONG).show();return;}
        }
        if(getPackageName().endsWith(".preview")){
            new AlertDialog.Builder(this).setTitle("HamSpot Preview required").setMessage("Install the matching HamSpot Preview build from the developer. The Play Store release uses the production Engine instead.").setPositiveButton("OK",null).show();
        }else openCredit("https://play.google.com/store/apps/details?id=com.guns4america.hamspot");
    }
    private boolean playChecking, playDownloaded, playAvailable, playFlow;
    private final com.google.android.play.core.install.InstallStateUpdatedListener playListener=state->runOnUiThread(()->{
        if(this.destroyed)return;
        int st=state.installStatus();
        playDownloaded=st==com.google.android.play.core.install.model.InstallStatus.DOWNLOADED;
        playAvailable=false;
        refreshPlayUpdate();
    });
    private boolean playSafe(){return !busy&&!TRANSFER_ACTIVE.get()&&pendingVerificationCount==0&&blePendingFolder==null&&!bleJournalBlocked&&!destroyed;}
    private void refreshPlayUpdate(){if(playUpdateButton!=null){playUpdateButton.setText(playDownloaded?"Install downloaded Engine update":"Engine update available - download");playUpdateButton.setVisibility((playDownloaded||playAvailable)&&playSafe()&&!playFlow?View.VISIBLE:View.GONE);}}
    private void checkPlayUpdate(){
        if(playUpdates==null||playChecking||playFlow)return;
        playChecking=true;
        playUpdates.getAppUpdateInfo().addOnSuccessListener(info->{playChecking=false;if(this.destroyed)return;playInfo=info;playDownloaded=info.installStatus()==com.google.android.play.core.install.model.InstallStatus.DOWNLOADED;playAvailable=!playDownloaded&&info.updateAvailability()==com.google.android.play.core.install.model.UpdateAvailability.UPDATE_AVAILABLE&&info.isUpdateTypeAllowed(com.google.android.play.core.install.model.AppUpdateType.FLEXIBLE);refreshPlayUpdate();}).addOnFailureListener(e->{playChecking=false;});
    }
    private void requestPlayUpdate(){
        if(!playSafe()||playUpdates==null||playFlow)return;
        if(playDownloaded){playFlow=true;refreshPlayUpdate();playUpdates.completeUpdate().addOnFailureListener(e->{playFlow=false;refreshPlayUpdate();Toast.makeText(this,"Unable to install update",Toast.LENGTH_SHORT).show();});return;}
        if(!playAvailable||playInfo==null)return;
        try{playFlow=playUpdates.startUpdateFlowForResult(playInfo,this,com.google.android.play.core.appupdate.AppUpdateOptions.newBuilder(com.google.android.play.core.install.model.AppUpdateType.FLEXIBLE).build(),83);refreshPlayUpdate();}catch(Exception e){playFlow=false;Toast.makeText(this,"Unable to start update",Toast.LENGTH_SHORT).show();}
    }
    @Override protected void onResume(){super.onResume();refreshCompanion();checkPlayUpdate();}
    private static final String ACTION="com.guns4america.hamspot.engine.USB_PERMISSION";
    private UsbManager usb;
    private UsbSerialDriver selected;
    private Spinner cables;
    private RadioGroup transportSelector;
    private RadioButton usbOption, bleOption, classicOption;
    private Button pairClassic, forgetConnection;
    private TextView savedConnection;
    private LinearLayout diagnosticsPanel;
    private TextView adapterDiagnostics, attemptDiagnostics;
    private Button copyDiagnostics;
    private final Map<BluetoothDevice,String> adapterEvidence=new HashMap<>();
    private String lastWirelessReport="";
    private int expectedBaud(){return genericRead?driverBaud:uv17r?115200:9600;}
    private String selectedAdapterEvidence(){
        int i=cables.getSelectedItemPosition();
        if(i<=0||i>bleChoices.size())return "No adapter selected";
        return adapterEvidence.getOrDefault(bleChoices.get(i-1),"Profile not advertised; connection needed");
    }
    private String currentAdapterDiagnostics(){
        return (isClassic()?"Bluetooth Classic (SPP)":"Bluetooth LE")+"\n"+selectedAdapterEvidence()
            +"\nDriver expects "+expectedBaud()+" baud, 8N1 (adapter-side configuration is not measured).";
    }
    private void updateDiagnostics(){
        if(diagnosticsPanel==null)return;
        diagnosticsPanel.setVisibility(isWireless()||!lastWirelessReport.isEmpty()?View.VISIBLE:View.GONE);
        adapterDiagnostics.setVisibility(lastWirelessReport.isEmpty()?View.VISIBLE:View.GONE);adapterDiagnostics.setText(isWireless()?currentAdapterDiagnostics():"USB selected. Last Bluetooth attempt shown below.");
        attemptDiagnostics.setText(lastWirelessReport.isEmpty()?"No Bluetooth transfer attempted in this session. Read radio to test the connection.":lastWirelessReport);
        copyDiagnostics.setEnabled(!busy&&(isWireless()||!lastWirelessReport.isEmpty()));
    }
    private void copyWirelessDiagnostics(){
        String message="HamSpot Bluetooth diagnostics\nEngine: "+getEngineVersion()+" / Android "+Build.VERSION.RELEASE
            +"\nRadio: "+vendorName+" "+modelName+"\n"+(lastWirelessReport.isEmpty()?currentAdapterDiagnostics():lastWirelessReport);
        android.content.ClipboardManager clipboard=(android.content.ClipboardManager)getSystemService(CLIPBOARD_SERVICE);
        clipboard.setPrimaryClip(ClipData.newPlainText("HamSpot Bluetooth diagnostics",message));
        Toast.makeText(this,"Bluetooth diagnostics copied",Toast.LENGTH_SHORT).show();
    }
    private TextView connectionHelp, driverInstructions, connectionState, deviceLabel, serialHelp;
    private BluetoothDevice selectedBle;
    private final ArrayList<BluetoothDevice> bleChoices=new ArrayList<>();
    private BluetoothLeScanner bleScanner;
    private ScanCallback bleCallback;
    private final Handler scanHandler=new Handler(Looper.getMainLooper());
    private ArrayAdapter<String> bleNames;
    private static final int BLE_PERMISSIONS=37;
    private boolean activeBle, activeClassic;
    private File blePendingFolder;
    private int blePendingCount;
    private String blePendingState="";
    private boolean bleJournalBlocked, usbBleVerificationConfirmed;
    private Button acknowledgeBle;
    private TextView status, backup;
    private ProgressBar progress;
    private Button read, refresh, exportCsv, exportImage, returnCsv;
    private boolean returningCsv; private Button retry, conflictSettings;
    private volatile boolean destroyed;
    private static final AtomicBoolean TRANSFER_ACTIVE=new AtomicBoolean(false);
    private CheckBox standardLines,relaxedTiming;
    private final ExecutorService executor=Executors.newSingleThreadExecutor();
    private final ArrayList<UsbSerialDriver> choices=new ArrayList<>();
    private boolean busy=false, ready=false;
    private File latest; private String incomingCsv; private boolean uv17r, genericRead, genericUpload, ft65Upload, experimentalUpload, verifiedDriver, invalidSelection; private String driverId, modelName, vendorName; private int driverBaud=9600; private boolean writing; private Button write; private int pendingVerificationCount; private String driverReadInstructions="", compatibilityOutcome="Not attempted"; private File pendingUpload;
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
    private Button button(String label,Runnable action){Button b=new Button(this);b.setText(label);b.setAllCaps(false);b.setTextSize(15);b.setMinHeight(dp(48));b.setPadding(dp(16),dp(8),dp(16),dp(8));boolean reading=label.equals("Read radio")||label.equals("Retry read");boolean writingButton=label.equals("Write radio");boolean report=label.equals("Report radio compatibility");boolean primary=label.equals("Read radio")||label.equals("Retry read")||label.equals("Use latest read in HamSpot")||label.equals("Open HamSpot programming");android.graphics.drawable.StateListDrawable states=new android.graphics.drawable.StateListDrawable();states.addState(new int[]{-android.R.attr.state_enabled},surface(0xff243442,0,16));states.addState(new int[]{android.R.attr.state_pressed},surface(writingButton?0xff804650:reading?0xff34765c:report?0xff963c45:0xff247b9e,0,16));states.addState(new int[]{},surface(writingButton?0xff63353d:reading?0xff245b48:report?0xff692b36:primary?0xff36b9e9:0xff203747,writingButton||reading?0:report?0xffc65b68:primary?0:0xff38566a,16));b.setBackground(states);android.content.res.ColorStateList colors=new android.content.res.ColorStateList(new int[][]{new int[]{-android.R.attr.state_enabled},new int[]{}},new int[]{0xff8295a4,writingButton?0xffffd2d7:reading?0xffc1f4d8:report?0xffffdce0:primary?0xff082332:0xffdceef7});b.setTextColor(colors);b.setOnClickListener(v->action.run());return b;}
    private LinearLayout section(LinearLayout parent,String title){
        LinearLayout card=new LinearLayout(this);card.setOrientation(LinearLayout.VERTICAL);card.setPadding(dp(14),dp(14),dp(14),dp(4));card.setBackground(surface(0xff152838,0xff30495b,18));add(parent,card);
        TextView label=txt(title,14);label.setTextColor(0xff76cbe8);label.setTypeface(null,android.graphics.Typeface.BOLD);add(card,label);return card;
    }
    private android.graphics.drawable.Drawable chevron(boolean up){
        return new android.graphics.drawable.Drawable(){
            private final android.graphics.Paint p=new android.graphics.Paint(android.graphics.Paint.ANTI_ALIAS_FLAG);
            @Override public int getIntrinsicWidth(){return dp(24);}
            @Override public int getIntrinsicHeight(){return dp(24);}
            @Override public void draw(android.graphics.Canvas c){android.graphics.Rect b=getBounds();float x=b.exactCenterX(),y=b.exactCenterY(),r=dp(5);p.setColor(0xff76cbe8);p.setStyle(android.graphics.Paint.Style.STROKE);p.setStrokeWidth(dp(2));p.setStrokeCap(android.graphics.Paint.Cap.ROUND);p.setStrokeJoin(android.graphics.Paint.Join.ROUND);android.graphics.Path path=new android.graphics.Path();path.moveTo(x-r,y+(up?r/2:-r/2));path.lineTo(x,y+(up?-r/2:r/2));path.lineTo(x+r,y+(up?r/2:-r/2));c.drawPath(path,p);}
            @Override public void setAlpha(int a){p.setAlpha(a);}
            @Override public void setColorFilter(android.graphics.ColorFilter f){p.setColorFilter(f);}
            @Override public int getOpacity(){return android.graphics.PixelFormat.TRANSLUCENT;}
        };
    }
    private LinearLayout expandable(LinearLayout parent,String title,boolean open){
        LinearLayout card=new LinearLayout(this);card.setOrientation(LinearLayout.VERTICAL);card.setPadding(dp(12),dp(4),dp(12),dp(4));card.setBackground(surface(0xff152838,0xff30495b,12));add(parent,card);
        LinearLayout content=new LinearLayout(this);content.setOrientation(LinearLayout.VERTICAL);
        TextView toggle=txt(title,14);toggle.setTextColor(0xff76cbe8);toggle.setTypeface(null,android.graphics.Typeface.BOLD);toggle.setGravity(Gravity.CENTER_VERTICAL);toggle.setMinHeight(dp(48));toggle.setCompoundDrawablesRelativeWithIntrinsicBounds(null,null,chevron(open),null);toggle.setClickable(true);toggle.setFocusable(true);toggle.setContentDescription(title+(open?", expanded":", collapsed"));card.addView(toggle,new LinearLayout.LayoutParams(-1,-2));card.addView(content,new LinearLayout.LayoutParams(-1,-2));content.setVisibility(open?View.VISIBLE:View.GONE);
        toggle.setOnClickListener(v->{boolean show=content.getVisibility()!=View.VISIBLE;content.setVisibility(show?View.VISIBLE:View.GONE);toggle.setCompoundDrawablesRelativeWithIntrinsicBounds(null,null,chevron(show),null);toggle.setContentDescription(title+(show?", expanded":", collapsed"));});return content;
    }
    private void openCredit(String url){
        try{startActivity(new Intent(Intent.ACTION_VIEW,Uri.parse(url)));}
        catch(android.content.ActivityNotFoundException e){android.widget.Toast.makeText(this,"No browser available",android.widget.Toast.LENGTH_SHORT).show();}
    }
    private void showEngineLicense(){
        try(InputStream in=getAssets().open("COPYING");ByteArrayOutputStream out=new ByteArrayOutputStream()){
            byte[] buffer=new byte[4096];for(int n;(n=in.read(buffer))!=-1;)out.write(buffer,0,n);
            ScrollView scroll=new ScrollView(this);
            TextView license=new TextView(this);
            license.setPadding(dp(20),dp(12),dp(20),dp(12));
            license.setText(out.toString("UTF-8"));
            scroll.addView(license);
            new AlertDialog.Builder(this).setTitle("GNU GPL version 3").setView(scroll).setPositiveButton("Close",null).show();
        }catch(IOException e){new AlertDialog.Builder(this).setTitle("License unavailable").setMessage("Unable to open the bundled license. See the Engine source repository.").setPositiveButton("Close",null).show();}
    }
    private void add(LinearLayout ll,View v){LinearLayout.LayoutParams p=new LinearLayout.LayoutParams(-1,-2);p.bottomMargin=(int)(12*getResources().getDisplayMetrics().density);ll.addView(v,p);}
    private void addCredits(LinearLayout ll){
        LinearLayout credits=expandable(ll,"CREDITS & LICENSES",false);
        add(credits,txt("Thanks to the CHIRP contributors. This independent GPL-3.0-or-later engine includes CHIRP drivers from revision 8e8626a6fe53.",14));
        add(credits,button("CHIRP project",()->openCredit("https://github.com/kk7ds/chirp")));
        add(credits,button("HamSpot Engine source",()->openCredit("https://github.com/guns4america/hamspotengine")));
        add(credits,button("Read GPL v3 license",()->showEngineLicense()));
        add(credits,txt("PocketCHIRP provided a transport timing research reference. USB serial transport uses usb-serial-for-android; Python integration uses Chaquopy.",14));
        add(credits,button("PocketCHIRP",()->openCredit("https://github.com/mjwgeek/PocketCHIRP")));
        add(credits,button("USB serial library",()->openCredit("https://github.com/mik3y/usb-serial-for-android")));
        add(credits,button("Chaquopy",()->openCredit("https://chaquo.com/chaquopy/")));
    }
    private LinearLayout buildScreen(){
        ScrollView scroll=new ScrollView(this);
        LinearLayout ll=new LinearLayout(this);ll.setOrientation(LinearLayout.VERTICAL);ll.setPadding(dp(16),dp(20),dp(16),dp(20));ll.setBackgroundColor(Color.rgb(13,25,38));
                scroll.setFillViewport(true);scroll.setBackgroundColor(Color.rgb(13,25,38));
        scroll.setOnApplyWindowInsetsListener((v,insets)->{
            if(Build.VERSION.SDK_INT>=30){android.graphics.Insets bars=insets.getInsets(WindowInsets.Type.systemBars());v.setPadding(bars.left,bars.top,bars.right,bars.bottom);}
            else v.setPadding(insets.getSystemWindowInsetLeft(),insets.getSystemWindowInsetTop(),insets.getSystemWindowInsetRight(),insets.getSystemWindowInsetBottom());
            return insets;
        });
        scroll.addView(ll);setContentView(scroll);scroll.requestApplyInsets();
        TextView heading=txt("HamSpot Engine",26);heading.setTypeface(null,android.graphics.Typeface.BOLD);heading.setTextColor(0xff36b9e9);add(ll,heading); TextView versionLabel=txt("RADIO PROGRAMMING  /  v"+getEngineVersion(),12);versionLabel.setTextColor(0xff9fc5d9);add(ll,versionLabel); if(getPackageName().equals("com.guns4america.hamspotengine")){playUpdateButton=button("Engine update available - download",()->requestPlayUpdate());add(ll,playUpdateButton);playUpdateButton.setVisibility(View.GONE);playUpdates=com.google.android.play.core.appupdate.AppUpdateManagerFactory.create(this);playUpdates.registerListener(playListener);}
        return ll;
    }
    private void showCompanionHome(){
        LinearLayout ll=buildScreen();
        LinearLayout card=section(ll,"START IN HAMSPOT");
        TextView title=txt("Program any supported radio",21);title.setTypeface(null,android.graphics.Typeface.BOLD);add(card,title);
        add(card,txt("The Engine is HamSpot's companion for radio programming. Select your radio model, create or open a memory project, and choose Read or Write in the main HamSpot app. HamSpot will open the correct driver here automatically.",16));
        companionStatus=txt("",14);companionStatus.setTextColor(0xff9fc5d9);add(card,companionStatus);
        openHamSpotButton=button("Open HamSpot programming",()->openHamSpot());add(card,openHamSpotButton);refreshCompanion();
        add(card,txt("In HamSpot: Radio > Programming > Projects.",14));
        LinearLayout advanced=expandable(ll,"Engine diagnostics",false);
        add(advanced,txt("Engine v"+getEngineVersion()+" / Android "+Build.VERSION.RELEASE+"\nNo radio selected. Driver and transport diagnostics are available after starting a read or write from HamSpot.",14));
        add(advanced,button("Copy Engine information",()->{
            android.content.ClipboardManager clipboard=(android.content.ClipboardManager)getSystemService(CLIPBOARD_SERVICE);
            clipboard.setPrimaryClip(ClipData.newPlainText("HamSpot Engine information","Engine "+getEngineVersion()+" / Android "+Build.VERSION.RELEASE+"\nHamSpot installed: "+companionAvailable()));
            Toast.makeText(this,"Engine information copied",Toast.LENGTH_SHORT).show();
        }));
        addCredits(ll);
    }
    @Override public void onCreate(Bundle b){
        super.onCreate(b);
        String action=getIntent().getAction();
        boolean programmingRequest=(Intent.ACTION_GET_CONTENT.equals(action)||Intent.ACTION_SEND.equals(action))&&"text/csv".equals(getIntent().getType())&&getIntent().getStringExtra("radio_model")!=null&&!getIntent().getStringExtra("radio_model").trim().isEmpty();
        if(!programmingRequest){showCompanionHome();return;}
        usb=(UsbManager)getSystemService(USB_SERVICE);
        returningCsv=Intent.ACTION_GET_CONTENT.equals(getIntent().getAction())&&"text/csv".equals(getIntent().getType()); uv17r=(returningCsv||Intent.ACTION_SEND.equals(getIntent().getAction()))&&"UV-17R".equals(getIntent().getStringExtra("radio_model"));
        driverId=getIntent().getStringExtra("chirp_driver_id");
        boolean tdH8="TIDRADIO_TD-H8".equals(driverId)&&"TIDRADIO".equals(getIntent().getStringExtra("radio_vendor"))&&"TD-H8".equals(getIntent().getStringExtra("radio_model"));
        boolean ft65="Yaesu_FT-65R".equals(driverId)&&"Yaesu".equals(getIntent().getStringExtra("radio_vendor"))&&"FT-65R".equals(getIntent().getStringExtra("radio_model"));
        verifiedDriver=tdH8||ft65;
        genericUpload=Intent.ACTION_SEND.equals(getIntent().getAction())&&tdH8;
        ft65Upload=Intent.ACTION_SEND.equals(getIntent().getAction())&&ft65;
        experimentalUpload=Intent.ACTION_SEND.equals(getIntent().getAction())&&driverId!=null&&!driverId.isEmpty()&&!verifiedDriver;
        genericUpload=genericUpload||ft65Upload||experimentalUpload;
        genericRead=genericUpload||(returningCsv&&driverId!=null&&!driverId.isEmpty());
        String requested=getIntent().getStringExtra("radio_model");
        modelName=genericRead?requested:uv17r?"UV-17R":"UV-5R";
        vendorName=genericRead?getIntent().getStringExtra("radio_vendor"):"Baofeng";
        invalidSelection=(driverId!=null&&!genericRead)||(genericRead&&(modelName==null||vendorName==null))||
            (!genericRead&&requested!=null&&!requested.equals("UV-5R")&&!requested.equals("UV-17R"));
        if(Intent.ACTION_SEND.equals(getIntent().getAction()) && "text/csv".equals(getIntent().getType())){
            Uri uri=getIntent().getData();
            if(uri!=null && "content".equals(uri.getScheme()) &&
                (getPackageName().endsWith(".preview")?"com.guns4america.hamspot.preview.files":"com.guns4america.hamspot.files").equals(uri.getAuthority())){
                try(InputStream in=getContentResolver().openInputStream(uri); ByteArrayOutputStream out=new ByteArrayOutputStream()){
                    if(in==null)throw new IOException("Cannot open memory list");
                    byte[] buffer=new byte[8192];for(int n;(n=in.read(buffer))>=0;){if(out.size()+n>5000000)throw new IOException("CSV too large");out.write(buffer,0,n);}
                    incomingCsv=out.toString("UTF-8");
                }catch(Exception e){android.util.Log.w("HamSpotEngine","Cannot accept write project",e);}
            }
        }
        if(Build.VERSION.SDK_INT>=33)registerReceiver(receiver,new IntentFilter(ACTION),Context.RECEIVER_NOT_EXPORTED);
        else registerReceiver(receiver,new IntentFilter(ACTION));
        receiverRegistered=true;
        LinearLayout ll=buildScreen();
        add(ll,txt("Baofeng_UV-5RH_Pro".equals(driverId)?"Experimental UV-5RH Pro USB read/write. Hardware verification pending; retain your backup.":genericRead?(verifiedDriver?"Powered by CHIRP - hardware-verified channel programming":"Powered by CHIRP - experimental driver-controlled programming"):uv17r?"Powered by CHIRP - UV-17Pro compatibility driver (hardware-verified channel programming)":"Powered by CHIRP - UV-5R channel programming",16));
        TextView radioTitle=txt(vendorName+" "+modelName,21);radioTitle.setTypeface(null,android.graphics.Typeface.BOLD);radioTitle.setPadding(dp(16),dp(16),dp(16),dp(16));radioTitle.setBackground(surface(0xff203747,0xff38566a,16));add(ll,radioTitle); LinearLayout connectionCard=section(ll,"CONNECTION");
        connectionHelp=txt(genericRead?"Close other programming apps before connecting.": "Radio connection order:\n1. Remove the radio from the charging dock and turn it OFF.\n2. Connect the programming cable to the radio and your phone while the radio is OFF.\n3. Turn the radio ON and select a quiet channel.\n4. Refresh USB devices if needed, then read or write.\n\nIf the radio was already on when connected, turn it off and reconnect the cable before powering on. Close other programming apps and disconnect RepeaterBook USB if connected.",15);
        driverInstructions=txt("",15);
        if(!invalidSelection){
            TextView label=txt("Connection method",15);label.setTypeface(null,android.graphics.Typeface.BOLD);add(connectionCard,label);
            transportSelector=new RadioGroup(this);transportSelector.setOrientation(LinearLayout.HORIZONTAL);
            transportSelector.setPadding(dp(8),dp(4),dp(8),dp(4));transportSelector.setBackground(surface(0xff203747,0xff38566a,12));
            usbOption=new RadioButton(this);bleOption=new RadioButton(this);classicOption=new RadioButton(this);
            usbOption.setId(View.generateViewId());bleOption.setId(View.generateViewId());classicOption.setId(View.generateViewId());
            usbOption.setText("USB");bleOption.setText("BLE");classicOption.setText("Classic");
            for(RadioButton option:new RadioButton[]{usbOption,bleOption,classicOption}){
                option.setTextColor(0xffdceef7);option.setTextSize(15);
                option.setButtonTintList(android.content.res.ColorStateList.valueOf(0xff36b9e9));
                option.setMinHeight(dp(48));transportSelector.addView(option,new RadioGroup.LayoutParams(0,-2,1f));
            }
            String preferred=preferredMethod();
            boolean writeLaunch=Intent.ACTION_SEND.equals(getIntent().getAction());
            int preferredId=preferred.equals("ble")&&(!writeLaunch||bleUploadAllowed())?bleOption.getId():preferred.equals("classic")&&!writeLaunch?classicOption.getId():usbOption.getId();
            if("Baofeng_UV-5RH_Pro".equals(driverId)){preferredId=usbOption.getId();bleOption.setEnabled(false);classicOption.setEnabled(false);}
            transportSelector.check(preferredId);add(connectionCard,transportSelector);
            savedConnection=txt("",13);savedConnection.setTextColor(0xff9fc5d9);add(connectionCard,savedConnection);
        }
        LinearLayout instructionsCard=expandable(connectionCard,"Connection instructions",false);add(instructionsCard,connectionHelp);if(genericRead)add(instructionsCard,driverInstructions);
        deviceLabel=txt("USB cable",15);deviceLabel.setTypeface(null,android.graphics.Typeface.BOLD);add(connectionCard,deviceLabel);
        cables=new Spinner(this);cables.setPadding(dp(12),dp(12),dp(12),dp(12));cables.setBackground(surface(0xff203747,0xff38566a,12));add(connectionCard,cables);
        refresh=button("Refresh USB devices",()->{if(isBle()&&bleCallback!=null){stopBleScan();showScanResults();update();}else scan();});add(connectionCard,refresh);
        pairClassic=button("Pair adapter in Android settings",()->{try{startActivity(new Intent(android.provider.Settings.ACTION_BLUETOOTH_SETTINGS));}catch(Exception e){Toast.makeText(this,"Open Bluetooth settings to pair the adapter.",Toast.LENGTH_LONG).show();}});add(connectionCard,pairClassic);pairClassic.setVisibility(View.GONE);
        connectionState=txt("",14);connectionState.setTextColor(0xff9fc5d9);add(connectionCard,connectionState);connectionState.setVisibility(View.GONE);
        diagnosticsPanel=new LinearLayout(this);diagnosticsPanel.setOrientation(LinearLayout.VERTICAL);add(connectionCard,diagnosticsPanel);
        LinearLayout diagnostics=expandable(diagnosticsPanel,"Bluetooth diagnostics",false);
        adapterDiagnostics=txt("",14);adapterDiagnostics.setTextColor(0xff9fc5d9);add(diagnostics,adapterDiagnostics);
        attemptDiagnostics=txt("",14);add(diagnostics,attemptDiagnostics);
        copyDiagnostics=button("Copy Bluetooth diagnostics",()->copyWirelessDiagnostics());add(diagnostics,copyDiagnostics);
        LinearLayout advanced=expandable(connectionCard,"Advanced serial settings",false);forgetConnection=button("Forget saved connection",()->{connectionPreferences().edit().remove(prefKey("method")).remove(prefKey("ble")).remove(prefKey("classic")).apply();refreshSavedConnection();});add(advanced,forgetConnection);standardLines=new CheckBox(this);standardLines.setText("Standard serial control (DTR / RTS)");standardLines.setTextColor(Color.rgb(222,238,247));standardLines.setChecked(false);if(!genericRead)add(advanced,standardLines);
        relaxedTiming=new CheckBox(this);relaxedTiming.setText("Relaxed startup timing");relaxedTiming.setTextColor(Color.rgb(222,238,247));relaxedTiming.setChecked(true);if(!genericRead)add(advanced,relaxedTiming);else {serialHelp=txt("Serial timing, baud rate and control lines are managed by the selected CHIRP driver.",14);add(advanced,serialHelp);}
        LinearLayout programming=section(ll,"PROGRAMMING");read=button("Read radio",()->{writing=false;confirm();});add(programming,read);
        if(Intent.ACTION_SEND.equals(getIntent().getAction())&&!invalidSelection&&(!genericRead||genericUpload)){
            add(ll,txt(incomingCsv==null?"No valid HamSpot channel list received. Return to HamSpot and try again.":"iRadio_UV-98_nicFW880".equals(driverId)?"HamSpot project received. Experimental USB channel programming. Only reviewed changes and explicit deletions are uploaded.":genericUpload?"HamSpot project received. Only reviewed updates and explicit deletions will be uploaded.":"HamSpot channel list received. Only listed memory slots will be updated; unlisted slots are retained.",15));
            write=button("iRadio_UV-98_nicFW880".equals(driverId)?"Write channels":"Write radio",()->new AlertDialog.Builder(this).setTitle(ft65Upload?"Program FT-65R memories?":experimentalUpload?"Experimental programming: "+modelName:genericUpload?"Program TD-H8 memories?":uv17r?"Program UV-17R memories?":"Write UV-5R channels?")
                 .setMessage(isBle()?"Selected device: "+cables.getSelectedItem()+"\n\nBluetooth upload: native TD-H8 or experimental TD-BL dongle programming of the selected supported radio. Read successfully first to verify the adapter baud. Keep this radio powered on and nearby; do not switch apps or interrupt the transfer. A fresh backup, full change review, per-block acknowledgements and a separate readback are required. Uploads are never automatically retried.":(experimentalUpload?"Experimental: this radio is not hardware verified in HamSpot. Use at your own risk. A failed upload may corrupt radio settings. Export your backup and follow the driver instructions.\n\n":"")+"Connect while OFF, then power ON outside the charging dock. "+"A fresh backup and complete change review are required. Verification will follow the upload. For Baofeng radios you will be asked to power-cycle first."+" No write packets will be sent until approval.")
                .setNegativeButton("Cancel",null).setPositiveButton("Read and review",(d,w)->{writing=true;begin();}).show());
            add(programming,write);
        }
        acknowledgeBle=button("Acknowledge Bluetooth mismatch",()->new AlertDialog.Builder(this).setTitle("Resolve Bluetooth verification mismatch?")
            .setMessage("The last readback does not match the reviewed image. Inspect the radio and saved backups before continuing. Acknowledging is not verification; it only allows a new reviewed upload with a fresh backup.")
            .setNegativeButton("Cancel",null).setPositiveButton("I inspected the radio", (d,w)->acknowledgeBleMismatch()).show());
        add(programming,acknowledgeBle);acknowledgeBle.setVisibility(View.GONE);
        retry=button("Retry read",()->{scan();if(!isWireless()&&!choices.isEmpty()){writing=false;confirm();}});add(programming,retry);retry.setVisibility(View.GONE);
        conflictSettings=button("Open RepeaterBook app settings",()->{try{startActivity(new Intent(android.provider.Settings.ACTION_APPLICATION_DETAILS_SETTINGS,Uri.parse("package:com.zbm2.repeaterbook")));}catch(Exception e){startActivity(new Intent(android.provider.Settings.ACTION_SETTINGS));}});add(programming,conflictSettings);conflictSettings.setVisibility(View.GONE);
        progress=new ProgressBar(this,null,android.R.attr.progressBarStyleHorizontal);progress.setMax(100);progress.setProgressTintList(android.content.res.ColorStateList.valueOf(0xff36b9e9));add(programming,progress);
        status=txt("Loading the official CHIRP driver...",16);status.setPadding(dp(16),dp(14),dp(16),dp(14));status.setBackground(surface(0xff203747,0xff38566a,16));add(programming,status);
        LinearLayout backups=section(ll,"BACKUPS & EXPORT");backup=txt("Original radio images are retained on this device. Export them for safekeeping.",15);add(backups,backup);
        if(returningCsv){returnCsv=button("Use latest read in HamSpot",()->returnLatestCsv());add(backups,returnCsv);}
        exportCsv=button("Export memories (CHIRP CSV)",()->export("memories.csv","text/csv",21));add(backups,exportCsv);
        exportImage=button("Export original radio image",()->export("original.img","application/octet-stream",22));add(backups,exportImage);
        LinearLayout support=section(ll,"SUPPORT");add(support,button("Report radio compatibility",()->{
            String message="HamSpot Programming Engine compatibility report\nRadio: "+vendorName+" "+modelName+"\nCHIRP driver: "+(driverId==null?"Dedicated":driverId)+"\nEngine: "+getEngineVersion()+" / CHIRP 8e8626a6fe53\nTransport: "+(activeClassic?"Bluetooth Classic SPP":activeBle?"Bluetooth LE":"USB")+"\nAndroid: "+Build.VERSION.RELEASE+"\nOutcome: "+compatibilityOutcome+"\nDescribe the issue and connection: ";
            Intent report=new Intent(Intent.ACTION_SEND).setType("text/plain").putExtra(Intent.EXTRA_SUBJECT,"HamSpot radio compatibility").putExtra(Intent.EXTRA_TEXT,message);
            startActivity(Intent.createChooser(report,"Share compatibility report"));
        }));
        add(ll,txt("Experimental writing requires a confirmed HamSpot project and fresh backup.",14));
        addCredits(ll);
        File directory=backupDirectory();
        File[] past=directory.listFiles(f->f.isDirectory()&&new File(f,"original.img").isFile());
        if(past!=null&&past.length>0){Arrays.sort(past,Comparator.comparingLong(File::lastModified).reversed());latest=past[0];}
        cables.setOnItemSelectedListener(new android.widget.AdapterView.OnItemSelectedListener(){
            @Override public void onItemSelected(android.widget.AdapterView<?> parent,View view,int position,long id){update();}
            @Override public void onNothingSelected(android.widget.AdapterView<?> parent){update();}
        });
        if(transportSelector!=null)transportSelector.setOnCheckedChangeListener((group,checked)->{if(!busy)scan();});
        scan();
        executor.execute(()->{try {
            if(invalidSelection)throw new IOException("Unsupported or invalid radio selection. Launch a matching project from HamSpot.");
            if(!Python.isStarted())Python.start(new AndroidPlatform(this));
            String driver;
            String instructions="";
            if(genericRead){
                org.json.JSONObject info=new org.json.JSONObject(Python.getInstance().getModule("universal").callAttr("driver_info",driverId,vendorName,modelName).toString());
                driver=info.getString("name");driverBaud=info.getInt("baud");instructions=info.optString("instructions");
            }else driver=Python.getInstance().getModule("engine").callAttr("self_test").toString();
            final String prompt=instructions;
            final org.json.JSONObject bluetoothRecovery=hasBleJournal()?readBlePending():new org.json.JSONObject();
            runOnUiThread(()->{applyBlePending(bluetoothRecovery);if(blePendingFolder!=null)latest=blePendingFolder;ready=true;status.setText("Ready: "+(uv17r?"UV-17R (UV-17Pro compatibility)":driver)+(genericRead?(verifiedDriver?" - USB hardware-verified channel programming":" - experimental programming, not hardware verified"):" - hardware-verified channel programming"));if(genericRead){driverReadInstructions=prompt;driverInstructions.setText("CHIRP driver instructions:\n"+prompt);}if(isWireless())refreshWirelessInstructions();if(blePendingFolder!=null||bleJournalBlocked)status.setText(blePendingNotice());update();});
        }catch(Throwable e){runOnUiThread(()->{status.setText("Engine initialization failed: "+e.getMessage());update();});}});
    }
    private boolean exactTDH8(){
        return "TIDRADIO_TD-H8".equals(driverId)&&"TIDRADIO".equals(vendorName)&&"TD-H8".equals(modelName);
    }
    private boolean baofengBle(){return !invalidSelection&&!genericRead&&("UV-5R".equals(modelName)||"UV-17R".equals(modelName));}
    private boolean hasBleJournal(){return exactTDH8()||baofengBle();}
    private boolean bleUploadAllowed(){return (exactTDH8()&&genericUpload&&!experimentalUpload&&!ft65Upload)||baofengBle();}
    private org.json.JSONObject readBlePending()throws Exception{
        return new org.json.JSONObject(Python.getInstance().getModule("write_verification").callAttr("pending_ble_info",backupDirectory().getAbsolutePath()).toString());
    }
    private void applyBlePending(org.json.JSONObject pending){
        if(pending==null){bleJournalBlocked=true;return;}
        bleJournalBlocked=false;
        if(pending.has("folder")){
            String name=pending.optString("folder");
            if(!name.matches("[0-9]+-[0-9a-f-]{36}")){bleJournalBlocked=true;return;}
            blePendingFolder=new File(backupDirectory(),name);
            blePendingCount=pending.optInt("changed");
            blePendingState=pending.optString("state");
        }else{blePendingFolder=null;blePendingCount=0;blePendingState="";}
    }
    private String blePendingNotice(){
        if(bleJournalBlocked)return "Bluetooth recovery journal unavailable. Writes are blocked until the journal can be checked.";
        return "mismatch".equals(blePendingState)?"Bluetooth READBACK MISMATCH. Inspect the original and readback backups before acknowledging the mismatch. Writes are blocked.":"Bluetooth upload verification pending. Enable Bluetooth programming and read the same radio again, or confirm a USB read of that same radio. Writes are blocked until verified.";
    }
    private String bluetoothKey(BluetoothDevice device)throws Exception{
        if(device==null)return "";
        byte[] bytes=java.security.MessageDigest.getInstance("SHA-256").digest(device.getAddress().toUpperCase(Locale.US).getBytes(java.nio.charset.StandardCharsets.UTF_8));
        StringBuilder result=new StringBuilder();for(byte b:bytes)result.append(String.format(Locale.US,"%02x",b&255));return result.toString();
    }
    private void acknowledgeBleMismatch(){
        if(busy||!"mismatch".equals(blePendingState)||!TRANSFER_ACTIVE.compareAndSet(false,true))return;
        busy=true;update();
        executor.execute(()->{
            org.json.JSONObject pending=null;String message;
            try{
                boolean acknowledged=Python.getInstance().getModule("write_verification").callAttr("acknowledge_ble_mismatch",backupDirectory().getAbsolutePath()).toBoolean();
                pending=readBlePending();
                message=acknowledged?"Mismatch acknowledged; original and readback retained. A new write still requires a fresh backup and approval.":"No current mismatch to acknowledge.";
            }catch(Exception e){message="Could not resolve Bluetooth recovery journal: "+e.getMessage();}
            finally{TRANSFER_ACTIVE.set(false);}
            final org.json.JSONObject result=pending;final String text=message;
            runOnUiThread(()->{if(!destroyed){applyBlePending(result);finishRead(text,result!=null);}});
        });
    }
    private File backupDirectory(){
        if(invalidSelection)return new File(getNoBackupFilesDir(),"invalid_selection");
        if(!genericRead)return new File(getNoBackupFilesDir(),uv17r?"reads_uv17r":"reads");
        return driverBackupDirectory(driverId,vendorName,modelName);
    }
    private File driverBackupDirectory(String id,String vendor,String model){
        String key=android.util.Base64.encodeToString((id+"\n"+vendor+"\n"+model).getBytes(java.nio.charset.StandardCharsets.UTF_8),android.util.Base64.URL_SAFE|android.util.Base64.NO_WRAP|android.util.Base64.NO_PADDING);
        return new File(getNoBackupFilesDir(),"driver_reads/"+key);
    }
    private org.json.JSONObject readIdentity(File folder)throws Exception{
        File file=new File(folder,"identity.json");
        if(!file.isFile()||file.length()>16384)throw new IOException("Missing driver identity");
        return new org.json.JSONObject(new String(java.nio.file.Files.readAllBytes(file.toPath()),java.nio.charset.StandardCharsets.UTF_8));
    }
    private boolean acceptedIdentity(String id,String vendor,String model){
        if(driverId.equals(id)&&vendorName.equals(vendor)&&modelName.equals(model))return true;
        return "TIDRADIO_TD-H8".equals(driverId)&&"TIDRADIO".equals(vendor)&&(
            ("TIDRADIO_TD-H8-HAM".equals(id)&&"TD-H8-HAM".equals(model))||
            ("TIDRADIO_TD-H8-GMRS".equals(id)&&"TD-H8-GMRS".equals(model))||
            ("TIDRADIO_TD-H8-HAM_G3".equals(id)&&"TD-H8-HAM (G3)".equals(model)));

    }
    private void scan(){
        if(busy)return;
        stopBleScan();
        refresh.setText(isClassic()?"Refresh paired adapters":isBle()?"Scan Bluetooth radios":"Refresh USB devices");
        deviceLabel.setText(isClassic()?"Paired Bluetooth Classic adapter":isBle()?"Bluetooth LE radio or UART adapter":"USB cable");
        connectionState.setVisibility(isWireless()?View.VISIBLE:View.GONE);
        pairClassic.setVisibility(isClassic()?View.VISIBLE:View.GONE);
        if(isWireless()){
            refreshWirelessInstructions();
        }else if(genericRead){
            connectionHelp.setText("Connect the programming cable and follow the driver instructions. Close other programming apps first.");
        }else{
            connectionHelp.setText("Radio connection order:\n1. Turn the radio OFF and remove it from the charging dock.\n2. Connect the USB programming cable to the radio and phone.\n3. Turn the radio ON and select a quiet channel.\n4. Refresh USB devices if needed. Close other programming apps.");
        }
        driverInstructions.setVisibility(isWireless()?View.GONE:View.VISIBLE);
        if(serialHelp!=null)serialHelp.setVisibility(isWireless()?View.GONE:View.VISIBLE);
        standardLines.setVisibility(isWireless()?View.GONE:View.VISIBLE);
        if(isClassic()){scanClassic();return;}
        if(isBle()){scanBle();return;}
        choices.clear();choices.addAll(UsbSerialProber.getDefaultProber().findAllDrivers(usb));
        ArrayList<String> names=new ArrayList<>();
        for(UsbSerialDriver d:choices){UsbDevice device=d.getDevice();names.add((device.getProductName()==null?"USB serial cable":device.getProductName())+String.format(Locale.US," (%04X:%04X)",device.getVendorId(),device.getProductId()));}
        if(names.isEmpty())names.add("No USB cable detected");
        ArrayAdapter<String> adapter=new ArrayAdapter<>(this,android.R.layout.simple_spinner_dropdown_item,names);cables.setAdapter(adapter);update();
    }
    private void refreshWirelessInstructions(){
            int baud=genericRead?driverBaud:uv17r?115200:9600;
            connectionHelp.setText(isClassic()?"Pair a compatible serial (SPP) adapter in Android settings, connect it to the radio, and configure its serial side for the selected driver ("+baud+" baud, 8N1). Classic is experimental and read-only.":"Enable Bluetooth programming on the radio, or select a compatible BLE UART adapter. Close other programming apps. "+(bleUploadAllowed()?"Bluetooth writing requires a fresh backup, approval and readback. For the TD-BL adapter, read the radio first to verify baud.":"Bluetooth reads only; an external adapter must already match the selected radio's serial configuration ("+baud+" baud, 8N1)."));
    }
    private String getEngineVersion(){
        try{return getPackageManager().getPackageInfo(getPackageName(),0).versionName;}catch(Exception ignored){return "unknown";}
    }
    private SharedPreferences connectionPreferences(){return getSharedPreferences("radio_connections_v1",MODE_PRIVATE);}
    // HamSpot projects are currently keyed by make/model; the driver-specific
    // backup identity is stable for read and write launches of that project.
    private String prefKey(String field){return backupDirectory().getName()+":"+field;}
    private String preferredMethod(){
        String method=connectionPreferences().getString(prefKey("method"),"usb");
        return "ble".equals(method)||"classic".equals(method)?method:"usb";
    }
    private String preferredDevice(){return connectionPreferences().getString(prefKey(isClassic()?"classic":"ble"),"");}
    private void refreshSavedConnection(){
        if(savedConnection==null)return;
        boolean exists=connectionPreferences().contains(prefKey("method"));
        String method=preferredMethod();
        savedConnection.setVisibility(exists?View.VISIBLE:View.GONE);
        savedConnection.setText("Last successful connection: "+("ble".equals(method)?"Bluetooth LE":"classic".equals(method)?"Bluetooth Classic":"USB"));
        if(forgetConnection!=null){forgetConnection.setVisibility(exists?View.VISIBLE:View.GONE);forgetConnection.setEnabled(!busy);}
    }
    private void rememberConnection(boolean ble,boolean classic,BluetoothDevice device){
        if(invalidSelection)return;
        try{
            String method=ble?"ble":classic?"classic":"usb";
            SharedPreferences.Editor edit=connectionPreferences().edit().putString(prefKey("method"),method);
            if(ble||classic){
                String key=bluetoothKey(device);
                if(key.isEmpty())return;
                edit.putString(prefKey(method),key);
            }
            edit.apply();
            refreshSavedConnection();
        }catch(Exception e){android.util.Log.w("HamSpotEngine","Could not retain connection preference",e);}
    }
    private boolean matchesRemembered(BluetoothDevice device){
        try{String key=preferredDevice();return !key.isEmpty()&&key.equals(bluetoothKey(device));}catch(Exception e){return false;}
    }
    private void selectRememberedDevice(){
        if(!isWireless()||busy||cables.getSelectedItemPosition()>0)return;
        for(int i=0;i<bleChoices.size();i++){
            if(matchesRemembered(bleChoices.get(i))){cables.setSelection(i+1);return;}
        }
    }
    private boolean selectedRememberedDevice(){
        int p=cables.getSelectedItemPosition();
        return p>0&&p<=bleChoices.size()&&matchesRemembered(bleChoices.get(p-1));
    }
    private boolean isBle(){return transportSelector!=null&&bleOption!=null&&transportSelector.getCheckedRadioButtonId()==bleOption.getId();}
    private boolean isClassic(){return transportSelector!=null&&classicOption!=null&&transportSelector.getCheckedRadioButtonId()==classicOption.getId();}
    private boolean isWireless(){return isBle()||isClassic();}
    private boolean classicPermission(){return Build.VERSION.SDK_INT<31||checkSelfPermission(Manifest.permission.BLUETOOTH_CONNECT)==PackageManager.PERMISSION_GRANTED;}
    private boolean wirelessPermission(){return isClassic()?classicPermission():blePermission();}
    private boolean blePermission(){
        if(Build.VERSION.SDK_INT>=31)return checkSelfPermission(Manifest.permission.BLUETOOTH_SCAN)==PackageManager.PERMISSION_GRANTED&&checkSelfPermission(Manifest.permission.BLUETOOTH_CONNECT)==PackageManager.PERMISSION_GRANTED;
        return checkSelfPermission(Manifest.permission.ACCESS_FINE_LOCATION)==PackageManager.PERMISSION_GRANTED;
    }
    private void stopBleScan(){
        ScanCallback callback=bleCallback; BluetoothLeScanner scanner=bleScanner;
        bleCallback=null;bleScanner=null;scanHandler.removeCallbacksAndMessages(null);
        if(callback!=null&&scanner!=null)try{scanner.stopScan(callback);}catch(Exception ignored){}
        if(refresh!=null&&isBle())refresh.setText("Scan Bluetooth radios");
    }
    private void showScanResults(){
        if(!isBle()||busy)return;
        connectionState.setText(selectedRememberedDevice()?"Saved Bluetooth device found and selected. Confirm the device before reading or writing.":bleChoices.isEmpty()?"No nearby BLE devices found. Enable radio Bluetooth programming, then scan again.":bleChoices.size()+" nearby BLE device"+(bleChoices.size()==1?"":"s")+" found. "+(!preferredDevice().isEmpty()&&cables.getSelectedItemPosition()<=0?"Saved device not selected. Choose a radio or scan again.":"Select your radio. UART indicates a recognized advertised service."));
    }
    private void scanClassic(){
        bleChoices.clear();adapterEvidence.clear();
        bleNames=new ArrayAdapter<>(this,android.R.layout.simple_spinner_dropdown_item,new ArrayList<>());
        bleNames.add("Choose a paired serial adapter");cables.setAdapter(bleNames);update();
        if(pendingVerificationCount>0||blePendingFolder!=null||bleJournalBlocked){connectionState.setText("Finish the pending verification over its original Bluetooth LE connection or USB first.");return;}
        if(!classicPermission()){
            connectionState.setText("Allow Nearby devices access to list paired adapters.");
            requestPermissions(new String[]{Manifest.permission.BLUETOOTH_CONNECT},BLE_PERMISSIONS);return;
        }
        try{
            BluetoothManager manager=(BluetoothManager)getSystemService(BLUETOOTH_SERVICE);
            BluetoothAdapter adapter=manager==null?null:manager.getAdapter();
            if(adapter==null||!adapter.isEnabled()){connectionState.setText("Turn on Bluetooth in Android settings, then refresh.");return;}
            ArrayList<BluetoothDevice> paired=new ArrayList<>(adapter.getBondedDevices());
            paired.sort(Comparator.comparing(BluetoothDevice::getAddress));
            for(BluetoothDevice device:paired){
                if(device.getType()==BluetoothDevice.DEVICE_TYPE_LE)continue;
                String name=device.getName(),address=device.getAddress();
                boolean spp=false;ParcelUuid[] uuids=device.getUuids();
                if(uuids!=null)for(ParcelUuid id:uuids)if(id.getUuid().equals(UUID.fromString("00001101-0000-1000-8000-00805f9b34fb")))spp=true;
                adapterEvidence.put(device,spp?"Paired; cached SPP service present":"Paired; SPP service not confirmed");
                bleChoices.add(device);bleNames.add((name==null||name.isEmpty()?"Paired device":name)+" ("+address.substring(Math.max(0,address.length()-5))+")");
            }
            selectRememberedDevice();
            connectionState.setText(selectedRememberedDevice()?"Saved paired adapter found and selected. Confirm the radio before reading.":bleChoices.isEmpty()?"No paired Classic adapters. Pair the serial adapter in Android settings, then refresh.":"Select the radio's paired SPP adapter. These devices are not yet verified as serial adapters.");
            update();
        }catch(Exception e){connectionState.setText("Cannot list paired adapters: "+e.getMessage());update();}
    }
    private void scanBle(){
        bleChoices.clear();adapterEvidence.clear();
        bleNames=new ArrayAdapter<>(this,android.R.layout.simple_spinner_dropdown_item,new ArrayList<>());
        bleNames.add("Choose a Bluetooth radio");cables.setAdapter(bleNames);update();
        if(pendingVerificationCount>0){connectionState.setText("Finish pending upload verification over USB first.");return;}
        if(!blePermission()){
            connectionState.setText("Allow Nearby devices access to scan and connect.");
            requestPermissions(Build.VERSION.SDK_INT>=31?new String[]{Manifest.permission.BLUETOOTH_SCAN,Manifest.permission.BLUETOOTH_CONNECT}:new String[]{Manifest.permission.ACCESS_FINE_LOCATION},BLE_PERMISSIONS);
            return;
        }
        try{
            BluetoothManager manager=(BluetoothManager)getSystemService(BLUETOOTH_SERVICE);
            BluetoothAdapter adapter=manager==null?null:manager.getAdapter();
            if(adapter==null||!adapter.isEnabled()){connectionState.setText("Turn on Bluetooth in Android settings, then scan again.");return;}
            bleScanner=adapter.getBluetoothLeScanner();
            if(bleScanner==null){connectionState.setText("Bluetooth scanner unavailable. Try again.");return;}
            bleCallback=new ScanCallback(){
                @Override public void onScanResult(int type,ScanResult result){acceptBleResult(this,result);}
                @Override public void onBatchScanResults(java.util.List<ScanResult> results){for(ScanResult result:results)acceptBleResult(this,result);}
                @Override public void onScanFailed(int code){runOnUiThread(()->{if(bleCallback!=this)return;stopBleScan();connectionState.setText("Bluetooth scan failed: "+code+". Try again.");update();});}
            };
            final ScanCallback current=bleCallback;
            connectionState.setText("Scanning nearby BLE devices... ");refresh.setText("Stop scan");
            bleScanner.startScan(null,new ScanSettings.Builder().setScanMode(ScanSettings.SCAN_MODE_LOW_LATENCY).build(),current);
            scanHandler.postDelayed(()->{
                if(bleCallback!=current)return;
                stopBleScan();
                showScanResults();
                update();
            },12000);
        }catch(Exception e){stopBleScan();connectionState.setText("Bluetooth scan unavailable: "+e.getMessage());update();}
    }
    private void acceptBleResult(ScanCallback callback,ScanResult result){
        runOnUiThread(()->{
            if(bleCallback!=callback||!isBle()||busy||destroyed)return;
            try{
                BluetoothDevice device=result.getDevice();
                if(!bleChoices.contains(device)&&bleChoices.size()>=80)return;
                ScanRecord record=result.getScanRecord();
                String name=record==null?null:record.getDeviceName();
                if(name==null||name.isEmpty())name=device.getName();
                boolean uart=false;ArrayList<String> profiles=new ArrayList<>();
                if(record!=null&&record.getServiceUuids()!=null)for(ParcelUuid id:record.getServiceUuids()){
                    UUID u=id.getUuid();
                    if(u.equals(BleSerialTransport.FF00))profiles.add("FF00 UART");
                    else if(u.equals(BleSerialTransport.NUS))profiles.add("Nordic UART");
                    else if(u.equals(BleSerialTransport.HM10))profiles.add("HM-10 UART");
                }
                uart=!profiles.isEmpty();
                if((name==null||name.isEmpty())&&!uart)return;
                if(uart||!adapterEvidence.containsKey(device))adapterEvidence.put(device,uart?"Advertised service: "+String.join(", ",profiles):"No recognized UART service advertised; GATT connection may still discover one");
                if(bleChoices.contains(device)){updateDiagnostics();return;}
                String address=device.getAddress();String suffix=address.substring(Math.max(0,address.length()-5));
                bleChoices.add(device);bleNames.add((name==null||name.isEmpty()?"BLE UART":name)+(uart?" - UART":"")+" ("+suffix+")");
                selectRememberedDevice();
                connectionState.setText(selectedRememberedDevice()?"Saved Bluetooth device found. Scanning for alternatives...":"Scanning... "+bleChoices.size()+" found. Select your radio or stop the scan.");
                update();
            }catch(SecurityException ignored){}
        });
    }
    @Override public void onRequestPermissionsResult(int code,String[] permissions,int[] results){
        super.onRequestPermissionsResult(code,permissions,results);
        if(code==BLE_PERMISSIONS&&isWireless()&&!busy){
            if(wirelessPermission())scan();
            else {connectionState.setText("Bluetooth permission denied. Allow Nearby devices (or location on older Android), then scan again.");update();}
        }
    }
    private void update(){updateDiagnostics();if(busy)getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);else getWindow().clearFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);refreshPlayUpdate();refreshSavedConnection();boolean ble=isBle(),wireless=isWireless();boolean available=wireless?cables.getSelectedItemPosition()>0&&cables.getSelectedItemPosition()<=bleChoices.size()&&pendingVerificationCount==0&&(!isClassic()||(blePendingFolder==null&&!bleJournalBlocked)):!choices.isEmpty();read.setEnabled(ready&&!busy&&available);read.setText(blePendingFolder!=null?"Read and verify":"Read radio");if(write!=null){write.setEnabled(ready&&!busy&&(!wireless||(ble&&bleUploadAllowed()))&&available&&incomingCsv!=null&&pendingVerificationCount==0&&blePendingFolder==null&&!bleJournalBlocked);write.setText("iRadio_UV-98_nicFW880".equals(driverId)?(wireless?"Write channels (USB required)":"Write channels"):wireless?(ble&&bleUploadAllowed()?"Write radio":"Write radio (USB required)"):"Write radio");}if(acknowledgeBle!=null){acknowledgeBle.setVisibility("mismatch".equals(blePendingState)?View.VISIBLE:View.GONE);acknowledgeBle.setEnabled(ready&&!busy);}refresh.setEnabled(!busy);pairClassic.setEnabled(!busy);cables.setEnabled(!busy);if(transportSelector!=null){transportSelector.setEnabled(!busy);usbOption.setEnabled(!busy);bleOption.setEnabled(!busy);classicOption.setEnabled(!busy);}if(standardLines!=null)standardLines.setEnabled(!busy);if(relaxedTiming!=null)relaxedTiming.setEnabled(!busy);exportImage.setEnabled(!busy&&latest!=null&&new File(latest,"original.img").isFile());exportCsv.setEnabled(!busy&&latest!=null&&new File(latest,"memories.csv").isFile());if(returnCsv!=null)returnCsv.setEnabled(!busy&&latest!=null&&new File(latest,"original.img").isFile()&&new File(latest,"memories.csv").isFile());}
    private void confirm(){final boolean confirmUsb=blePendingFolder!=null;new AlertDialog.Builder(this).setTitle(confirmUsb?"Verify the same "+modelName+"?":"Read "+modelName+"?").setMessage(confirmUsb?"Confirm this is the same physical radio as the pending Bluetooth upload. For Baofeng, power-cycle the radio first. Keep the same adapter attached, or use USB. This is a fresh read-only verification; no memory writes will be sent.":isWireless()?"Selected device: "+cables.getSelectedItem()+"\n\n"+(isClassic()?"Connect the paired SPP adapter to the radio and ensure its serial settings match the selected CHIRP driver. Experimental read only.":exactTDH8()?"Keep your TD-H8 nearby and powered on in Bluetooth programming mode. Read only.":"Use a compatible BLE UART adapter or radio. Ensure the adapter is configured for this radio. Experimental read only.")+" No upload will be requested.":genericRead?"Follow the CHIRP driver instructions:\n"+driverReadInstructions+"\n\nRead operation only; keep the cable connected until done.":"Make sure the radio was connected while OFF, then powered ON, outside its charging dock. Read operation only; no upload will be requested. Keep the cable connected until done.").setNegativeButton("Cancel",null).setPositiveButton("Read radio",(d,w)->{usbBleVerificationConfirmed=confirmUsb;begin();}).show();}
    private void begin(){
        if(busy)return;
        if(writing&&(blePendingFolder!=null||bleJournalBlocked)){status.setText(blePendingNotice());return;}
        int position=cables.getSelectedItemPosition();activeBle=isBle();activeClassic=isClassic();selected=null;selectedBle=null;
        if(activeBle||activeClassic){
            if((writing&&(!activeBle||!bleUploadAllowed()))||pendingVerificationCount>0||(activeClassic&&(blePendingFolder!=null||bleJournalBlocked))||position<=0||position>bleChoices.size()||!wirelessPermission())return;
            selectedBle=bleChoices.get(position-1);stopBleScan();connectionState.setText("Selected: "+cables.getSelectedItem());
        }else {
            if(position<0||position>=choices.size())return;
            selected=choices.get(position);
        }
        retry.setVisibility(View.GONE);conflictSettings.setVisibility(View.GONE);busy=true;progress.setProgress(0);update();
        if(activeBle||activeClassic||usb.hasPermission(selected.getDevice()))runRead();
        else {status.setText("Waiting for USB permission... ");try{usb.requestPermission(selected.getDevice(),PendingIntent.getBroadcast(this,0,new Intent(ACTION).setPackage(getPackageName()),PendingIntent.FLAG_IMMUTABLE|PendingIntent.FLAG_UPDATE_CURRENT));}catch(Exception e){finishRead(e.toString(),false);}}
    }
    private void runRead(){
        final boolean useBle=activeBle,useClassic=activeClassic,useWireless=useBle||useClassic;final boolean confirmUsbBle=usbBleVerificationConfirmed;usbBleVerificationConfirmed=false;
        final boolean exactBle=hasBleJournal();final File exactRoot=exactBle?backupDirectory():null;
        status.setText(useClassic?"Connecting to paired Bluetooth SPP adapter... ":useBle?"Connecting to Bluetooth UART... ":genericRead?"Connecting using CHIRP driver ("+driverBaud+" baud)...":uv17r?"Connecting at 115,200 baud...":"Connecting at 9,600 baud...");
        final UsbSerialDriver driver=selected;final BluetoothDevice bluetoothDevice=selectedBle;
        final boolean assertLines=standardLines.isChecked();
        final String evidence=useWireless?selectedAdapterEvidence():"";final int expected=expectedBaud();
        final boolean pace=relaxedTiming.isChecked(); final boolean upload=writing; final String project=incomingCsv; final String deletes=genericUpload||!genericRead?getIntent().getStringExtra("delete_slots"):null;
        if(!TRANSFER_ACTIVE.compareAndSet(false,true)){finishRead("Another engine transfer is still releasing its connection. Try again shortly.",false);return;}
        if(useWireless){lastWirelessReport="Bluetooth "+(useClassic?"Classic SPP":"LE")+" attempt in progress...";updateDiagnostics();}
        executor.execute(()->{
            long started=SystemClock.elapsedRealtime();String stage="Preflight",transport="Not connected",safeError="";
            SerialTransport port=null;SerialBridge bridge=null;
            File folder=null;int count=-1;String failure=null,detectedLabel=null,followupState="",deviceKey="";boolean memoryWriteAttempted=false,externalProgrammer=false;
            org.json.JSONObject recoveryBefore=null,recoveryAfter=null;
            try{
                if(destroyed)throw new IOException("Read canceled");
                if(exactBle){recoveryBefore=readBlePending();if(!upload&&recoveryBefore.has("folder")&&!confirmUsbBle)throw new IOException("Confirm the same physical radio before verification");if(useClassic&&recoveryBefore.has("folder"))throw new IOException("Verify the pending Bluetooth LE upload over BLE or USB first");if(upload&&recoveryBefore.has("folder"))throw new IOException("Resolve previous Bluetooth upload verification before writing");}
                if(useWireless&&upload&&(!useBle||!bleUploadAllowed()))throw new IOException("Bluetooth upload not authorized for this model");
                if(useBle)deviceKey=bluetoothKey(bluetoothDevice);
                int baud=expected;stage="Adapter connection / service discovery";
                port=useClassic?ClassicSerialTransport.open(bluetoothDevice,baud):useBle?BleSerialTransport.open(EngineActivity.this,bluetoothDevice,baud,upload,baofengBle(),baofengBle()?(uv17r?68:20):37):UsbSerialTransport.open(usb,driver,baud,assertLines);
                externalProgrammer=port instanceof BleSerialTransport&&((BleSerialTransport)port).externalProgrammer();
                transport=port.name();stage="Radio driver / clone transfer";
                if(upload&&!port.supportsUpload())throw new IOException("Transport not authorized for upload");
                Thread.sleep(180);
                bridge=new SerialBridge(port,!genericRead&&pace); bridge.uv17=uv17r; bridge.uploadRequested=upload; bridge.generic=genericRead;bridge.driverUpload=genericUpload&&upload;bridge.bleDeviceKey=deviceKey;
                folder=new File(genericRead&&!upload?new File(getNoBackupFilesDir(),"pending_driver_reads"):backupDirectory(),System.currentTimeMillis()+"-"+UUID.randomUUID());
                if(!folder.mkdirs())throw new IOException("Cannot create backup folder");
                count=genericUpload&&upload ? Python.getInstance().getModule("iRadio_UV-98_nicFW880".equals(driverId)?"nicfw_upload":experimentalUpload?"experimental_upload":ft65Upload?"ft65_upload":"tdh8_upload").callAttr("write_radio",bridge,folder.getAbsolutePath(),project,driverId,vendorName,modelName,deletes==null?"":deletes).toInt() : genericRead ? Python.getInstance().getModule("universal").callAttr("read_radio",bridge,folder.getAbsolutePath(),driverId,vendorName,modelName).toInt() : upload ? (uv17r?Python.getInstance().getModule("engine").callAttr("write_uv17r",bridge,folder.getAbsolutePath(),project,deletes==null?"":deletes).toInt():Python.getInstance().getModule("engine").callAttr("write_uv5r",bridge,folder.getAbsolutePath(),project,deletes==null?"":deletes).toInt()) : Python.getInstance().getModule("engine").callAttr(uv17r?"read_uv17r":"read_uv5r",bridge,folder.getAbsolutePath()).toInt();
                stage="Backup and identity checks";
                if(genericRead&&!upload){
                    org.json.JSONObject identity=readIdentity(folder);
                    String id=identity.getString("id"),vendor=identity.getString("vendor"),model=identity.getString("model");
                    if(!driverId.equals(identity.getString("requestedId"))||!acceptedIdentity(id,vendor,model))throw new IOException("Detected driver identity not allowed for this selection");
                    File root=driverBackupDirectory(id,vendor,model);
                    if(!root.isDirectory()&&!root.mkdirs())throw new IOException("Cannot create detected radio backup directory");
                    File destination=new File(root,folder.getName());
                    if(destination.exists()||!folder.renameTo(destination))throw new IOException("Cannot publish detected radio backup");
                    folder=destination;detectedLabel=vendor+" "+model;
                }
                if(!upload){
                    try{if(exactBle&&recoveryBefore!=null&&recoveryBefore.has("folder"))followupState=Python.getInstance().getModule("write_verification").callAttr("verify_ble_pending",exactRoot.getAbsolutePath(),folder.getAbsolutePath(),deviceKey,confirmUsbBle&&!useWireless,modelName,confirmUsbBle&&useBle).toString();
                    else if(!useWireless)followupState=Python.getInstance().getModule("write_verification").callAttr("compare_pending",modelName,folder.getAbsolutePath()).toString();}
                    catch(Exception ex){android.util.Log.w("HamSpotEngine","Pending verification could not be compared",ex);}
                }
            }catch(Throwable e){
                safeError=WirelessDiagnostics.failureCategory(e.getMessage(),stage);
                final String diagnostics=bridge==null?"":bridge.summary();
                memoryWriteAttempted=bridge!=null&&bridge.memoryWriteAttempted; failure=(upload?(memoryWriteAttempted?"Upload failed: ":"Write preparation failed: "):"Read failed: ")+e.getMessage()+"\n"+diagnostics;
                android.util.Log.w("HamSpotEngine",failure,e);
            }finally{
                // Release the original transport before a fresh, read-only verification.
                try{if(port!=null)port.close();}catch(Exception e){android.util.Log.w("HamSpotEngine","Serial close failed",e);}
                try{
                    if(exactTDH8()&&!externalProgrammer&&useBle&&upload&&folder!=null&&(count>0||memoryWriteAttempted)&&!destroyed){
                        org.json.JSONObject pending=readBlePending();
                        if(folder.getName().equals(pending.optString("folder"))){
                            try{
                                followupState=verifyAfterBluetoothUpload(folder,bluetoothDevice,deviceKey);
                                if("verified".equals(followupState)&&count<0){count=pending.getInt("changed");failure=null;}
                            }catch(Exception ex){android.util.Log.w("HamSpotEngine","Separate Bluetooth verification pending",ex);}
                        }
                    }
                    if(exactBle)recoveryAfter=readBlePending();
                }catch(Exception ex){android.util.Log.w("HamSpotEngine","Bluetooth recovery journal unavailable",ex);if(failure==null)failure="Bluetooth recovery journal unavailable; do not write again until checked: "+ex.getMessage();}
                finally{TRANSFER_ACTIVE.set(false);}
            }
            final String report=useWireless?WirelessDiagnostics.format(useClassic,evidence,expected,upload,transport,stage,failure==null,count,followupState,safeError,bridge==null?0:bridge.tx,bridge==null?0:bridge.rx,bridge==null?0:bridge.emptyReads,SystemClock.elapsedRealtime()-started):"";
            final File result=folder;final int n=count;final String error=failure;final String identified=detectedLabel;final boolean wrote=memoryWriteAttempted;final String followup=followupState;final org.json.JSONObject before=recoveryBefore,after=recoveryAfter;
            runOnUiThread(()->{
                if(this.destroyed)return;
                if(useWireless){lastWirelessReport=report;updateDiagnostics();}
                if(result!=null&&new File(result,"original.img").isFile()&&(!genericRead||error==null||(genericUpload&&upload))&&pendingUpload==null)latest=result;
                if(exactBle)applyBlePending(after);
                compatibilityOutcome=(useClassic?"Bluetooth Classic SPP ":useBle?"Bluetooth LE ":"USB ")+(upload?"Write":"Read")+(error==null?" completed":" failed");
                if(error==null){
                    progress.setProgress(100);
                    if(upload){
                        String verification="manual";
                        if((genericUpload||!genericRead)&&n>0){try{File vf=new File(result,"verification.json");if(vf.length()>16384)throw new IOException("Invalid verification report");verification=new org.json.JSONObject(new String(java.nio.file.Files.readAllBytes(vf.toPath()),java.nio.charset.StandardCharsets.UTF_8)).getString("state");}catch(Exception ex){verification="pending";}}
                        compatibilityOutcome="Write: "+verification;
                        if(useWireless){lastWirelessReport+="\nWrite verification: "+(n<0?"Not attempted (canceled)":n==0?"No changes needed":verification);updateDiagnostics();}
                        if(n==0||"verified".equals(verification)||"channels_verified".equals(verification))rememberConnection(useBle,useClassic,bluetoothDevice);
                        String complete=(useBle?"Bluetooth upload: ":"Upload acknowledged: ")+n+" changed memories. Original backup saved. "+(useBle?"Bluetooth disconnected. ":"USB released. ");
                        String details=verification.equals("verified")?"Automatic readback matched the entire clone image.":verification.equals("channels_verified")?"All channel data and names matched. Non-channel bytes differ; inspect the backup if needed.":verification.equals("mismatch")?"READBACK MISMATCH. Do not retry until you inspect the radio and backup.": (useBle?"Verification pending. Re-enable Bluetooth programming and read the same radio, or verify it over USB. No subsequent upload allowed until resolved.":"Verification pending. Follow the driver instructions, power-cycle if required, and read again before another write.");
                        finishRead(n<0?"Write canceled. Original backup saved. No upload was attempted.":n==0?"No radio changes needed. Fresh backup saved. "+(useBle?"Bluetooth disconnected.":"USB released."):complete+details,true);
                        if(n>=0)setResult(RESULT_OK,new Intent().putExtra("written_count",n).putExtra("verification",verification));else setResult(RESULT_CANCELED);
                        if(!useBle&&(!genericRead||experimentalUpload)&&n>0&&verification.equals("pending")){
                            pendingVerificationCount=n;pendingUpload=result;update();showPowerCycle();
                        }else if(useBle&&baofengBle()&&n>0&&verification.equals("pending"))showBlePowerCycle();
                    } else {
                        if((identified==null||identified.equals(vendorName+" "+modelName))&&!"mismatch".equals(followup)&&!"different_device".equals(followup)&&!"different_model".equals(followup)&&blePendingFolder==null&&!bleJournalBlocked&&(pendingVerificationCount==0||"verified".equals(followup)||"channels_verified".equals(followup)))rememberConnection(useBle,useClassic,bluetoothDevice);
                        if(exactBle&&before!=null&&before.has("folder")&&("verified".equals(followup)||"channels_verified".equals(followup)||"mismatch".equals(followup))&&Intent.ACTION_SEND.equals(getIntent().getAction()))setResult(RESULT_OK,new Intent().putExtra("written_count",before.optInt("changed")).putExtra("verification",followup));
                        String verificationNotice=followup.equals("verified")?"\nPrevious upload verified: entire clone image matched.":followup.equals("channels_verified")?"\nPrevious upload verified: all channel data and names matched. Non-channel bytes differ.":followup.equals("mismatch")?"\nPrevious upload readback differs. Confirm this is the same radio and inspect the original backup before writing.":"different_device".equals(followup)?"\nThis is not the original Bluetooth device; pending verification remains.": "different_model".equals(followup)?"\nDetected model does not match the pending upload.":blePendingFolder!=null?"\n"+blePendingNotice():"";
                        if(pendingVerificationCount>0&&!followup.isEmpty()){
                            compatibilityOutcome="Verification: "+followup;
                            int completed=pendingVerificationCount;
                            setResult(RESULT_OK,new Intent().putExtra("written_count",completed).putExtra("verification",followup));
                            if(followup.equals("verified")||followup.equals("channels_verified")){pendingVerificationCount=0;pendingUpload=null;}
                            finishRead("Verification read complete: "+n+" memories. Original pre-write backup retained. USB released."+verificationNotice,true);
                        }else finishRead("Read complete: "+n+" memories."+(identified==null?"":"\nDetected: "+identified)+"\nOriginal backup saved. "+(useWireless?"Bluetooth disconnected.":"USB released.")+verificationNotice,true);
                    }
                }else {if(upload){finishRead(error+(wrote?"\n\nUpload may be incomplete. Retain the backup and read the radio before trying again.":"\n\nNo memory write packets were attempted. Correct the issue and retry."),false);retry.setVisibility(View.GONE);}else finishRead(error,false);}
            });
        });
    }
    private String verifyAfterBluetoothUpload(File writeFolder,BluetoothDevice device,String key)throws Exception{
        if(destroyed)throw new IOException("Verification canceled");
        runOnUiThread(()->{if(!destroyed){status.setText("Upload finished. Reconnecting for fresh read-only verification... ");progress.setProgress(0);}});
        Thread.sleep(1800);
        if(destroyed)throw new IOException("Verification canceled");
        File fresh=new File(writeFolder,"readback_ble");
        if(!fresh.mkdirs())throw new IOException("Cannot create Bluetooth verification folder");
        try(SerialTransport readPort=BleSerialTransport.open(EngineActivity.this,device,driverBaud)){
            SerialBridge readBridge=new SerialBridge(readPort,false);readBridge.generic=true;
            Python.getInstance().getModule("universal").callAttr("read_radio",readBridge,fresh.getAbsolutePath(),driverId,vendorName,modelName,true);
        }
        return Python.getInstance().getModule("write_verification").callAttr("verify_ble_pending",backupDirectory().getAbsolutePath(),fresh.getAbsolutePath(),key,false).toString();
    }
    private void showBlePowerCycle(){
        if(destroyed||isFinishing())return;
        new AlertDialog.Builder(this).setTitle("Power-cycle "+modelName)
            .setMessage("Bluetooth upload acknowledged. Turn the same radio OFF, leave the dongle attached, turn the radio ON and wait for it to start. Keep the same radio and adapter nearby. Verification is read-only; another upload is blocked until the result is checked.")
            .setNegativeButton("Verify later",null)
            .setPositiveButton("Verify radio",(d,w)->{writing=false;confirm();}).show();
    }
    private void showPowerCycle(){
        if(destroyed||isFinishing())return;
        new AlertDialog.Builder(this).setTitle(experimentalUpload?"Prepare radio for verification":"Power-cycle "+modelName)
            .setMessage(experimentalUpload&&!"iRadio_UV-98_nicFW880".equals(driverId)?"Upload complete. USB has been released. Follow your radio driver instructions to return to normal operation, and power-cycle if required. When ready, tap Verify radio for a fresh read-only clone.":"Upload complete. USB has been released.\n\n1. Turn the radio OFF.\n2. Leave the programming cable connected.\n3. Turn the radio back ON and wait for it to start.\n\nTap Verify radio only when it is back on. Verification reads the radio without writing anything.")
            .setNegativeButton("Verify later",null)
            .setPositiveButton("Verify radio",(d,w)->{writing=false;scan();if(!choices.isEmpty()){begin();}else{status.setText("Verification pending. Reconnect the cable with the radio OFF, turn it ON, then tap Read radio.");update();}})
            .show();
    }
    private void returnLatestCsv(){
        if(!returningCsv||busy||latest==null)return;
        try{
            File source=new File(latest,"memories.csv");
            if(!source.isFile()||!new File(latest,"original.img").isFile())throw new IOException("Read and back up a radio first");
            if(source.length()>5_000_000)throw new IOException("CSV too large");
            File shareDir=new File(getCacheDir(),"radio_csv/"+UUID.randomUUID());
            if(!shareDir.mkdirs())throw new IOException("Cannot prepare CSV");
            File dest=new File(shareDir,"radio-memories.csv");
            try(InputStream in=new FileInputStream(source);OutputStream out=new FileOutputStream(dest)){
                byte[] buffer=new byte[8192];for(int n;(n=in.read(buffer))>=0;)out.write(buffer,0,n);
            }
            Uri uri=FileProvider.getUriForFile(this,getPackageName()+".csv",dest);
            String actualId=driverId,actualVendor=vendorName,actualModel=modelName;
            if(genericRead&&new File(latest,"identity.json").isFile()){
                org.json.JSONObject identity=readIdentity(latest);
                actualId=identity.getString("id");actualVendor=identity.getString("vendor");actualModel=identity.getString("model");
                if(!acceptedIdentity(actualId,actualVendor,actualModel))throw new IOException("Backup driver does not match the selected radio family");
            }
            Intent data=new Intent().putExtra("radio_model",actualModel).putExtra("radio_vendor",actualVendor).putExtra("chirp_driver_id",actualId).putExtra("requested_chirp_driver_id",driverId).setDataAndType(uri,"text/csv").addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION);
            File followupFile=new File(latest,"followup_verification.json");
            if(followupFile.isFile()&&followupFile.length()<16384){
                try{data.putExtra("followup_verification",new org.json.JSONObject(new String(java.nio.file.Files.readAllBytes(followupFile.toPath()),java.nio.charset.StandardCharsets.UTF_8)).optString("state"));}catch(Exception ignored){}
            }
            data.setClipData(ClipData.newRawUri("Radio memories",uri));
            setResult(RESULT_OK,data);finish();
        }catch(Exception e){status.setText("Cannot return CSV: "+e.getMessage());}
    }
    private void finishRead(String text,boolean success){busy=false;status.setText(text);if(!success){progress.setProgress(0);retry.setText(activeClassic?"Refresh paired adapters":activeBle?"Scan Bluetooth again":"Retry read");retry.setVisibility(View.VISIBLE);if(text.startsWith("Read failed:")&&(activeBle||activeClassic)){status.append("\n\nCheck radio/adapter programming mode, serial configuration, proximity and competing apps. Select the device again before retrying; USB is available.");}else if(text.startsWith("Read failed:")){conflictSettings.setVisibility(View.VISIBLE);status.append("\n\nFirst, remove the radio from its charging dock. Turn it OFF, reconnect the programming cable, then turn it ON. Refresh USB devices and retry.\n\nPossible USB conflict: RepeaterBook or another app may be accessing the cable. Open the RepeaterBook notification and select Disconnect, then tap Retry read. If that does not work, force-stop the competing app in Android settings or reconnect the cable. This warning does not confirm USB ownership.");}}update();}
    public class SerialBridge {
        private final SerialTransport port; private boolean generic, driverUpload, uploadRequested, writesEnabled, reviewApproved, memoryWriteAttempted, uv17; private final ArrayDeque<String> authorizedUV17Frames=new ArrayDeque<>(); private byte[] driverImage; private NicfwWriteGate nicfwGate; private int nextDriverAddress;private String bleDeviceKey="";
        public boolean requiresSeparateVerification(){return !bleDeviceKey.isEmpty()&&uploadRequested;}
        public String verificationDeviceKey(){return bleDeviceKey;}
        public boolean hasAttemptedMemoryWrite(){return memoryWriteAttempted;}
        public boolean confirmWrite(String review) throws IOException {
            if(!port.supportsUpload()||!uploadRequested||destroyed||writesEnabled)throw new IOException("Review not authorized");
            CountDownLatch response=new CountDownLatch(1);
            AtomicBoolean approved=new AtomicBoolean(false), expired=new AtomicBoolean(false);
            java.util.concurrent.atomic.AtomicReference<AlertDialog> dialogRef=new java.util.concurrent.atomic.AtomicReference<>();
            runOnUiThread(()->{
                if(destroyed||expired.get()){response.countDown();return;}
                AlertDialog dialog=new AlertDialog.Builder(EngineActivity.this)
                    .setTitle(driverUpload||!uv17?"Review full-image upload":"Review channel block upload")
                    .setMessage(review+"\n\nFresh original image saved. "+("iRadio_UV-98_nicFW880".equals(driverId)?"Power-cycle the same radio now, before approving. Leave the cable attached; once upload begins, do not interrupt it.":requiresSeparateVerification()?"Keep the radio powered and nearby. Do not interrupt the Bluetooth upload.":"Keep the radio on battery power, cable attached, and do not interrupt the upload."))
                    .setNegativeButton("Cancel",(d,w)->response.countDown())
                    .setPositiveButton(driverUpload||!uv17?"Upload full image":"Upload reviewed blocks",(d,w)->{approved.set(true);response.countDown();})
                    .setOnCancelListener(d->response.countDown()).create();
                dialogRef.set(dialog);dialog.show();
            });
            try {
                reviewApproved=response.await(90,TimeUnit.SECONDS)&&approved.get()&&!destroyed;
                return reviewApproved;
            }catch(InterruptedException e){Thread.currentThread().interrupt();return false;}
            finally{
                expired.set(true);
                runOnUiThread(()->{AlertDialog dialog=dialogRef.get();if(dialog!=null&&dialog.isShowing())dialog.dismiss();});
            }
        }
        public void enableWrites(String raw) throws IOException {if(generic||uv17||!uploadRequested||!reviewApproved||destroyed||raw==null||!raw.matches("[0-9a-f]+")||(raw.length()!=0x1808*2&&raw.length()!=0x1948*2&&raw.length()!=0x1950*2))throw new IOException("UV-5R upload not authorized");driverImage=new byte[raw.length()/2];for(int i=0;i<driverImage.length;i++)driverImage[i]=(byte)Integer.parseInt(raw.substring(i*2,i*2+2),16);reviewApproved=false;writesEnabled=true;}
        public void enableUV17Write(String batch) throws IOException {
            if(!uv17||!uploadRequested||!reviewApproved||destroyed||batch==null||batch.length()>68500)throw new IOException("UV-17R upload not authorized");
            ArrayDeque<String> frames=new ArrayDeque<>();
            int previous=-1;
            for(String frame:batch.split(",",-1)){
                if(!frame.matches("57[0-9a-f]{4}40[0-9a-f]{128}"))throw new IOException("Invalid UV-17R frame");
                int address=Integer.parseInt(frame.substring(2,6),16);
                if(address%64!=0||address<=previous||address+64>32000)throw new IOException("UV-17R unauthorized block address");
                frames.addLast(frame);previous=address;
            }
            if(frames.isEmpty())throw new IOException("No reviewed UV-17R frames");
            authorizedUV17Frames.clear();authorizedUV17Frames.addAll(frames);reviewApproved=false;writesEnabled=true;
        }
        public void enableDriverUpload(String raw) throws IOException {
            if(!port.supportsUpload()||!driverUpload||ft65Upload||!reviewApproved||destroyed||!raw.matches("503331313833ffff[0-9a-f]{15872}"))throw new IOException("TD-H8 upload not authorized");
            driverImage=new byte[raw.length()/2];for(int i=0;i<driverImage.length;i++)driverImage[i]=(byte)Integer.parseInt(raw.substring(i*2,i*2+2),16);
            reviewApproved=false;nextDriverAddress=0;writesEnabled=true;
        }
        public void enableFT65Upload(String raw) throws IOException {
            if(!driverUpload||!ft65Upload||!reviewApproved||destroyed||raw==null||!raw.matches("[0-9a-f]{17056}"))throw new IOException("FT-65R upload not authorized");
            driverImage=new byte[raw.length()/2];for(int i=0;i<driverImage.length;i++)driverImage[i]=(byte)Integer.parseInt(raw.substring(i*2,i*2+2),16);
            reviewApproved=false;nextDriverAddress=16;writesEnabled=true;
        }
        public void enableNicfwUpload(String original,String staged)throws IOException{
            requireGeneric();
            if(!"iRadio_UV-98_nicFW880".equals(driverId)||!port.hasHardwareControlLines()||!driverUpload||!uploadRequested||!reviewApproved||destroyed||writesEnabled)
                throw new IOException("nicFW channel upload not authorized");
            nicfwGate=new NicfwWriteGate(original,staged);
            reviewApproved=false;writesEnabled=true;
        }
        public void enableExperimentalUpload()throws IOException{
            if("iRadio_UV-98_nicFW880".equals(driverId))throw new IOException("Use the reviewed nicFW channel upload");
            if(!port.hasHardwareControlLines()||!generic||!experimentalUpload||!driverUpload||!uploadRequested||!reviewApproved||destroyed||writesEnabled)throw new IOException("Experimental upload not authorized");
            reviewApproved=false;writesEnabled=true;
        }
        public void writeExperimentalHex(String hex,int timeout)throws IOException{
            requireGeneric();
            if("iRadio_UV-98_nicFW880".equals(driverId))throw new IOException("Unrestricted nicFW upload denied");
            if(!experimentalUpload||!uploadRequested||!writesEnabled||hex==null||hex.length()>2097152||hex.length()%2!=0)throw new IOException("Experimental upload frame not authorized");
            byte[] data=new byte[hex.length()/2];for(int i=0;i<data.length;i++)data[i]=(byte)Integer.parseInt(hex.substring(i*2,i*2+2),16);
            memoryWriteAttempted=true;port.write(data,Math.max(1,Math.min(timeout,30000)));tx+=data.length;
        }
        public void disableWrites(){writesEnabled=false;authorizedUV17Frames.clear();driverImage=null;nicfwGate=null;}
        private final ArrayDeque<Byte> queue=new ArrayDeque<>();
        private int tx=0,rx=0,emptyReads=0,pacedWrites;
        public String transportName(){return "HamSpot "+port.name();}
        public boolean hasHardwareControlLines(){return port.hasHardwareControlLines();}
        public String summary(){return port.name()+" TX "+tx+" B / RX "+rx+" B / short or timed-out reads "+emptyReads+"\nResponse: "+(rx>0?"Bytes received (not proof of valid handshake)":"No bytes received");}
        SerialBridge(SerialTransport p,boolean pace){port=p;pacedWrites=pace?64:0;}
        private void requireGeneric() throws IOException {if(!generic||(uploadRequested&&!driverUpload)||destroyed)throw new IOException("Generic driver transport not authorized");}
        public void configureSerial(int baud,int bits,double stop,String parity)throws IOException{
            requireGeneric();
            int p;switch(parity){case "N":p=UsbSerialPort.PARITY_NONE;break;case "E":p=UsbSerialPort.PARITY_EVEN;break;case "O":p=UsbSerialPort.PARITY_ODD;break;case "M":p=UsbSerialPort.PARITY_MARK;break;case "S":p=UsbSerialPort.PARITY_SPACE;break;default:throw new IOException("Unsupported parity");}
            int st=stop==1?UsbSerialPort.STOPBITS_1:stop==2?UsbSerialPort.STOPBITS_2:stop==1.5?UsbSerialPort.STOPBITS_1_5:-1;
            if(st<0||baud<=0||bits<5||bits>8)throw new IOException("Unsupported serial parameters");
            port.setParameters(baud,bits,st,p);
        }
        public void setDtr(boolean value)throws IOException{requireGeneric();try{port.setDTR(value);}catch(UnsupportedOperationException ex){if(value)throw new IOException("Cable does not support DTR",ex);}}
        public void setRts(boolean value)throws IOException{requireGeneric();try{port.setRTS(value);}catch(UnsupportedOperationException ex){if(value)throw new IOException("Cable does not support RTS",ex);}}
        public void resetOutput()throws IOException{requireGeneric();port.purgeHwBuffers(true,false);}
        public int availableBytes()throws IOException{requireGeneric();if(queue.isEmpty()){byte[] buffer=new byte[256];int n=port.read(buffer,1);if(n>0)rx+=n;for(int i=0;i<n;i++)queue.addLast(buffer[i]);}return queue.size();}
        public void writeDriverHex(String hex,int timeout)throws IOException{
            requireGeneric();
            if(hex.length()>131072||hex.length()%2!=0)throw new IOException("Invalid driver frame");
            byte[] b=new byte[hex.length()/2];for(int i=0;i<b.length;i++)b[i]=(byte)Integer.parseInt(hex.substring(i*2,i*2+2),16);
            if("iRadio_UV-98_nicFW880".equals(driverId)){
                boolean read=NicfwWriteGate.isReadFrame(b)||hex.equals("aa70002c010000");
                if(!read){
                    if(!writesEnabled||nicfwGate==null||!uploadRequested)throw new IOException("nicFW unauthorized write frame");
                    nicfwGate.authorize(b);memoryWriteAttempted=true;
                }else if(writesEnabled)throw new IOException("nicFW read/handshake not permitted during approved upload");
            }else if(driverUpload&&ft65Upload){
                int address=b.length>=4?((b[1]&255)<<8)|(b[2]&255):-1;
                boolean read=b.length==4&&b[0]==0x52&&b[3]==16&&address%16==0&&address>=0&&address<0x2150;
                boolean hello=hex.equals("50524f4752414d")||hex.equals("02");
                boolean end=hex.equals("454e44")&&(!writesEnabled||nextDriverAddress==16||nextDriverAddress==0x2150);
                boolean block=writesEnabled&&driverImage!=null&&b.length==22&&b[0]==0x57&&b[3]==16&&address==nextDriverAddress&&address>=16&&address<0x2150;
                if(block){
                    int sum=(b[1]&255)+(b[2]&255)+(b[3]&255);
                    for(int i=0;i<16;i++){if(b[i+4]!=driverImage[address+i])throw new IOException("FT-65R block differs from approved image");sum+=b[i+4]&255;}
                    if((sum&255)!=(b[20]&255)||b[21]!=6)throw new IOException("FT-65R invalid checksum or terminator");
                    memoryWriteAttempted=true;nextDriverAddress+=16;
                }
                if(!read&&!hello&&!block&&!end)throw new IOException("FT-65R unauthorized frame");
            }else if(driverUpload&&!experimentalUpload){
                int address=b.length>=4?((b[1]&255)<<8)|(b[2]&255):-1;
                boolean read=b.length==4&&b[0]==0x52&&b[3]==32&&address%32==0&&address<0x2000;
                boolean hello=hex.equals("50564f4a481c14")||hex.equals("02")||hex.equals("06")||hex.equals("50564f4a483c14");
                boolean block=writesEnabled&&driverImage!=null&&b.length==37&&b[0]==0x57&&b[3]==32&&address==nextDriverAddress&&address<0x1f00;
                if(block){int sum=0;for(int i=0;i<32;i++){if(b[i+4]!=driverImage[address+8+i])throw new IOException("TD-H8 block differs from approved image");sum+=b[i+4]&255;}if((sum&255)!=(b[36]&255))throw new IOException("TD-H8 invalid checksum");memoryWriteAttempted=true;nextDriverAddress+=32;}
                boolean end=writesEnabled&&nextDriverAddress==0x1f00&&hex.equals("45");
                if(!read&&!hello&&!block&&!end)throw new IOException("TD-H8 unauthorized frame");
            }
            port.write(b,Math.max(1,Math.min(timeout,30000)));tx+=b.length;
        }
        public void writeHex(String hex)throws IOException{
            if(destroyed)throw new IOException("Read canceled");
            byte[] b=new byte[hex.length()/2];for(int i=0;i<b.length;i++)b[i]=(byte)Integer.parseInt(hex.substring(i*2,i*2+2),16);
            // Independent serial gate: upload frames require confirmed, validated write mode.
            if(generic)throw new IOException("Use driver-controlled read transport");
            if(uv17){
                int address=b.length==4?((b[1]&255)<<8)|(b[2]&255):-1;
                boolean block=b.length==4&&b[0]==0x52&&b[3]==0x40&&address%64==0&&
                    ((address>=0&&address<0x8040)||address==0x9000||(address>=0xA000&&address<0xA2C0)||address==0xD000);
                boolean magic=hex.equals("50524f4752414d42464e4f524d414c55")||hex.equals("46")||hex.equals("4d")||
                    hex.equals("53454e4421050d010101041108050d0d01110f091209100400");
                boolean approvedBlock=writesEnabled&&hex.equals(authorizedUV17Frames.peekFirst()); if(!block&&!magic&&!approvedBlock)throw new IOException("UV-17R: unauthorized serial frame");if(approvedBlock){memoryWriteAttempted=true;authorizedUV17Frames.removeFirst();}
            }else {
                boolean block=writesEnabled&&driverImage!=null&&b.length==20&&b[0]==0x58&&b[3]==16;
                if(block){
                    int address=((b[1]&255)<<8)|(b[2]&255);
                    int offset=address<0x1800?address+8:(address>=0x1ec0&&address<0x2000?0x1808+address-0x1ec0:-1);
                    if(address%16!=0||offset<0||offset+16>driverImage.length)throw new IOException("UV-5R unauthorized block address");
                    for(int i=0;i<16;i++)if(b[i+4]!=driverImage[offset+i])throw new IOException("UV-5R write differs from reviewed image");
                }
                if(b.length!=1&&(b.length!=4||b[0]!=0x53)&&!block)throw new IOException("Unauthorized serial frame");
            }
            // Relax only startup USB write pacing; preserve CHIRP protocol
            // timing. Reference: PocketCHIRP GPL engine, b0c751ebe313.
            if(pacedWrites>0){pacedWrites--;SystemClock.sleep(50);}
            if(b.length==20&&b[0]==0x58)memoryWriteAttempted=true;port.write(b,2000);tx+=b.length;
        }
        public void resetInput() throws IOException {
            if(destroyed)throw new IOException("Transfer canceled");
            queue.clear();
            try {port.purgeHwBuffers(false,true);}
            catch(UnsupportedOperationException e){
                if(!"iRadio_UV-98_nicFW880".equals(driverId))throw e;
                // CH340 does not implement hardware receive purge. Drain a bounded
                // amount of stale data before the nicFW handshake; never write.
                byte[] stale=new byte[256];
                for(int i=0;i<8;i++){
                    if(destroyed)throw new IOException("Transfer canceled");
                    if(port.read(stale,20)<=0)return;
                }
                throw new IOException("nicFW serial input did not become idle; power-cycle radio and retry");
            }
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
                int received=port.read(buffer,(int)Math.min(remaining,250));if(received>0)rx+=received;for(int j=0;j<received;j++)queue.addLast(buffer[j]);
            }
            if(n<count)emptyReads++;
            return out.toString();
        }
        public void report(int current,int max,String message){if(current>0)pacedWrites=0;runOnUiThread(()->{progress.setProgress(max<=0?0:Math.min(100,current*100/max));status.setText(message+" - "+current+" / "+max);});}
    }
    private void export(String name,String mime,int code){if(latest==null)return;Intent i=new Intent(Intent.ACTION_CREATE_DOCUMENT).setType(mime).addCategory(Intent.CATEGORY_OPENABLE).putExtra(Intent.EXTRA_TITLE,(modelName.replaceAll("[^A-Za-z0-9_-]","-")+"-")+name);startActivityForResult(i,code);}
    @Override protected void onActivityResult(int code,int result,Intent data){super.onActivityResult(code,result,data);if(code==83){playFlow=false;playAvailable=false;refreshPlayUpdate();if(result==RESULT_OK)checkPlayUpdate();return;}if(result!=RESULT_OK||data==null||latest==null)return;try(InputStream in=new FileInputStream(new File(latest,code==21?"memories.csv":"original.img"));OutputStream out=getContentResolver().openOutputStream(data.getData())){if(out==null)throw new IOException("Cannot open destination");byte[] b=new byte[8192];for(int n;(n=in.read(b))>=0;)out.write(b,0,n);status.setText("File exported.");}catch(Exception e){status.setText("Export failed: "+e.getMessage());}}
    @Override public void onBackPressed(){if(busy){Toast.makeText(this,"Wait for the radio transfer to finish.",Toast.LENGTH_SHORT).show();return;}super.onBackPressed();}
    @Override protected void onStop(){super.onStop();if(bleCallback!=null){stopBleScan();if(!busy&&isBle())connectionState.setText("Bluetooth scan paused. Scan again when ready.");}}
    @Override protected void onDestroy(){destroyed=true;if(playUpdates!=null)playUpdates.unregisterListener(playListener);stopBleScan();if(receiverRegistered)unregisterReceiver(receiver);executor.shutdownNow();super.onDestroy();}
}
