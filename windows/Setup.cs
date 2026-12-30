using System;
using System.Diagnostics;
using System.IO;
using System.IO.Compression;
using System.Net;
using System.Reflection;
using System.Security.Cryptography;
using System.Threading;
using System.Windows.Forms;

internal static class Setup {
    const string App = "Safe App 0.3.1";
    static readonly string Root = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),"SafeApp");
    static readonly string Installed = Path.Combine(Root,"app031");
    static string Log = Path.Combine(Root,"instalacao.log");

    static Stream Resource(string name) {
        Stream s=Assembly.GetExecutingAssembly().GetManifestResourceStream(name);
        if(s==null)throw new InvalidDataException(name);
        return s;
    }
    static string Digest(string file) {
        using(var sha=SHA256.Create())
        using(var input=File.OpenRead(file))
            return BitConverter.ToString(sha.ComputeHash(input)).Replace("-","").ToLowerInvariant();
    }
    static bool Valid(string file,string hash,long size) {
        return File.Exists(file) && new FileInfo(file).Length==size && Digest(file)==hash;
    }
    static void Extract(Stream stream,string folder) {
        string root=Path.GetFullPath(folder)+Path.DirectorySeparatorChar;
        using(var zip=new ZipArchive(stream, ZipArchiveMode.Read)) {
            foreach(var item in zip.Entries) {
                if(item.Name.Length==0)continue;
                string path=Path.GetFullPath(Path.Combine(folder,item.FullName));
                if(!path.StartsWith(root,StringComparison.OrdinalIgnoreCase))throw new InvalidDataException();
                Directory.CreateDirectory(Path.GetDirectoryName(path));
                using(var input=item.Open())
                using(var output=new FileStream(path,FileMode.CreateNew,FileAccess.Write))input.CopyTo(output);
            }
        }
    }
    static void Download(string url,string file,long size,Action<long> progress) {
        var req=(HttpWebRequest)WebRequest.Create(url);
        req.UserAgent="SafeAppInstaller/0.3.1";
        req.Timeout=60000;req.ReadWriteTimeout=60000;
        using(var response=req.GetResponse())
        using(var input=response.GetResponseStream())
        using(var output=File.Create(file)){
            var buffer=new byte[131072];
            int count;
            while((count=input.Read(buffer,0,buffer.Length))>0) {
                if(output.Position+count>size)throw new InvalidDataException("Tamanho inesperado.");
                output.Write(buffer,0,count);progress(output.Position);
            }
        }
    }
    static void Assemble(string folder,string cache,bool offline,Action<string,int> status){
        string runtime=Path.Combine(folder,"runtime");
        Directory.CreateDirectory(runtime);Directory.CreateDirectory(cache);
        string[] lines;
        using(var reader=new StreamReader(Resource("packages")))lines=reader.ReadToEnd().Trim().Split('\n');
        long total=0,done=0;
        foreach(string row in lines)total+=long.Parse(row.Split(' ')[0]);
        foreach(string row in lines) {
            string[] f=row.Trim().Split(' ');
            long size=long.Parse(f[0]);
            string hash=f[1],url=f[2];
            string name=Path.GetFileName(new Uri(url).LocalPath);
            string file=Path.Combine(cache,name);
            Action<long> progress=n=>status("Baixando componentes   "+((done+n)/1048576)+" de "+(total/1048576)+" MB",(int)((done+n)*90/total));
            try {
                if(!Valid(file,hash,size)){
                    if(offline)throw new InvalidDataException("Pacote ausente ou alterado");
                    for(int i=0;i<3;i++){
                        try{Download(url,file,size,progress);break;}
                        catch(WebException){if(i==2)throw;Thread.Sleep(800);}
                    }
                    if(!Valid(file,hash,size))throw new InvalidDataException("A verificação do arquivo falhou.");
                }
                status("Preparando "+name.Split('-')[0]+"…",(int)(done*90/total));
                using(var s=File.OpenRead(file))Extract(s,runtime);
                done+=size;
            } catch(Exception e){throw new Exception("Falha em "+name.Split('-')[0]+". "+e.Message,e);}
        }
        File.WriteAllText(Path.Combine(runtime,"python313._pth"),"python313.zip\r\n.\r\n..\r\n",System.Text.Encoding.ASCII);
        using(var s=Resource("safe"))Extract(s,folder);
        foreach(string rel in new[]{"main.py","runtime/pythonw.exe","runtime/python.exe","runtime/PySide6/plugins/platforms/qwindows.dll","runtime/PySide6/plugins/imageformats/qjpeg.dll","runtime/av/_bundle.pyd"})
            if(!File.Exists(Path.Combine(folder,rel)))throw new InvalidDataException(rel);
    }
    static ProcessStartInfo RunInfo(string folder,string args,bool windowless){
        var info=new ProcessStartInfo(Path.Combine(folder,"runtime",windowless?"pythonw.exe":"python.exe"),"-B -X utf8 "+args);
        info.WorkingDirectory=folder;
        info.UseShellExecute=false;info.CreateNoWindow=true;
        foreach(string key in new[]{"PYTHONHOME","PYTHONPATH","QT_PLUGIN_PATH","QT_QPA_PLATFORM_PLUGIN_PATH","QT_QPA_PLATFORM"})info.EnvironmentVariables.Remove(key);
        return info;
    }
    static void Check(string folder){
        var start=RunInfo(folder,"verificar.py",false);
        start.RedirectStandardError=true;
        using(var p=Process.Start(start)){
            if(!p.WaitForExit(45000)){p.Kill();throw new Exception("A verificação demorou demais.");}
            if(p.ExitCode!=0)throw new Exception("Falha no teste dos componentes. "+p.StandardError.ReadToEnd());
        }
    }
    static void Install(Action<string,int> status){
        Directory.CreateDirectory(Root);
        string stage=Path.Combine(Root,"tmp"+Guid.NewGuid().ToString("N").Substring(0,6));
        string cache=Path.Combine(Root,"pacotes031");
        try{
            ServicePointManager.SecurityProtocol=SecurityProtocolType.Tls12;
            Assemble(stage,cache,false,status);
            status("Testando vídeo e interface…",95);
            Check(stage);
            Directory.Move(stage,Installed);
            try{Directory.Delete(cache,true);}catch(IOException){}catch(UnauthorizedAccessException){}
        }finally{
            try{if(Directory.Exists(stage))Directory.Delete(stage,true);}catch(Exception){}
        }
    }
    static void Shortcut(){
        try{
            string path=Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.DesktopDirectory),"Safe App 0.3.lnk");
            dynamic shell=Activator.CreateInstance(Type.GetTypeFromProgID("WScript.Shell"));
            dynamic link=shell.CreateShortcut(path);
            link.TargetPath=Path.Combine(Installed,"runtime","pythonw.exe");
            link.WorkingDirectory=Installed;link.Arguments="-B -X utf8 main.py";link.Save();
        }catch(Exception){MessageBox.Show("Não foi possível criar o atalho. Abra este mesmo instalador para iniciar o Safe App.",App);}
    }
    static void Start(){
        Process.Start(RunInfo(Installed,"main.py",true));
    }
    [STAThread] static int Main(string[] args){
#if CHECK
        Assemble(args[0],args[1],true,(s,n)=>Console.WriteLine(s));
#else
        if(!Environment.Is64BitOperatingSystem){MessageBox.Show("Use Windows de 64 bits.",App);return 1;}
        bool owns;
        using(var mutex=new Mutex(true,"SafeAppSetup031",out owns)){
            if(!owns){MessageBox.Show("A instalação já está em andamento.",App);return 1;}
            Application.EnableVisualStyles();
            if(Directory.Exists(Installed)){Start();return 0;}
            using(var form=new Form()){
                form.Text=App+"  •  Windows";form.Width=510;form.Height=235;form.StartPosition=FormStartPosition.CenterScreen;
                form.FormBorderStyle=FormBorderStyle.FixedDialog;form.MaximizeBox=false;
                var note=new Label{Left=22,Top=19,Width=451,Height=65,Text="Instalar para este usuário? O Safe App baixa cerca de 120 MB uma vez. Reserve 600 MB livres. Suas gravações e configurações serão mantidas."};
                var bar=new ProgressBar{Left=22,Top=89,Width=448,Height=14};
                var go=new Button{Left=288,Top=128,Width=182,Height=39,Text="Instalar e abrir"};
                form.Controls.AddRange(new Control[]{note,bar,go});
                bool busy=false;
                form.FormClosing+=(s,e)=>{if(busy)e.Cancel=true;};
                go.Click+=(s,e)=>{
                    if(busy)return;
                    busy=true;go.Enabled=false;go.Text="Instalando…";note.Text="Preparando o download…";
                    new Thread(()=>{
                        try{
                            Install((msg,n)=>form.BeginInvoke((Action)(()=>{note.Text=msg;bar.Value=n;})));
                            form.Invoke((Action)(()=>{busy=false;Shortcut();Start();form.Close();}));
                        }catch(Exception err){
                            try{File.WriteAllText(Log,err.ToString());}catch(Exception){}
                            form.BeginInvoke((Action)(()=>{busy=false;go.Enabled=true;go.Text="Tentar novamente";note.Text=err.GetBaseException().Message;MessageBox.Show(form,err.Message+"\n\nDetalhes em "+Log,App);}));
                        }
                    }).Start();
                };
                Application.Run(form);
            }
        }
#endif
        return 0;
    }
}
