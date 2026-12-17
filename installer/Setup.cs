// Offline installer with per-user shortcuts. The embedded ZIP is identical to the portable release.
using System;
using System.IO;
using System.Collections.Generic;
using System.Text.RegularExpressions;
using Microsoft.Win32;
using System.Linq;
using System.IO.Compression;
using System.Reflection;
using System.Security.Cryptography;
using System.Windows.Forms;
using System.Diagnostics;
using System.Security.Principal;
using System.ComponentModel;
using System.Drawing;
[assembly: AssemblyTitle(".rejuice Setup")]
[assembly: AssemblyProduct(".rejuice")]
[assembly: AssemblyVersion("0.9.5.0")]
[assembly: AssemblyFileVersion("0.9.5.0")]
class RejuiceSetup {
    const string Name=".rejuice 0.9.5";
    static readonly Version Current=new Version("0.9.5");
    const string RegistryKey=@"Software\Rejuice";
    const string Flag="Use the per-user workspace.";
    static bool Same(string a,string b) {
        return String.Equals(a,b,StringComparison.OrdinalIgnoreCase);
    }
    static void CheckPath(string root,string relative) {
        // Check each component before traversing it, including broken junctions.
        string path=root;
        foreach(string part in relative.Split('\\','/')){
            if(part.Length==0 || part=="." || part==".." || part.Contains(":"))
                throw new IOException("Invalid package path.");
            path=Path.Combine(path,part);
            try {
                if((File.GetAttributes(path)&FileAttributes.ReparsePoint)!=0)
                    throw new IOException("A program file or folder is a link. Update stopped.");
            } catch(FileNotFoundException){return;}
              catch(DirectoryNotFoundException){return;}
        }
    }
    static Version InstalledVersion(string dir) {
        try {
            if(String.IsNullOrWhiteSpace(dir))return null;
            dir=Destination(dir);
            if(!Directory.Exists(dir))return null;
            foreach(string item in new[]{"installed.flag","Rejuice.exe", @"_rejuice\bin\RejuiceReader.dll"}){
                CheckPath(dir,item);
                if(!File.Exists(Path.Combine(dir,item)))return null;
            }
            var marker=new FileInfo(Path.Combine(dir,"installed.flag"));
            if(marker.Length>128)return null;
            using(var file=File.Open(marker.FullName,FileMode.Open,FileAccess.Read,FileShare.ReadWrite))
            using(var reader=new StreamReader(file))
                if(reader.ReadToEnd()!=Flag)return null;
            var info=FileVersionInfo.GetVersionInfo(Path.Combine(dir,"Rejuice.exe"));
            Version version;
            if(info.ProductName!=".rejuice" || !Same(info.OriginalFilename,"Rejuice.exe") ||
               info.FileDescription!=".rejuice | Game Files Inspector" ||
               !Version.TryParse(info.ProductVersion,out version))return null;
            return version;
        }catch(Exception){return null;}
    }
    static string[] RunningFolders(){
        var dirs=new List<string>();
        foreach(var p in Process.GetProcessesByName("Rejuice")){
            using(p)try{
                string exe=p.MainModule.FileName;
                if(Same(Path.GetFileName(exe),"Rejuice.exe"))dirs.Add(Path.GetDirectoryName(exe));
            }catch(Win32Exception){}catch(InvalidOperationException){}
        }
        return dirs.ToArray();
    }
    static void RequireClosed(string dir){
        if(RunningFolders().Any(p=>Same(p,dir)))
            throw new IOException("Close .rejuice after your current work finishes, then click Update again.");
        try{
            using(File.Open(Path.Combine(dir,"Rejuice.exe"),FileMode.Open,FileAccess.Read,FileShare.None)){}
        }catch(IOException){
            throw new IOException("Rejuice.exe is in use. Close this copy and try again.");
        }
    }
    static string[] Shortcuts(string folder,string target){
        var matches=new List<string>();
        try {
            if(String.IsNullOrEmpty(folder)||!Directory.Exists(folder))return matches.ToArray();
            dynamic shell=Activator.CreateInstance(Type.GetTypeFromProgID("WScript.Shell"));
            foreach(string file in Directory.GetFiles(folder,"Rejuice*.lnk")){
                if(!Regex.IsMatch(Path.GetFileName(file),@"^Rejuice( \d+\.\d+\.\d+)?\.lnk$",RegexOptions.IgnoreCase))continue;
                try{
                    if((File.GetAttributes(file)&FileAttributes.ReparsePoint)!=0)continue;
                    dynamic link=shell.CreateShortcut(file);
                    string exe=link.TargetPath;
                    if(!Same(Path.GetFileName(exe),"Rejuice.exe") || !String.IsNullOrEmpty((string)link.Arguments))continue;
                    if(target==null)matches.Add(Path.GetDirectoryName(exe));
                    else if(Same(exe,target))matches.Add(file);
                }catch(Exception){}
            }
        }catch(Exception){}
        return matches.ToArray();
    }
    static IEnumerable<string> StandardFolders(string parent){
        if(String.IsNullOrEmpty(parent))yield break;
        foreach(string name in new[]{"Rejuice",".rejuice"}){
            yield return Path.Combine(parent,name);
            string[] others;
            try{others=Directory.GetDirectories(parent,name+" *");}
            catch(Exception){continue;}
            foreach(string dir in others)
                if(Regex.IsMatch(Path.GetFileName(dir),@"^\.?Rejuice \d+\.\d+\.\d+$",RegexOptions.IgnoreCase))
                    yield return dir;
        }
    }
    static string Best(IEnumerable<string> dirs){
        return dirs.Where(p=>!String.IsNullOrWhiteSpace(p)).Distinct(StringComparer.OrdinalIgnoreCase)
            .Select(p=>new{Dir=p,Version=InstalledVersion(p)}).Where(x=>x.Version!=null)
            .OrderByDescending(x=>x.Version).Select(x=>x.Dir).FirstOrDefault();
    }
    static string Discover(string requested){
        if(InstalledVersion(requested)!=null)return Destination(requested);
        string running=Best(RunningFolders());
        if(running!=null)return running;
        try{
            using(var key=Registry.CurrentUser.OpenSubKey(RegistryKey)){
                var saved=key==null?null:key.GetValue("InstallDir") as string;
                if(InstalledVersion(saved)!=null)return Destination(saved);
            }
        }catch(Exception){}
        var candidates=new List<string>();
        foreach(var where in new[]{Environment.SpecialFolder.Programs,Environment.SpecialFolder.DesktopDirectory})
            candidates.AddRange(Shortcuts(Environment.GetFolderPath(where),null));
        foreach(var where in new[]{Environment.SpecialFolder.ProgramFiles,Environment.SpecialFolder.ProgramFilesX86})
            candidates.AddRange(StandardFolders(Environment.GetFolderPath(where)));
        return Best(candidates)??Location;
    }
    static void Remember(string dir){
        try{
            using(var key=Registry.CurrentUser.CreateSubKey(RegistryKey))
                key.SetValue("InstallDir",dir,RegistryValueKind.String);
        }catch(Exception){
            MessageBox.Show("Setup could not remember this location. Keep a shortcut for the next update.",Name);
        }
    }
    static bool EqualFile(string source,string existing) {
        if(new FileInfo(source).Length!=new FileInfo(existing).Length)return false;
        using(var sha=SHA256.Create())
        using(var a=File.OpenRead(source))
        using(var b=File.OpenRead(existing))
            return sha.ComputeHash(a).SequenceEqual(sha.ComputeHash(b));
    }
    static void Update(string target){
        target=Destination(target);
        var previous=InstalledVersion(target);
        if(previous==null)throw new IOException("This is not a recognized installed copy of .rejuice.");
        if(previous>Current)throw new IOException("A newer version is already installed. Downgrade blocked.");
        RequireClosed(target);
        // Only relative paths from the verified package are eligible. No workspace enumeration.
        string work=Path.Combine(target,".rejuice-update-"+Guid.NewGuid().ToString("N"));
        string staged=Path.Combine(work,"new"),backup=Path.Combine(work,"old");
        bool cleanup=true;
        using(var guard=File.Open(Path.Combine(target,"installed.flag"),FileMode.Open,FileAccess.ReadWrite,FileShare.Read)){
            Directory.CreateDirectory(work);
            try{
                Directory.CreateDirectory(staged);
                Unpack(staged);
                var names=Directory.GetFiles(staged,"*",SearchOption.AllDirectories)
                    .Select(p=>p.Substring(staged.Length+1)).OrderBy(p=>Same(p,"Rejuice.exe")).ThenBy(p=>p,StringComparer.OrdinalIgnoreCase).ToArray();
                var changes=new List<string>();
                foreach(string relative in names){
                    string first=relative.Split('\\')[0];
                    if(!new[]{"_rejuice","Licenses","README.md","Overview.md","Community-Beta.txt","Rejuice.exe"}.Contains(first)
                       || Regex.IsMatch(relative,@"(^|\\)(Data|raw_files|Private)(\\|$)|\.(db|sqlite3?|sdf)(-|$)",RegexOptions.IgnoreCase))
                        throw new InvalidDataException("Unexpected file in program package.");
                    CheckPath(target,relative);
                    string dest=Path.Combine(target,relative);
                    if(Directory.Exists(dest))throw new IOException("A program file conflicts with an existing folder.");
                    if(!File.Exists(dest)||!EqualFile(Path.Combine(staged,relative),dest))changes.Add(relative);
                }
                RequireClosed(target);
                var applied=new Stack<string>();
                try{
                    foreach(string relative in changes){
                        CheckPath(target,relative);
                        string src=Path.Combine(staged,relative),dest=Path.Combine(target,relative);
                        string old=Path.Combine(backup,relative);
                        Directory.CreateDirectory(Path.GetDirectoryName(dest));
                        if(File.Exists(dest)){
                            Directory.CreateDirectory(Path.GetDirectoryName(old));
                            try{File.Replace(src,dest,old);}
                            catch{
                                if(File.Exists(old))applied.Push(relative);
                                throw;
                            }
                        }else File.Move(src,dest);
                        applied.Push(relative);
                    }
                    if(InstalledVersion(target)!=Current)throw new IOException("Version validation failed.");
                }catch(Exception error){
                    foreach(string relative in applied){
                        try{
                            string dest=Path.Combine(target,relative),old=Path.Combine(backup,relative);
                            CheckPath(target,relative);
                            if(File.Exists(old)){
                                if(File.Exists(dest))File.Replace(old,dest,null);
                                else File.Move(old,dest);
                            }
                            else File.Move(dest,Path.Combine(staged,relative));
                        }catch(Exception){cleanup=false;}
                    }
                    if(!cleanup)throw new IOException("Recovery incomplete. Keep the backup at "+work+" and retry Setup.",error);
                    throw new IOException("Update stopped. Previous files restored. Close .rejuice and retry.\n"+error.Message,error);
                }
            }finally{
                if(cleanup && Directory.Exists(work) && Path.GetDirectoryName(work)==target &&
                   Path.GetFileName(work).StartsWith(".rejuice-update-")){
                    try{Directory.Delete(work,true);}catch(IOException){}catch(UnauthorizedAccessException){}
                }
            }
        }
    }
    static void Apply(string dir,bool update){
        if(update)Update(dir);
        else Extract(dir,true);
    }
    static void Unpack(string tmp){
        using(var src=Assembly.GetExecutingAssembly().GetManifestResourceStream("portable.zip"))
        using(var sha=SHA256.Create()){
            var digest=BitConverter.ToString(sha.ComputeHash(src)).Replace("-","").ToLowerInvariant();
            if(digest!="__SHA__")throw new InvalidDataException("Package verification failed.");
            src.Position=0;
            using(var zip=new ZipArchive(src,ZipArchiveMode.Read)){
                foreach(var entry in zip.Entries) {
                    var dest=Path.GetFullPath(Path.Combine(tmp,entry.FullName));
                    if(!dest.StartsWith(tmp+Path.DirectorySeparatorChar,StringComparison.OrdinalIgnoreCase))
                        throw new InvalidDataException("Invalid package path.");
                    Directory.CreateDirectory(Path.GetDirectoryName(dest));
                    entry.ExtractToFile(dest);
                }
            }
        }
        if(!File.Exists(Path.Combine(tmp,"Rejuice.exe")))throw new InvalidDataException("Missing executable.");
    }
    static void Extract(string target,bool installed) {
        target=Destination(target);
        bool empty=Directory.Exists(target);
        if(File.Exists(target)||(empty && Directory.EnumerateFileSystemEntries(target).Any()))
            throw new IOException("Choose a new or empty program folder. Existing files are preserved.");
        string parent=empty?target:Path.GetDirectoryName(target);
        Directory.CreateDirectory(parent);
        string tmp=Path.Combine(parent,".rejuice-install-"+Guid.NewGuid().ToString("N"));
        Directory.CreateDirectory(tmp);
        try {
            Unpack(tmp);
            if(installed) File.WriteAllText(Path.Combine(tmp,"installed.flag"),Flag);
            if(!empty) Directory.Move(tmp,target);
            else {
                // Preserve permissions on an existing empty destination. Publish the EXE last.
                if(Directory.EnumerateFileSystemEntries(target).Any(p=>!String.Equals(p,tmp,StringComparison.OrdinalIgnoreCase)))
                    throw new IOException("The folder changed while installing. Choose an empty folder.");
                foreach(var path in Directory.GetDirectories(tmp))
                    Directory.Move(path,Path.Combine(target,Path.GetFileName(path)));
                foreach(var path in Directory.GetFiles(tmp).OrderBy(p=>Path.GetFileName(p)=="Rejuice.exe"))
                    File.Move(path,Path.Combine(target,Path.GetFileName(path)));
            }
        }finally{
            if(Directory.Exists(tmp)&&Path.GetDirectoryName(tmp)==parent&&Path.GetFileName(tmp).StartsWith(".rejuice-install-"))
                Directory.Delete(tmp,true);
        }
    }

