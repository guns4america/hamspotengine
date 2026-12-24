// SPDX-License-Identifier: GPL-3.0-or-later
package com.guns4america.hamspot.engine;

import android.app.Activity;
import android.os.Bundle;
import android.content.Intent;
import android.net.Uri;
import android.graphics.Color;
import android.graphics.drawable.GradientDrawable;
import android.view.View;
import android.widget.*;
import com.chaquo.python.Python;
import com.chaquo.python.android.AndroidPlatform;
import java.io.*;
import java.util.*;
import java.util.concurrent.*;
import org.json.*;

public final class PrepareActivity extends Activity {
    public static final String ACTION="com.guns4america.hamspot.engine.PREPARE";
    private final ExecutorService worker=Executors.newSingleThreadExecutor();
    private TextView status,details;
    private Button prepare,next,previous,done;
    private JSONObject review;
    private String vendor,model,id;
    private File base;
    private Uri csv;
    private int page;
    private volatile boolean destroyed;
    private int dp(int n){return Math.round(n*getResources().getDisplayMetrics().density);}
    private GradientDrawable bg(int color){GradientDrawable d=new GradientDrawable();d.setColor(color);d.setCornerRadius(dp(14));return d;}
    private TextView text(String value,int size){TextView t=new TextView(this);t.setText(value);t.setTextSize(size);t.setTextColor(0xffdceef7);t.setPadding(dp(12),dp(12),dp(12),dp(12));return t;}
    private void add(LinearLayout l,View v){LinearLayout.LayoutParams p=new LinearLayout.LayoutParams(-1,-2);p.bottomMargin=dp(10);l.addView(v,p);}
    private Button button(String label,Runnable run,boolean primary){Button b=new Button(this);b.setAllCaps(false);b.setText(label);b.setTextColor(primary?0xff082332:0xffdceef7);b.setBackground(bg(primary?0xff36b9e9:0xff203747));b.setMinHeight(dp(48));b.setOnClickListener(v->run.run());return b;}
    @Override public void onCreate(Bundle state){
        super.onCreate(state);
        ScrollView scroll=new ScrollView(this); scroll.setFillViewport(true);scroll.setBackgroundColor(0xff0d1926);
        LinearLayout content=new LinearLayout(this);content.setOrientation(LinearLayout.VERTICAL);content.setPadding(dp(16),dp(16),dp(16),dp(16));scroll.addView(content);setContentView(scroll);
        scroll.setOnApplyWindowInsetsListener((v,i)->{if(android.os.Build.VERSION.SDK_INT>=30){android.graphics.Insets b=i.getInsets(android.view.WindowInsets.Type.systemBars());v.setPadding(b.left,b.top,b.right,b.bottom);}return i;});scroll.requestApplyInsets();
        TextView title=text("Prepare radio changes",24);title.setTextColor(0xff36b9e9);add(content,title);
        vendor=getIntent().getStringExtra("radio_vendor");model=getIntent().getStringExtra("radio_model");id=getIntent().getStringExtra("chirp_driver_id");
        if(id==null)id="";
        csv=getIntent().getData();
        add(content,text(vendor+" "+model,20));
        add(content,text("Offline validation only. The engine applies the listed edits to a copy of the last original radio image. No cable is needed. No radio upload is possible on this page.",15));
        status=text("",16);status.setBackground(bg(0xff203747));add(content,status);
        prepare=button("Validate and prepare image",this::runPreparation,true);add(content,prepare);
        details=text("",15);add(content,details);
        previous=button("Previous changes",()->{page--;showPage();},false);add(content,previous);
        next=button("Next changes",()->{page++;showPage();},false);add(content,next);
        done=button("Return to HamSpot",()->{if(review!=null)setResult(RESULT_OK,new Intent().putExtra("prepared_count",review.optInt("changed")).putExtra("warning_count",review.optJSONArray("warnings").length()));finish();},false);add(content,done);
        previous.setVisibility(View.GONE);next.setVisibility(View.GONE);
        try{
            if(!ACTION.equals(getIntent().getAction())||!"text/csv".equals(getIntent().getType())||vendor==null||model==null||
                csv==null||!"content".equals(csv.getScheme())||
                !(getPackageName().endsWith(".preview")?"com.guns4america.hamspot.preview.files":"com.guns4america.hamspot.files").equals(csv.getAuthority()))
                throw new IOException("Invalid HamSpot preparation request");
            File root;
            if(id.isEmpty()){
                if(!"Baofeng".equals(vendor)||!("UV-5R".equals(model)||"UV-17R".equals(model)))throw new IOException("Unknown radio selection");
                root=new File(getNoBackupFilesDir(),"UV-17R".equals(model)?"reads_uv17r":"reads");
            }else{
                String key=android.util.Base64.encodeToString((id+"\n"+vendor+"\n"+model).getBytes(java.nio.charset.StandardCharsets.UTF_8),android.util.Base64.URL_SAFE|android.util.Base64.NO_WRAP|android.util.Base64.NO_PADDING);
                root=new File(getNoBackupFilesDir(),"driver_reads/"+key);
            }
            File[] folders=root.listFiles(f->f.isDirectory()&&new File(f,"original.img").isFile()&&new File(f,"memories.csv").isFile());
            if(folders==null||folders.length==0)throw new IOException("No verified original image for this radio. Read and back up the radio first.");
            Arrays.sort(folders,Comparator.comparingLong(File::lastModified).reversed());
            base=new File(folders[0],"original.img");
            status.setText("Original backup: "+java.text.DateFormat.getDateTimeInstance().format(new Date(base.lastModified()))+"\nThis image will not be modified. Review all changes before any future upload.");
        }catch(Exception e){status.setText(e.getMessage());prepare.setEnabled(false);}
    }
    private void runPreparation(){
        if(base==null)return;
        prepare.setEnabled(false);done.setEnabled(false);status.setText("Validating the project against the original image...");
        worker.execute(()->{
            try{
                String project;
                try(InputStream in=getContentResolver().openInputStream(csv);ByteArrayOutputStream out=new ByteArrayOutputStream()){
                    if(in==null)throw new IOException("Missing memory project");
                    byte[] buffer=new byte[8192];for(int n;(n=in.read(buffer))>=0;){if(out.size()+n>5_000_000)throw new IOException("CSV too large");out.write(buffer,0,n);}
                    project=out.toString("UTF-8");
                }
                if(!Python.isStarted())Python.start(new AndroidPlatform(this));
                File output=new File(getNoBackupFilesDir(),"preparations/"+UUID.randomUUID());
                JSONObject result=new JSONObject(Python.getInstance().getModule("prepare").callAttr("prepare_image",base.getAbsolutePath(),output.getAbsolutePath(),project,id,vendor,model,getIntent().getStringExtra("delete_slots")==null?"":getIntent().getStringExtra("delete_slots")).toString());
                runOnUiThread(()->{if(destroyed)return;review=result;done.setEnabled(true);status.setText("Preparation complete: "+result.optInt("changed")+" changed memories, "+result.optInt("preserved")+" preserved slots.\nPrepared copy saved. No data sent to the radio.");page=0;showPage();});
            }catch(Throwable e){runOnUiThread(()->{if(destroyed)return;status.setText("Preparation blocked: "+e.getMessage()+"\nOriginal image preserved. Nothing was uploaded.");done.setEnabled(true);prepare.setEnabled(true);});}
        });
    }
    private void showPage(){
        JSONArray changes=review.optJSONArray("changes"),warnings=review.optJSONArray("warnings");
        int max=Math.max(1,(changes.length()+19)/20);
        page=Math.max(0,Math.min(page,max-1));
        StringBuilder s=new StringBuilder();
        if(page==0){for(int i=0;i<Math.min(50,warnings.length());i++)s.append("Warning: ").append(warnings.optString(i)).append("\n");if(warnings.length()>50)s.append("Additional warnings retained in review record.\n");}
        if(changes.length()==0)s.append("No memory changes detected.");
        for(int i=page*20;i<Math.min(changes.length(),(page+1)*20);i++){
            JSONObject item=changes.optJSONObject(i);s.append("\nMemory ").append(item.optInt("memory")).append("\n");
            JSONObject fields=item.optJSONObject("fields");
            Iterator<String> keys=fields.keys();
            while(keys.hasNext()){String key=keys.next();JSONArray values=fields.optJSONArray(key);s.append(key).append(": ").append(values.optString(0)).append(" -> ").append(values.optString(1)).append("\n");}
        }
        if(max>1)s.append("\nPage ").append(page+1).append(" of ").append(max);
        details.setText(s.toString());previous.setVisibility(page>0?View.VISIBLE:View.GONE);next.setVisibility(page+1<max?View.VISIBLE:View.GONE);
    }
    @Override protected void onDestroy(){destroyed=true;worker.shutdownNow();super.onDestroy();}
}