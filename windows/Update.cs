using System;
using System.IO;
using System.IO.Compression;
using System.Reflection;
using System.Collections.Generic;
using System.Security.Cryptography;
using System.Windows.Forms;
using System.Diagnostics;
using System.Linq;

class Update {
    static string stage = "Localizar a instalação";
    static string Diagnostic(Exception error) {
        int code = error.HResult;
        string reason = error.GetType().Name;
        if (code == unchecked((int)0x800700E1) || code == unchecked((int)0x800700E2))
            reason = "O Windows informou uma detecção de segurança. Mantenha o bloqueio e consulte o Histórico de Proteção.";
        else if (error is UnauthorizedAccessException) reason = "Acesso negado.";
        else if (code == unchecked((int)0x80070020)) reason = "Arquivo em uso.";
        else if (code == unchecked((int)0x80070070)) reason = "Espaço insuficiente.";
        return "Falha na atualização. Etapa — " + stage + Environment.NewLine +
            reason + " (0x" + code.ToString("X8") + ")";
    }
    static string[] names = {"SafeApp.ico","updater.py","devices.py","main.py"};
    static string Hash(Stream s) {
        using (s) using (var h = SHA256.Create())
            return BitConverter.ToString(h.ComputeHash(s)).Replace("-","").ToLowerInvariant();
    }
    static string Digest(string dir,string name) {
        var path = Path.Combine(dir,name);
        if (!File.Exists(path)) return "";
        if ((File.GetAttributes(path) & FileAttributes.ReparsePoint)!=0) throw new IOException();
        return Hash(File.OpenRead(path));
    }
    static bool Portable(string dir) {
        try {
            return File.Exists(Path.Combine(dir,"SafeApp.cmd")) &&
                Digest(dir,"runtime/pythonw.exe")=="e98f517f1fa209c691c57d058e538473c4dedcecacd2e466c3f2bce54fc431f4" &&
                Digest(dir,"storage.py")=="2723ea53a9ea34653dc3a6e1d83c37dec2cf3bbeaa81b8b397abf9c13634a546" &&
                Digest(dir,"mobile.py")=="568c5ca808b52134f713954f4cd9bca974e6cf4f7c1c84938b178bb33d335eb3" &&
                Digest(dir,"video.py")=="09c74b44cba627bc20b3e370f6026c44555f65a243e4ff4c97e4ee0480ff630b";
        } catch { return false; }
    }
    static HashSet<string> found = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
    static void Find(string dir,int depth) {
        if (String.IsNullOrEmpty(dir) || !Directory.Exists(dir)) return;
        try {
            if ((File.GetAttributes(dir)&FileAttributes.ReparsePoint)!=0) return;
            if (Portable(dir)) { found.Add(Path.GetFullPath(dir).TrimEnd(Path.DirectorySeparatorChar)); return; }
            if (depth>0) foreach(var sub in Directory.EnumerateDirectories(dir,"*Safe*")) Find(sub,depth-1);
        } catch (IOException) {} catch (UnauthorizedAccessException) {}
    }
    static void Install(string dir) {
        stage = "Validar a instalação";
        if (!Portable(dir)) throw new InvalidDataException();
        stage = "Abrir o pacote";
        using (var zip = new ZipArchive(Assembly.GetExecutingAssembly().GetManifestResourceStream("patch"))) {
            foreach(var name in names) {
                stage = "Conferir " + name;
                string current = Digest(dir,name);
                if (current==Hash(zip.GetEntry(name).Open())) continue;
                if (name=="main.py" && (current=="f59e18dcc3f93bd7bd18fdf4bda9d332c3b43dbfb31c1a79eb0676d84803816c" ||
                    current=="526f9bee526d69cb65b698473f5f3b7c4389d6951622e06012f7e96b109dd118")) continue;
                if (name=="devices.py" && (current=="9470af6fc50b37c2ec34a57fdfbf9f8cdfeb141cb5b557c7b29f02fabe2490f4" ||
                    current=="e28f139d19995f729fd8210e4f540af9be9c79f08f12f868b9ccd457205fe0cd")) continue;
                if (current=="" && (name=="SafeApp.ico" || name=="updater.py")) continue;
                throw new InvalidDataException();
            }
            var backup = Path.Combine(dir,"backup-"+Guid.NewGuid().ToString("N"));
            var done = new Stack<string>();
            try {
                foreach(var name in names) {
                    stage = "Preparar " + name;
                    var entry=zip.GetEntry(name);
                    if (Digest(dir,name)==Hash(entry.Open())) continue;
                    Directory.CreateDirectory(backup);
                    string tmp=Path.Combine(backup,name+".new"), dest=Path.Combine(dir,name);
                    using(var src=entry.Open()) using(var file=File.Create(tmp)) src.CopyTo(file);
                    stage = "Instalar " + name;
                    if (File.Exists(dest)) File.Replace(tmp,dest,Path.Combine(backup,name));
                    else File.Move(tmp,dest);
                    done.Push(name);
                }
            } catch {
                string failure = stage;
                foreach(var name in done) {
                    stage = "Restaurar " + name;
                    var old=Path.Combine(backup,name); var dest=Path.Combine(dir,name);
                    if (File.Exists(old)) File.Replace(old,dest,null);
                    else File.Delete(dest);
                }
                stage = failure;
                throw;
            }
        }
    }
#if CHECK
    static void Main(string[] args) {
        Find(args[0],2);
        try { Install(found.Single()); }
        catch (InvalidDataException) { Environment.Exit(2); }
    }
#else
    static string Folder(Environment.SpecialFolder f) {return Environment.GetFolderPath(f);}
    static void Shortcut(string dir) {
        var path=Path.Combine(Folder(Environment.SpecialFolder.DesktopDirectory),"Safe App.lnk");
        if (File.Exists(path)) path=Path.Combine(Path.GetDirectoryName(path),"Safe App 0.4.1.lnk");
        if (File.Exists(path)) return;
        dynamic shell=Activator.CreateInstance(Type.GetTypeFromProgID("WScript.Shell"));
        dynamic link=shell.CreateShortcut(path);
        link.TargetPath=Path.Combine(dir,"runtime/pythonw.exe");
        link.Arguments="-B -X utf8 main.py";
        link.WorkingDirectory=dir;
        link.IconLocation=Path.Combine(dir,"SafeApp.ico")+",0";
        link.Save();
    }
    [STAThread]
    static void Main() {
        Application.EnableVisualStyles();
        try {
            string local=Path.Combine(Folder(Environment.SpecialFolder.LocalApplicationData),"SafeApp");
            Find(AppDomain.CurrentDomain.BaseDirectory,2);
            Find(Path.Combine(Folder(Environment.SpecialFolder.UserProfile),"Downloads"),2);
            Find(Folder(Environment.SpecialFolder.DesktopDirectory),2);
            Find(Folder(Environment.SpecialFolder.MyDocuments),2);
            Find(local,1);
            Find(@"C:\SafeApp",1);
            string dir;
            if (found.Count==1) dir=found.Single();
            else using (var dialog=new FolderBrowserDialog()) {
                dialog.Description="Selecione a pasta do Safe App portátil com SafeApp.cmd e runtime.";
                dialog.ShowNewFolderButton=false;
                if (dialog.ShowDialog()!=DialogResult.OK) return;
                dir=dialog.SelectedPath;
            }
            stage = "Abrir a pasta local";
            Directory.CreateDirectory(local);
            stage = "Reservar a instalação";
            string guard=Path.Combine(local,"app.lock");
            while (File.Exists(guard))
                if (MessageBox.Show("Feche o Safe App e clique em Repetir.","Safe App",MessageBoxButtons.RetryCancel)!=DialogResult.Retry) return;
            using (var locked=new FileStream(guard,FileMode.CreateNew,FileAccess.Write,FileShare.None,1,FileOptions.DeleteOnClose)) Install(dir);
            try { Shortcut(dir); } catch { MessageBox.Show("Atualizado. Não foi possível criar o atalho na área de trabalho.","Safe App"); }
            try { Process.Start(new ProcessStartInfo(Path.Combine(dir,"runtime/pythonw.exe"),"-B -X utf8 main.py"){WorkingDirectory=dir,UseShellExecute=false}); }
            catch { MessageBox.Show("Atualizado. Abra o Safe App pelo atalho.","Safe App"); }
        } catch (InvalidDataException) { MessageBox.Show("Pasta incompatível ou arquivos modificados. Selecione a versão portátil original 0.3 ou 0.4.","Safe App"); }
        catch (Exception error) { MessageBox.Show(Diagnostic(error),"Safe App"); }
    }
#endif
}
