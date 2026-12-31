package br.app.safelocal;

import android.app.Activity;
import android.os.Bundle;
import android.graphics.*;
import android.view.*;
import android.widget.*;
import android.text.InputType;
import java.io.*;
import java.net.*;
import java.security.*;
import java.security.cert.CertificateFactory;
import java.security.cert.X509Certificate;
import java.util.ArrayList;
import java.util.concurrent.atomic.AtomicBoolean;
import javax.net.ssl.*;

public final class Monitor extends Activity {
    private LinearLayout root, cards;
    private TextView state, code;
    private EditText addr;
    private Button button;
    private volatile Socket socket;
    private volatile int id;
    private int focus=-1;
    private final ArrayList<ImageView> images=new ArrayList<>();
    private final ArrayList<TextView> labels=new ArrayList<>();
    private int dp(int n){return Math.round(n*getResources().getDisplayMetrics().density);}
    private TextView text(LinearLayout box,String s,int size,int color){
        TextView t=new TextView(this);
        t.setText(s);t.setTextSize(size);t.setTextColor(color);
        t.setPadding(0,dp(7),0,dp(7));box.addView(t);return t;
    }
    @Override public void onCreate(Bundle b){
        super.onCreate(b);
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_SECURE);
        root=new LinearLayout(this);root.setOrientation(LinearLayout.VERTICAL);
        root.setBackgroundColor(0xff0b111b);root.setFitsSystemWindows(true);
        setContentView(root);
        LinearLayout box=new LinearLayout(this);
        box.setPadding(dp(18),dp(14),dp(18),dp(12));box.setOrientation(LinearLayout.VERTICAL);
        root.addView(box,-1,-1);
        text(box,"SAFECAM   /   Ao vivo",22,0xff53e6bd);
        state=text(box,"No computador, abra Celular e inicie uma sessão na mesma rede.",15,0xffcedceb);
        addr=new EditText(this);addr.setHint("IP do computador");addr.setSingleLine(true);
        addr.setInputType(InputType.TYPE_CLASS_PHONE);
        addr.setText(getPreferences(0).getString("pc",""));box.addView(addr);
        button=new Button(this);button.setText("Conectar");button.setTextColor(0xff092025);
        button.setBackgroundColor(0xff53e6bd);box.addView(button,-1,dp(46));
        code=text(box,"",25,0xff53e6bd);code.setVisibility(View.GONE);
        ScrollView scroll=new ScrollView(this);box.addView(scroll,new LinearLayout.LayoutParams(-1,0,1));
        cards=new LinearLayout(this);cards.setOrientation(LinearLayout.VERTICAL);scroll.addView(cards);
        button.setOnClickListener(v->{
            if(socket!=null){disconnect("Sessão encerrada.");return;}
            String ip=addr.getText().toString().trim();
            if(!ip.matches("(10|192\\.168|172\\.(1[6-9]|2[0-9]|3[01]))(\\.[0-9]{1,3}){2,3}")||ip.split("\\.").length!=4){
                state.setText("Digite o IPv4 da rede local.");return;
            }
            Socket raw=new Socket();socket=raw;
            int session=++id;
            addr.setVisibility(View.GONE);button.setText("Desconectar");state.setText("Conectando…");
            new Thread(()->connect(ip,raw,session)).start();
        });
    }
    private void disconnect(String msg){
        id++; Socket old=socket;socket=null;
        if(old!=null)new Thread(()->{try{old.close();}catch(IOException ignored){}}).start();
        cards.removeAllViews();images.clear();labels.clear();focus=-1;
        code.setVisibility(View.GONE);addr.setVisibility(View.VISIBLE);
        state.setText(msg);button.setText("Conectar");
    }
    @Override protected void onStop(){super.onStop();if(socket!=null)disconnect("Sessão interrompida. Conecte novamente.");}
    private static byte[] read(DataInputStream in,int max)throws IOException{
        int n=in.readInt();if(n<0||n>max)throw new IOException();
        byte[] data=new byte[n];in.readFully(data);return data;
    }
    private void connect(String ip,Socket raw,int session){
        try{
            InetAddress host=InetAddress.getByName(ip);
            if(!host.isSiteLocalAddress())throw new IOException();
            raw.connect(new InetSocketAddress(host,48765),7000);raw.setSoTimeout(8000);
            byte[] der=read(new DataInputStream(raw.getInputStream()),4096);
            X509Certificate cert=(X509Certificate)CertificateFactory.getInstance("X.509").generateCertificate(new ByteArrayInputStream(der));
            cert.checkValidity();cert.verify(cert.getPublicKey());
            KeyStore store=KeyStore.getInstance(KeyStore.getDefaultType());store.load(null,null);store.setCertificateEntry("pc",cert);
            TrustManagerFactory tm=TrustManagerFactory.getInstance(TrustManagerFactory.getDefaultAlgorithm());tm.init(store);
            SSLContext ctx=SSLContext.getInstance("TLS");ctx.init(null,tm.getTrustManagers(),null);
            try(SSLSocket tls=(SSLSocket)ctx.getSocketFactory().createSocket(raw,ip,48765,true)){
                tls.startHandshake();
                if(!cert.equals(tls.getSession().getPeerCertificates()[0]))throw new IOException();
                byte[] nonce=new byte[32];new SecureRandom().nextBytes(nonce);
                tls.getOutputStream().write(nonce);tls.getOutputStream().flush();
                MessageDigest h=MessageDigest.getInstance("SHA-256");h.update(der);byte[] hash=h.digest(nonce);
                StringBuilder pin=new StringBuilder();
                for(int i=0;i<6;i++)pin.append(String.format("%02X",hash[i]));
                runOnUiThread(()->{if(session==id){code.setText(pin.toString());code.setVisibility(View.VISIBLE);state.setText("Autorize no PC apenas se os códigos forem iguais.");}});
                tls.setSoTimeout(100000);
                DataInputStream in=new DataInputStream(new BufferedInputStream(tls.getInputStream()));
                AtomicBoolean drawing=new AtomicBoolean();
                while(session==id){
                    int count=in.readInt();if(count<1||count>32)throw new IOException();
                    tls.setSoTimeout(10000);
                    String[] names=new String[count];Bitmap[] frames=new Bitmap[count];
                    for(int i=0;i<count;i++){
                        names[i]=new String(read(in,512),"UTF-8");
                        byte[] jpg=read(in,1048576);
                        if(jpg.length>0){
                            BitmapFactory.Options o=new BitmapFactory.Options();o.inJustDecodeBounds=true;
                            BitmapFactory.decodeByteArray(jpg,0,jpg.length,o);
                            if(o.outWidth>640||o.outHeight>640)throw new IOException();
                            frames[i]=BitmapFactory.decodeByteArray(jpg,0,jpg.length);
                        }
                    }
                    if(!drawing.getAndSet(true))runOnUiThread(()->{
                        if(session==id){
                            if(images.isEmpty())getPreferences(0).edit().putString("pc",ip).apply();
                            render(names,frames);
                        }
                        drawing.set(false);
                    });
                }
            }
        }catch(Exception e){runOnUiThread(()->{if(id==session)disconnect("Sem conexão. Confira o IP e reinicie a sessão no PC.");});}
        finally{try{raw.close();}catch(IOException ignored){}}
    }
    private void render(String[] names,Bitmap[] frames){
        code.setVisibility(View.GONE);
        state.setText("Toque na imagem para alternar entre uma câmera e todas.");
        for(int i=0;i<names.length;i++){
            if(i>=images.size()){
                final int index=i;
                labels.add(text(cards,names[i],16,0xffe7eff7));
                ImageView img=new ImageView(this);img.setBackgroundColor(0xff172637);
                img.setScaleType(ImageView.ScaleType.FIT_CENTER);cards.addView(img,-1,dp(185));
                img.setOnClickListener(v->focus=focus==index?-1:index);images.add(img);
            }
            int vis=focus==-1||focus==i?View.VISIBLE:View.GONE;
            TextView label=labels.get(i);label.setVisibility(vis);
            label.setText(names[i]+(frames[i]==null?" • Sem vídeo":""));
            ImageView img=images.get(i);img.setVisibility(vis);img.setImageBitmap(frames[i]);
            int height=focus==i?Math.max(dp(185),root.getHeight()-dp(250)):dp(185);
            if(img.getLayoutParams().height!=height){img.getLayoutParams().height=height;img.requestLayout();}
        }
    }
}