    static readonly string Local=Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData);
    static readonly string Location=Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.ProgramFiles),"Rejuice");
    static bool IsProgramFolder(string dir) {
        foreach(var folder in new[]{Environment.SpecialFolder.ProgramFiles,Environment.SpecialFolder.ProgramFilesX86}) {
            string root=Environment.GetFolderPath(folder);
            if(root.Length>0 && dir.StartsWith(root.TrimEnd('\\')+"\\",StringComparison.OrdinalIgnoreCase))return true;
        }
        return false;
    }
    static bool IsAdmin() {
        using(var account=WindowsIdentity.GetCurrent())
            return new WindowsPrincipal(account).IsInRole(WindowsBuiltInRole.Administrator);
    }
    static void Install(string dir,bool update) {
        if(update)RequireClosed(dir);
        if(!IsProgramFolder(dir)||IsAdmin()){Apply(dir,update);return;}
        if(!update && (File.Exists(dir)||(Directory.Exists(dir)&&Directory.EnumerateFileSystemEntries(dir).Any())))
            throw new IOException("Choose a new or empty program folder. Existing files are preserved.");
        // Only file extraction needs elevation. Shortcuts and first launch belong to the caller.
        var request=new ProcessStartInfo {
            FileName=Application.ExecutablePath, UseShellExecute=true, Verb="runas",
            WorkingDirectory=Environment.SystemDirectory, Arguments=(update?"--update-protected":"--install-protected")+" \""+dir+"\""
        };
        try {
            using(var child=Process.Start(request)) {
                if(child==null)throw new IOException("Setup could not start the installation.");
                child.WaitForExit();
                if(child.ExitCode!=0)throw new IOException(update?"Update could not finish. Close .rejuice, check permissions and retry.":"Installation did not finish. Choose a new or empty folder with write access.");
            }
        } catch(Win32Exception error) {
            if(error.NativeErrorCode!=1223)throw;
            throw new IOException("Installation cancelled. Allow the Windows permission request or choose a folder you can write to.");
        }
    }
    static string Destination(string path) {
        string input=path.Trim().Replace('/','\\');
        if(input.Length<3||input[1]!=':'||input[2]!='\\'||!Char.IsLetter(input[0]))
            throw new IOException("Enter a full local folder path, such as "+Location+".");
        if(input.IndexOfAny(Path.GetInvalidPathChars())>=0 || input.IndexOfAny(new[]{'*','?'})>=0 || input.IndexOf(':',2)>=0)
            throw new IOException("Choose a valid Windows folder name.");
        if(input.Split('\\').Any(part=>part.EndsWith(".")||part.EndsWith(" ")))
            throw new IOException("Choose a folder without trailing dots or spaces.");
        string result=Path.GetFullPath(input);
        string root=Path.GetPathRoot(result);
        result=result.TrimEnd('\\');
        if(result.Length<=root.Length || new DriveInfo(root).DriveType==DriveType.Network)
            throw new IOException("Choose a folder on a local drive, not a drive root or network location.");
        string state=Path.Combine(Local,"Rejuice");
        if((result+"\\").StartsWith(state+"\\",StringComparison.OrdinalIgnoreCase))
            throw new IOException("Choose a program folder outside your existing workspace.");
        for(var d=new DirectoryInfo(result);d!=null;d=d.Parent){
            if(d.Exists && (d.Attributes & FileAttributes.ReparsePoint)!=0)
                throw new IOException("Choose a local folder without directory links.");
            if(File.Exists(Path.Combine(d.FullName,"echo.sqlite3")))
                throw new IOException("Keep the program separate from your comparison data.");
        }
        return result;
    }
    static void Shortcut(string dir,Environment.SpecialFolder where){
        string folder=Environment.GetFolderPath(where,Environment.SpecialFolderOption.Create);
        if(String.IsNullOrEmpty(folder))throw new IOException("Windows could not locate the shortcut folder.");
        WriteShortcut(dir,folder);
    }
    static void WriteShortcut(string dir,string folder){
        string path=Path.Combine(folder,"Rejuice.lnk");
        string target=Path.Combine(dir,"Rejuice.exe");
        var prior=Shortcuts(folder,target);
        if(!File.Exists(path) && prior.Length!=0)File.Move(prior[0],path);
        else if(File.Exists(path) && !prior.Any(p=>Same(p,path)))
            throw new IOException("A different shortcut uses this name.");
        dynamic shell=Activator.CreateInstance(Type.GetTypeFromProgID("WScript.Shell"));
        dynamic link=shell.CreateShortcut(path);
        if(File.Exists(path)&&!String.Equals((string)link.TargetPath,target,StringComparison.OrdinalIgnoreCase))
            throw new IOException("An unrelated shortcut already exists.");
        link.TargetPath=target; link.WorkingDirectory=dir;
        link.IconLocation=target+",0"; link.Description=".rejuice | Game Files Inspector";
        link.Save();
    }
    [STAThread] static int Main(string[] args){
        if(args.Length==2 && (args[0]=="--install-protected" || args[0]=="--update-protected")){
            try{
                string dir=Destination(args[1]);
                if(!IsAdmin()||!IsProgramFolder(dir))return 2;
                Apply(dir,args[0]=="--update-protected");
                return 0;
            }catch(Exception e){MessageBox.Show(e.Message,Name);return 1;}
        }
        bool test=args.Length==2&&(args[0]=="--extract"||args[0]=="--stage-installed");
        try{
            if(test){
                if(args[0]=="--extract") Extract(args[1],false);
                else Apply(args[1],InstalledVersion(args[1])!=null);
                return 0;
            }
            Application.EnableVisualStyles();
            string suggested=Discover(args.Length==2 && args[0]=="--from-install"?args[1]:null);
            var mint=Color.FromArgb(95,236,205);
            var fg=Color.FromArgb(187,210,226);
            var bg=Color.FromArgb(12,21,32);
            var field=Color.FromArgb(29,48,66);
            var dialog=new Form{Text=Name+"   /   Setup",ClientSize=new Size(604,408),FormBorderStyle=FormBorderStyle.FixedDialog,
                MaximizeBox=false,MinimizeBox=false,StartPosition=FormStartPosition.CenterScreen,Font=new Font("Segoe UI",10),
                BackColor=bg,ForeColor=Color.White,Icon=Icon.ExtractAssociatedIcon(Application.ExecutablePath)};
            using(var src=Assembly.GetExecutingAssembly().GetManifestResourceStream("logo.png"))
            using(var img=Image.FromStream(src)){
                var brand=new PictureBox{Left=22,Top=16,Width=194,Height=50,SizeMode=PictureBoxSizeMode.Zoom,Image=img};
                var badge=new Label{Text="OFFLINE    /    WINDOWS x64    /    0.9.5",ForeColor=mint,Left=240,Top=30,Width=338,Height=26,TextAlign=ContentAlignment.MiddleRight,Font=new Font("Segoe UI",9,FontStyle.Bold)};
                var title=new Label{Text="Choose where to install .rejuice",Left=24,Top=86,Width=550,Height=32,Font=new Font("Segoe UI",15,FontStyle.Bold)};
                var info=new Label{Text="Program folder   /   Choose a new or empty folder on a local drive.",Left=24,Top=122,Width=562,Height=30,ForeColor=fg};
                var dest=new TextBox{Left=26,Top=159,Width=440,Text=suggested,AccessibleName="Program folder",BackColor=field,ForeColor=Color.White,BorderStyle=BorderStyle.FixedSingle};
                var browse=new Button{Text="Browse",Left=477,Top=155,Width=101,Height=32,BackColor=field,ForeColor=Color.White,FlatStyle=FlatStyle.Flat};
                browse.FlatAppearance.BorderSize=0;
                browse.Click+=delegate {
                    using(var picker=new FolderBrowserDialog{Description="Choose the exact installation folder. No subfolder will be added.",ShowNewFolderButton=true}){
                        if(Directory.Exists(dest.Text))picker.SelectedPath=dest.Text;
                        if(picker.ShowDialog(dialog)==DialogResult.OK)dest.Text=picker.SelectedPath;
                    }
                };
                var hint=new Label{Left=24,Top=190,Width=558,Height=27,Text="Rejuice.exe will go directly into this folder.",ForeColor=fg};
                Action refresh=delegate {
                    try {
                        var dir=Destination(dest.Text);
                        hint.Text=IsProgramFolder(dir)?"Windows may ask for permission to install in Program Files.":"Rejuice.exe will go directly into this folder.";
                        hint.ForeColor=fg;
                    } catch(Exception) {
                        hint.Text="Choose a valid local program folder outside your workspace.";
                        hint.ForeColor=Color.FromArgb(255,185,121);
                    }
                };

                string state=Path.Combine(Local,"Rejuice");
                bool linked=File.Exists(Path.Combine(state,"library.json"));
                string note=linked?"Linked workspace preserved":File.Exists(Path.Combine(state,"Data","echo.sqlite3"))?"Existing workspace detected":"Default workspace";
                string workspace=linked?"Your saved workspace link will be used.":@"%LOCALAPPDATA%\Rejuice\Data";
                var data=new Label{Left=24,Top=228,Width=556,Height=65,Text=note+"\n"+workspace+"\nChanging the program folder leaves your comparisons in place.",ForeColor=mint};
                var link=new CheckBox{Left=26,Top=304,Width=274,Text="Create a Start menu shortcut",Checked=true};
                var desktop=new CheckBox{Left=26,Top=335,Width=274,Text="Create a desktop shortcut",Checked=true};
                var go=new Button{Left=387,Top=326,Width=191,Height=46,Text="Install .rejuice",ForeColor=bg,BackColor=mint,FlatStyle=FlatStyle.Flat,Font=new Font("Segoe UI",11,FontStyle.Bold)};
                go.FlatAppearance.BorderSize=0;
                EventHandler updateHint=delegate {
                    refresh();
                    Version v=InstalledVersion(dest.Text);
                    bool update=v!=null;
                    bool newer=update && v>Current;
                    title.Text=update?"Update .rejuice":"Choose where to install .rejuice";
                    info.Text=update?"Installed   "+v+"     →     "+Current+"       /       Current program folder":
                        "Program folder   /   Choose a new or empty folder on a local drive.";
                    go.Text=update?(v==Current?"Repair .rejuice":"Update .rejuice"):"Install .rejuice";
                    go.Enabled=!newer;
                    link.Text=update?"Refresh Start menu shortcut":"Create a Start menu shortcut";
                    desktop.Text=update?"Refresh desktop shortcut":"Create a desktop shortcut";
                    if(update){
                        string exe=Path.Combine(Destination(dest.Text),"Rejuice.exe");
                        link.Checked=Shortcuts(Environment.GetFolderPath(Environment.SpecialFolder.Programs),exe).Length>0;
                        desktop.Checked=Shortcuts(Environment.GetFolderPath(Environment.SpecialFolder.DesktopDirectory),exe).Length>0;
                        hint.Text=newer?"A newer version is installed. Download a newer Setup.":
                            "Close .rejuice first. Setup will update the program files in this folder.";
                        hint.ForeColor=newer?Color.FromArgb(255,185,121):mint;
                    }else{
                        link.Checked=true;desktop.Checked=true;
                    }
                    data.Text=note+"\n"+workspace+"\nSaved comparisons, databases and settings stay in place.";
                };
                dest.TextChanged+=updateHint;
                updateHint(null,EventArgs.Empty);
                go.Click+=delegate{
                    try{
                        string dir=Destination(dest.Text);
                        bool update=InstalledVersion(dir)!=null;
                        go.Enabled=false;go.Text=update?"Updating...":"Installing...";go.Refresh();
                        Install(dir,update);
                        Remember(dir);
                        if(link.Checked)try{Shortcut(dir,Environment.SpecialFolder.Programs);}
                            catch(Exception e){MessageBox.Show("Installed, but the Start menu shortcut could not be created.\n"+e.Message,Name);}
                        if(desktop.Checked)try{Shortcut(dir,Environment.SpecialFolder.DesktopDirectory);}
                            catch(Exception e){MessageBox.Show("Installed, but the desktop shortcut could not be created.\n"+e.Message,Name);}
                        if(MessageBox.Show((update?"Updated in ":"Installed in ")+dir+"\n\nOpen .rejuice now?",Name,MessageBoxButtons.YesNo)==DialogResult.Yes){
                            try{Process.Start(Path.Combine(dir,"Rejuice.exe"));}catch(Exception e){MessageBox.Show("Open Rejuice.exe in the program folder.\n"+e.Message,Name);}
                        }
                        dialog.Close();
                    }catch(Exception e){
                        string message=e is UnauthorizedAccessException?"Windows denied access. Select a different writable folder.":e.Message;
                        MessageBox.Show(message,Name);go.Enabled=true;updateHint(null,EventArgs.Empty);
                    }
                };
                dialog.Controls.AddRange(new Control[]{brand,badge,title,info,dest,browse,hint,data,link,desktop,go});
                Application.Run(dialog);
            }
            return 0;
        }catch(Exception e){if(!test)MessageBox.Show(e.Message,Name);else Console.Error.WriteLine(e.Message);return 1;}
    }
}
