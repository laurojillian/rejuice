// Offline installer with per-user shortcuts. The embedded ZIP is identical to the portable release.
using System;
using System.IO;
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
[assembly: AssemblyVersion("0.9.4.0")]
[assembly: AssemblyFileVersion("0.9.4.0")]
class RejuiceSetup {
    const string Name=".rejuice 0.9.4";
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
            if(installed) File.WriteAllText(Path.Combine(tmp,"installed.flag"),"Use the per-user workspace.");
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
    static void Install(string dir) {
        if(!IsProgramFolder(dir)||IsAdmin()){Extract(dir,true);return;}
        if(File.Exists(dir)||(Directory.Exists(dir)&&Directory.EnumerateFileSystemEntries(dir).Any()))
            throw new IOException("Choose a new or empty program folder. Existing files are preserved.");
        // Only file extraction needs elevation. Shortcuts and first launch belong to the caller.
        var request=new ProcessStartInfo {
            FileName=Application.ExecutablePath, UseShellExecute=true, Verb="runas",
            WorkingDirectory=Environment.SystemDirectory, Arguments="--install-protected \""+dir+"\""
        };
        try {
            using(var child=Process.Start(request)) {
                if(child==null)throw new IOException("Setup could not start the installation.");
                child.WaitForExit();
                if(child.ExitCode!=0)throw new IOException("Installation did not finish. Choose a new or empty folder with write access.");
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
        string path=Path.Combine(folder,"Rejuice 0.9.4.lnk");
        string target=Path.Combine(dir,"Rejuice.exe");
        dynamic shell=Activator.CreateInstance(Type.GetTypeFromProgID("WScript.Shell"));
        dynamic link=shell.CreateShortcut(path);
        if(File.Exists(path)&&!String.Equals((string)link.TargetPath,target,StringComparison.OrdinalIgnoreCase))
            throw new IOException("An unrelated shortcut already exists.");
        link.TargetPath=target; link.WorkingDirectory=dir;
        link.IconLocation=target+",0"; link.Description=".rejuice | Game Files Inspector";
        link.Save();
    }
    [STAThread] static int Main(string[] args){
        if(args.Length==2 && args[0]=="--install-protected"){
            try{
                string dir=Destination(args[1]);
                if(!IsAdmin()||!IsProgramFolder(dir))return 2;
                Extract(dir,true);
                return 0;
            }catch{return 1;}
        }
        bool test=args.Length==2&&(args[0]=="--extract"||args[0]=="--stage-installed");
        try{
            if(test){
                if(args[0]=="--extract") Extract(args[1],false);
                else Extract(args[1],true);
                return 0;
            }
            Application.EnableVisualStyles();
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
                var badge=new Label{Text="OFFLINE    /    WINDOWS x64    /    0.9.4",ForeColor=mint,Left=240,Top=30,Width=338,Height=26,TextAlign=ContentAlignment.MiddleRight,Font=new Font("Segoe UI",9,FontStyle.Bold)};
                var title=new Label{Text="Choose where to install .rejuice",Left=24,Top=86,Width=550,Height=32,Font=new Font("Segoe UI",15,FontStyle.Bold)};
                var info=new Label{Text="Program folder   /   Choose a new or empty folder on a local drive.",Left=24,Top=122,Width=562,Height=30,ForeColor=fg};
                var dest=new TextBox{Left=26,Top=159,Width=440,Text=File.Exists(Path.Combine(Location,"Rejuice.exe")) ? Location+" 0.9.4" : Location,AccessibleName="Program folder",BackColor=field,ForeColor=Color.White,BorderStyle=BorderStyle.FixedSingle};
                var browse=new Button{Text="Browse",Left=477,Top=155,Width=101,Height=32,BackColor=field,ForeColor=Color.White,FlatStyle=FlatStyle.Flat};
                browse.FlatAppearance.BorderSize=0;
                browse.Click+=delegate {
                    using(var picker=new FolderBrowserDialog{Description="Choose the exact installation folder. No subfolder will be added.",ShowNewFolderButton=true}){
                        if(Directory.Exists(dest.Text))picker.SelectedPath=dest.Text;
                        if(picker.ShowDialog(dialog)==DialogResult.OK)dest.Text=picker.SelectedPath;
                    }
                };
                var hint=new Label{Left=24,Top=190,Width=558,Height=27,Text="Rejuice.exe will go directly into this folder.",ForeColor=fg};
                EventHandler updateHint=delegate {
                    try {
                        var dir=Destination(dest.Text);
                        hint.Text=IsProgramFolder(dir)?"Windows may ask for permission to install in Program Files.":"Rejuice.exe will go directly into this folder.";
                        hint.ForeColor=fg;
                    } catch(Exception) {
                        hint.Text="Choose a valid local program folder outside your workspace.";
                        hint.ForeColor=Color.FromArgb(255,185,121);
                    }
                };
                dest.TextChanged+=updateHint;
                updateHint(null,EventArgs.Empty);
                string state=Path.Combine(Local,"Rejuice");
                bool linked=File.Exists(Path.Combine(state,"library.json"));
                string note=linked?"Linked workspace preserved":File.Exists(Path.Combine(state,"Data","echo.sqlite3"))?"Existing workspace detected":"Default workspace";
                string workspace=linked?"Your saved workspace link will be used.":@"%LOCALAPPDATA%\Rejuice\Data";
                var data=new Label{Left=24,Top=228,Width=556,Height=65,Text=note+"\n"+workspace+"\nChanging the program folder leaves your comparisons in place.",ForeColor=mint};
                var link=new CheckBox{Left=26,Top=304,Width=274,Text="Create a Start menu shortcut",Checked=true};
                var desktop=new CheckBox{Left=26,Top=335,Width=274,Text="Create a desktop shortcut",Checked=true};
                var go=new Button{Left=387,Top=326,Width=191,Height=46,Text="Install .rejuice",ForeColor=bg,BackColor=mint,FlatStyle=FlatStyle.Flat,Font=new Font("Segoe UI",11,FontStyle.Bold)};
                go.FlatAppearance.BorderSize=0;
                go.Click+=delegate{
                    try{
                        string dir=Destination(dest.Text);
                        go.Enabled=false;go.Text="Installing...";go.Refresh();
                        Install(dir);
                        if(link.Checked)try{Shortcut(dir,Environment.SpecialFolder.Programs);}
                            catch(Exception e){MessageBox.Show("Installed, but the Start menu shortcut could not be created.\n"+e.Message,Name);}
                        if(desktop.Checked)try{Shortcut(dir,Environment.SpecialFolder.DesktopDirectory);}
                            catch(Exception e){MessageBox.Show("Installed, but the desktop shortcut could not be created.\n"+e.Message,Name);}
                        if(MessageBox.Show("Installed in "+dir+"\n\nOpen .rejuice now?",Name,MessageBoxButtons.YesNo)==DialogResult.Yes){
                            try{Process.Start(Path.Combine(dir,"Rejuice.exe"));}catch(Exception e){MessageBox.Show("Open Rejuice.exe in the program folder.\n"+e.Message,Name);}
                        }
                        dialog.Close();
                    }catch(Exception e){
                        string message=e is UnauthorizedAccessException?"Windows denied access. Select a different writable folder.":e.Message;
                        MessageBox.Show(message,Name);go.Enabled=true;go.Text="Install .rejuice";
                    }
                };
                dialog.Controls.AddRange(new Control[]{brand,badge,title,info,dest,browse,hint,data,link,desktop,go});
                Application.Run(dialog);
            }
            return 0;
        }catch(Exception e){if(!test)MessageBox.Show(e.Message,Name);return 1;}
    }
}
