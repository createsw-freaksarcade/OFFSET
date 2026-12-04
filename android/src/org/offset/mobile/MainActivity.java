package org.offset.mobile;

import android.app.*;
import android.os.*;
import android.content.*;
import android.media.MediaPlayer;
import android.view.*;
import android.graphics.*;
import org.json.*;
import java.util.*;
import java.io.*;

public class MainActivity extends Activity {
    Game game;
    public void onCreate(Bundle b) { super.onCreate(b); getWindow().addFlags(128); getWindow().getDecorView().setSystemUiVisibility(5894); game=new Game(); setContentView(game); }
    protected void onPause(){super.onPause();game.pause();}
    protected void onDestroy(){game.close();super.onDestroy();}
    public void onBackPressed(){game.menu();}
    class Note { int lane,time,end,state; Note(int l,int t,int e){lane=l;time=t;end=e;} }
    class Game extends View {
        Paint p=new Paint(3); JSONArray songs; ArrayList<Note> notes=new ArrayList<>();
        HashMap<Integer,Integer> fingers=new HashMap<>(); int[] held=new int[4];
        MediaPlayer music; int song=0,diff=0,mode=0,combo=0,maxCombo=0,points=0,judged=0,miss=0;
        float w,h,left,field,lane,hit; long start,pausedAt; int finishTime; long resumeGrace; int offset=0; String status="",error="",judgement=""; long judgeAt;
        final int[] colors={0xff51d7ed,0xffa99aff,0xffa99aff,0xff51d7ed};
        Game(){super(MainActivity.this);setKeepScreenOn(true);offset=getPreferences(0).getInt("offset",0);try{songs=new JSONArray(read("songs/catalog.json"));}catch(Exception e){error=e.toString();songs=new JSONArray();}}
        String read(String path)throws Exception{try(InputStream in=getAssets().open(path);ByteArrayOutputStream out=new ByteArrayOutputStream()){byte[] b=new byte[8192];int n;while((n=in.read(b))!=-1)out.write(b,0,n);return out.toString("UTF-8");}}
        JSONObject entry()throws Exception{return songs.getJSONObject(song);}
        int count(){try{return entry().getJSONArray("charts").length();}catch(Exception e){return 0;}}
        String label(){try{return entry().optJSONArray("labels").optString(diff,"CHART "+(diff+1));}catch(Exception e){return "CHART "+(diff+1);}}
        void text(String s,float x,float y,float size,int color){p.setColor(color);p.setTextSize(size);p.setTypeface(Typeface.create("sans-serif",Typeface.BOLD));canvas.drawText(s,x,y,p);}
        Canvas canvas;
        void rect(float x,float y,float rw,float rh,int color){p.setColor(color);canvas.drawRect(x,y,x+rw,y+rh,p);}
        String fit(String s,float max,float size){p.setTextSize(size);return p.measureText(s)<=max?s:android.text.TextUtils.ellipsize(s,new android.text.TextPaint(p),max,android.text.TextUtils.TruncateAt.END).toString();}
        protected void onSizeChanged(int a,int b,int c,int d){w=a;h=b;field=Math.min(w*.94f,h*.85f);left=(w-field)/2;lane=field/4;hit=h*.78f;if(mode==1)pause();}
        protected void onDraw(Canvas c){canvas=c;c.drawColor(0xff10131f);float u=Math.min(w,h)/24;
            text("OFFSET",w*.05f,h*.09f,u*1.35f,0xfff5f6ff);
            if(mode==0){text("MOBILE  /  4 KEY",w*.05f,h*.14f,u*.55f,0xff51d7ed);if(songs.length()>0)try{
                text(fit(entry().getString("title"),w*.88f,u),w*.06f,h*.32f,u,Color.WHITE);
                text(fit(entry().optString("artist"),w*.88f,u*.65f),w*.06f,h*.39f,u*.65f,0xffa9b0ca);
                text("‹  SONG "+(song+1)+" / "+songs.length()+"  ›",w*.12f,h*.51f,u*.7f,Color.WHITE);
                text("‹  "+label()+"  ›",w*.12f,h*.64f,u*.7f,0xffa99aff);
                rect(w*.1f,h*.69f,w*.8f,h*.12f,0xff33466e);text("PLAY",w*.42f,h*.77f,u,Color.WHITE);
                text("Timing: "+offset+" ms   − / +",w*.1f,h*.9f,u*.65f,0xffa9b0ca);
            }catch(Exception e){error=e.toString();}if(!error.isEmpty())text(fit(error,w*.9f,u*.5f),w*.05f,h*.97f,u*.5f,0xffff819b);return;}
            if(mode==3){text("RESULT",w*.1f,h*.25f,u,0xff51d7ed);text("Score  "+points,w*.1f,h*.39f,u,Color.WHITE);text("Max combo  "+maxCombo,w*.1f,h*.5f,u*.8f,Color.WHITE);text("Miss  "+miss,w*.1f,h*.6f,u*.8f,Color.WHITE);text("Tap to return",w*.1f,h*.8f,u*.7f,0xffa99aff);return;}
            float now=time();if(mode==1)update(now);if(mode==3){invalidate();return;}
            for(int i=0;i<4;i++){rect(left+i*lane, h*.15f,lane-2,hit-h*.15f,held[i]>0?0xff293b59:0xff171e30);rect(left+i*lane,hit,lane-2,h-hit,held[i]>0?colors[i]:0xff273148);text(""+(i+1),left+i*lane+lane*.4f,h*.92f,u*.7f,Color.WHITE);}
            float speed=(hit-h*.15f)/2200;
            for(Note n:notes){if(n.state==2||n.state==3)continue;float y=hit-(n.time-now)*speed;if(y <h*.15f-30)continue;if(n.end>n.time){float tail=hit-(n.end-now)*speed;rect(left+n.lane*lane+lane*.3f,Math.max(h*.15f,tail),lane*.4f,Math.max(0,Math.min(hit,y)-Math.max(h*.15f,tail)),colors[n.lane]);}if(n.state==0&&y<hit+50)rect(left+n.lane*lane+4,y-7,lane-10,14,colors[n.lane]);}
            rect(left,hit-2,field,4,Color.WHITE);text(""+combo,left, h*.13f,u*.8f,Color.WHITE);text("Ⅱ",w*.9f,h*.09f,u,Color.WHITE);
            if(SystemClock.uptimeMillis()-judgeAt<650)text(judgement,left+field*.25f,h*.38f,u*.8f,Color.WHITE);
            if(mode==2){rect(0,h*.4f,w,h*.2f,0xdd10131f);text("PAUSED · TAP TO RESUME",w*.08f,h*.51f,u*.65f,Color.WHITE);}if(mode==1)postInvalidateOnAnimation();
        }
        float time(){if(music==null)return 0;return music.getCurrentPosition()+offset;}
        void update(float now){for(Note n:notes){if(n.state==0&&now>n.time+180){n.state=3;result("MISS",0);}else if(n.state==1&&now>n.end+180){n.state=3;result("MISS",0);}}if(!notes.isEmpty()&&now>finishTime+600 || (music!=null && !music.isPlaying() && now>=finishTime-200)){mode=3;close();getPreferences(0).edit().putInt("best-"+song+"-"+diff,Math.max(points,getPreferences(0).getInt("best-"+song+"-"+diff,0))).apply();}}
        void result(String s,int value){judgement=s;judgeAt=SystemClock.uptimeMillis();points+=value;judged++;if(value==0){combo=0;miss++;}else{combo++;maxCombo=Math.max(combo,maxCombo);} }
        void judge(float delta){float d=Math.abs(delta);result(d<=12?"X PERFECT":d<=45?(delta>0?"+ PERFECT":"- PERFECT"):d<=85?"GREAT":d<=125?"GOOD":"BAD",d<=45?100:d<=85?70:d<=125?30:10);}
        void down(int l){held[l]++;if(held[l]>1)return;float now=time();for(Note active:notes)if(active.lane==l&&active.state==1)return;Note best=null;for(Note n:notes)if(n.lane==l&&n.state==0&&Math.abs(n.time-now)<=180){best=n;break;}if(best!=null){judge(now-best.time);best.state=best.end>best.time?1:2;}}
        void up(int l){held[l]=Math.max(0,held[l]-1);if(held[l]>0)return;for(Note n:notes)if(n.lane==l&&n.state==1){if(Math.abs(time()-n.end)>180){n.state=3;result("MISS",0);}else{n.state=2;judge(time()-n.end);}}}
        void clear(){fingers.clear();Arrays.fill(held,0);}
        void pause(){if(mode==1){pausedAt=SystemClock.uptimeMillis();if(music!=null)music.pause();mode=2;clear();invalidate();}}
        void resume(){start+=SystemClock.uptimeMillis()-pausedAt;mode=1;if(music!=null)music.start();invalidate();}
        void close(){if(music!=null){music.release();music=null;}}
        void menu(){close();mode=0;clear();invalidate();}
        void play(){close();try{JSONObject e=entry();String base="songs/"+e.getString("id")+"/";JSONArray chart=new JSONArray(read(base+e.getJSONArray("charts").getString(diff)));notes.clear();for(int i=0;i<chart.length();i++){JSONArray n=chart.getJSONArray(i);notes.add(new Note(n.getInt(0),n.getInt(1),n.getInt(2)));}notes.sort((a,b)->Integer.compare(a.time,b.time));finishTime=0;for(Note n:notes)finishTime=Math.max(finishTime,Math.max(n.time,n.end));if(notes.isEmpty())throw new IOException("Empty chart");
                android.content.res.AssetFileDescriptor afd=getAssets().openFd(base+e.getJSONArray("audio").getString(diff));music=new MediaPlayer();music.setDataSource(afd.getFileDescriptor(),afd.getStartOffset(),afd.getLength());afd.close();music.prepare();music.setOnCompletionListener(mp->{if(mode==1){for(Note n:notes)if(n.state<2){n.state=3;result("MISS",0);}mode=3;getPreferences(0).edit().putInt("best-"+song+"-"+diff,Math.max(points,getPreferences(0).getInt("best-"+song+"-"+diff,0))).apply();invalidate();}});combo=maxCombo=points=judged=miss=0;clear();mode=1;music.start();start=SystemClock.uptimeMillis();error="";invalidate();
            }catch(Exception e){error=e.toString();menu();}}
        public boolean onTouchEvent(android.view.MotionEvent e){int a=e.getActionMasked(),idx=e.getActionIndex();float x=e.getX(idx),y=e.getY(idx);
            if(a==MotionEvent.ACTION_CANCEL){if(mode==1)pause();clear();return true;}
            if(mode==0&&a==MotionEvent.ACTION_DOWN){if(y>h*.69f&&y<h*.82f)play();else if(y>h*.43f&&y<h*.55f&&songs.length()>0){song=(song+(x<w/2?-1:1)+songs.length())%songs.length();diff=0;}else if(y>h*.56f&&y<h*.68f&&count()>0)diff=(diff+(x<w/2?-1:1)+count())%count();else if(y>h*.83f){offset=Math.max(-300,Math.min(300,offset+(x<w/2?-5:5)));getPreferences(0).edit().putInt("offset",offset).apply();}invalidate();return true;}
            if(mode==3&&a==0){menu();return true;}if(mode==2&&a==0){resume();return true;}if(mode!=1)return true;
            if(a==MotionEvent.ACTION_DOWN||a==MotionEvent.ACTION_POINTER_DOWN){if(y<h*.15f&&x>w*.8f){pause();return true;}if(x>=left&&x<left+field&&y>h*.15f){int l=(int)((x-left)/lane);fingers.put(e.getPointerId(idx),l);down(l);}}
            else if(a==MotionEvent.ACTION_UP||a==MotionEvent.ACTION_POINTER_UP){Integer l=fingers.remove(e.getPointerId(idx));if(l!=null)up(l);}invalidate();return true;
        }
    }
}
