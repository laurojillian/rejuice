// Read-only export scanner. The parent owns SQLite and cancellation.
using System.Text;
using System.Security.Cryptography;
using System.Buffers;
using System.IO.Compression;
using System.Collections.Concurrent;

System.Globalization.CultureInfo.DefaultThreadCurrentUICulture = System.Globalization.CultureInfo.GetCultureInfo("en-US");
if (args.Length is <1 or >2) return 2;
bool census=args.Length==2 && args[1]=="--inventory";
int threads=int.TryParse(Environment.GetEnvironmentVariable("REJUICE_WORKERS"),out var nworkers)?Math.Clamp(nworkers,1,32):12;
var gateName=Environment.GetEnvironmentVariable("REJUICE_GATE");
using var gate=gateName!=null && OperatingSystem.IsWindows()?EventWaitHandle.OpenExisting(gateName):null;
using var previous = !census && args.Length==2 ? new BinaryReader(new BufferedStream(File.OpenRead(args[1]),1<<20)) : null;
var root = new DirectoryInfo(args[0]);
var utf8 = new UTF8Encoding(false,true);
var unicode = new UnicodeEncoding(false,true,true);
var unicodeBE = new UnicodeEncoding(true,true,true);
var sensitive = new HashSet<string>(StringComparer.OrdinalIgnoreCase){".pem",".key",".pfx",".p12",".cer",".crt",".env"};
bool hashOnly(FileInfo f) => sensitive.Contains(f.Extension)||f.Name.Equals(".env",StringComparison.OrdinalIgnoreCase)||f.Name.StartsWith(".env.",StringComparison.OrdinalIgnoreCase);
using var pipe = new BinaryWriter(new BufferedStream(Console.OpenStandardOutput(),1<<20),utf8);
void send(string path,long size,long ticks,byte[] hash,string kind,string error,byte[] text){
    var p=utf8.GetBytes(path.Replace('\\','/'));
    var e=utf8.GetBytes(error);
    lock(pipe){
        pipe.Write(p.Length); pipe.Write(e.Length); pipe.Write(text.Length); pipe.Write(size);
        pipe.Write(ticks); pipe.Write((byte)kind[0]); pipe.Write(hash);
        pipe.Write(p); pipe.Write(e); pipe.Write(text);
    }
}
string pathOf(FileSystemInfo f)=>f.FullName[(root.FullName.TrimEnd('\\').Length+1)..];
string reason(Exception ex) => ex switch {
    UnauthorizedAccessException => "Access denied",
    FileNotFoundException or DirectoryNotFoundException => "File or folder not found",
    EndOfStreamException => "File ended unexpectedly",
    CryptographicException => "Hash calculation failed",
    _ when ex.Message=="File size changed" => ex.Message,
    _ => $"Read error (0x{ex.HResult:X8})"
};
long failed=0;
void fail(FileSystemInfo item,string why){
    if(census){failed++;return;}
    send(pathOf(item),0,0,new byte[32],"!",why,[]);
}
IEnumerable<FileSystemInfo> walk(DirectoryInfo dir){
    gate?.WaitOne();
    FileSystemInfo[] list;
    try{list=dir.GetFileSystemInfos();}
    catch(Exception e) when (e is IOException or UnauthorizedAccessException){
        if(dir==root)throw;
        fail(dir,reason(e));yield break;
    }
    // Match SQLite BINARY order, including directory prefixes and non-ASCII names.
    if(previous!=null){
        var keys=Array.ConvertAll(list,f=>utf8.GetBytes(f.Name+(f is DirectoryInfo ? "/" : "")));
        Array.Sort(keys,list,Comparer<byte[]>.Create((a,b)=>a.AsSpan().SequenceCompareTo(b)));
    }else Array.Sort(list,(a,b)=>string.CompareOrdinal(a.Name,b.Name));
    foreach(var item in list){
        gate?.WaitOne();
        if((item.Attributes&FileAttributes.ReparsePoint)!=0){fail(item,"Skipped link");continue;}
        if(item is DirectoryInfo sub){
            foreach(var child in walk(sub))yield return child;
        }else yield return item;
    }
}
// A single traversal owns the ordered manifest. Only cache misses enter the worker pool.
IEnumerable<FileSystemInfo> pending(){
    if(previous==null){foreach(var f in walk(root))yield return f;yield break;}
    byte[] key=[], hash=[];
    long size=0,ticks=0;
    string kind="";
    void next(){
        int n=previous.ReadInt32();
        if(n==0){key=[];return;}
        if(n<0||n>200000)throw new IOException("Invalid cache record");
        size=previous.ReadInt64();ticks=previous.ReadInt64();
        kind=((char)previous.ReadByte()).ToString().ToLowerInvariant();
        hash=previous.ReadBytes(32); key=previous.ReadBytes(n);
        if(key.Length!=n||hash.Length!=32)throw new EndOfStreamException();
    }
    next();
    foreach(FileInfo f in walk(root)){
        var path=pathOf(f).Replace('\\','/');
        var current=utf8.GetBytes(path);
        while(key.Length!=0 && key.AsSpan().SequenceCompareTo(current)<0)next();
        if(key.Length!=0 && key.AsSpan().SequenceEqual(current) && size==f.Length && ticks==f.LastWriteTimeUtc.Ticks){
            send(path,size,ticks,hash,hashOnly(f)?"p":kind,"",[]);
            next();
        }else yield return f;
    }
}
void read(FileSystemInfo item){
    gate?.WaitOne();
    var f=(FileInfo)item;
    long len=f.Length, stamp=f.LastWriteTimeUtc.Ticks;
    var path=pathOf(f);
    var buf=ArrayPool<byte>.Shared.Rent((int)Math.Clamp(len,512,32L<<20));
    try{
        using var stream=new FileStream(f.FullName,FileMode.Open,FileAccess.Read,FileShare.Read,1,FileOptions.SequentialScan);
        byte[] hash; byte[] text=[]; string kind="B";
        if(stream.Length!=len)throw new IOException("File size changed");
        if(len<=buf.Length){
            var bytes=buf.AsSpan(0,(int)len);
            stream.ReadExactly(bytes);
            hash=SHA256.HashData(bytes);
            if(hashOnly(f))kind="P";
            else if(len>0){
                try{
                    bool le=bytes.StartsWith((ReadOnlySpan<byte>)[255,254]);
                    bool be=bytes.StartsWith((ReadOnlySpan<byte>)[254,255]);
                    if(le||be||(!bytes.Contains((byte)0)&&bytes[..Math.Min(bytes.Length,2048)].IndexOfAnyInRange((byte)1,(byte)7)<0)){
                        if(le||be){
                            var u=(le?unicode:unicodeBE).GetString(bytes[2..]);
                            if(u.Contains('\0'))throw new DecoderFallbackException();
                            bytes=utf8.GetBytes(u);
                        }else{
                            if(bytes.StartsWith((ReadOnlySpan<byte>)[0xef,0xbb,0xbf]))bytes=bytes[3..];
                            utf8.GetCharCount(bytes);
                        }
                        kind="T";
                        using var mem=new MemoryStream();
                        using(var z=new ZLibStream(mem,CompressionLevel.Fastest,true)){z.Write(bytes);}
                        text=mem.ToArray();
                    }
                }catch(DecoderFallbackException){kind="B";}
            }
        }else{
            hash=SHA256.HashData(stream);
            kind=hashOnly(f)?"P":"L";
        }
        send(path,len,stamp,hash,kind,"",text);
    }finally{ArrayPool<byte>.Shared.Return(buf);}
}
try{
    if(!root.Exists||root.Attributes.HasFlag(FileAttributes.ReparsePoint))return 3;
    if(census){
        long files=0,bytes=0,small=0,paths=0;
        using var sha=IncrementalHash.CreateHash(HashAlgorithmName.SHA256);
        foreach(FileInfo f in walk(root)){
            var key=utf8.GetBytes(pathOf(f));
            sha.AppendData(BitConverter.GetBytes(key.Length));sha.AppendData(key);
            sha.AppendData(BitConverter.GetBytes(f.Length));sha.AppendData(BitConverter.GetBytes(f.LastWriteTimeUtc.Ticks));
            files++;bytes+=f.Length;paths+=key.Length;
            if(f.Length<=33554432)small+=f.Length;
        }
        Console.WriteLine($"{files} {bytes} {small} {paths} {failed} {Convert.ToHexString(sha.GetHashAndReset())}");
        return 0;
    }
    Parallel.ForEach(Partitioner.Create(pending(),EnumerablePartitionerOptions.NoBuffering),
        new ParallelOptions {MaxDegreeOfParallelism=threads},item=>{
        try{read(item);}
        catch(Exception e) when(e is IOException or UnauthorizedAccessException or CryptographicException){
            fail(item,reason(e));
        }
    });
    pipe.Write(0);pipe.Flush();
    return 0;
}catch(Exception e){Console.Error.WriteLine(reason(e.GetBaseException()));return 1;}
