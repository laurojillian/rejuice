"""Build the separate Windows x64 release from the public source tree."""
from pathlib import Path
import os,subprocess,sys,shutil,hashlib,zipfile,importlib.metadata
PROJECT=Path(__file__).resolve().parents[1]
ROOT=PROJECT/'src'
WORK=ROOT.parent/'Build'
DEST=ROOT.parent/'Release'
DEST.mkdir(exist_ok=True)
OUT=WORK/'dist'/'Rejuice'
DOTNET=Path(shutil.which('dotnet')).resolve().parent
RELEASE='Rejuice-0.9.6'
ARCHIVE=DEST/(RELEASE+'-Portable-Win64.zip')
INSTALLER=DEST/(RELEASE+'-Setup-Win64.exe')
os.chdir(ROOT)

def build():
    (ROOT/'bin').mkdir(exist_ok=True)
    if not (DOTNET/'shared/Microsoft.NETCore.App/10.0.15').is_dir():
        raise RuntimeError('Install the .NET SDK specified in global.json first.')
    subprocess.run(['dotnet','build','Reader/RejuiceReader.csproj','-c','Release','-o',WORK/'reader','--nologo'],check=True)
    for name in ['RejuiceReader.dll','RejuiceReader.deps.json','RejuiceReader.runtimeconfig.json']:
        shutil.copy2(WORK/'reader'/name,ROOT/'bin'/name)
    if OUT.resolve()!=WORK.resolve()/'dist'/'Rejuice' or (OUT/'Data').exists():raise RuntimeError('Unsafe staging folder')
    args=[sys.executable,'-m','PyInstaller','--noconfirm','--windowed','--onedir','--noupx','--log-level=WARN',
          '--name','Rejuice','--version-file',str(ROOT/'Version.txt'),'--contents-directory','_rejuice','--icon',str(ROOT/'assets/rejuice/Rejuice.ico'),
          '--workpath',str(WORK/'work'),'--specpath',str(WORK),'--distpath',str(WORK/'dist')]
    resources=['balance.html','blueprint_sources.html','cosmetics.html','key_changes.html','loot.html','patch.html',
               'report.html','reward_list.html','studio.html','timeline.html','studio_cards.js','studio_files.js',
               'studio.js','patch_notes.js','report.js']
    for name in resources:args+=['--add-data',str(ROOT/name)+';.']
    dnd=Path(sys.prefix)/'Lib/site-packages/tkinterdnd2/tkdnd/win-x64'
    if {p.name for p in (ROOT/'bin').iterdir()}!={'RejuiceReader.dll','RejuiceReader.deps.json','RejuiceReader.runtimeconfig.json'}:raise ValueError('Unexpected reader files')
    # Never bundle arbitrary files from the developer's artwork directory.
    artwork=ROOT/'assets/rejuice'
    for name in ['Rejuice.ico','Rejuice.svg','Rejuice-Tray.svg','Logo-DarkBG.png','Ridgeline.png',
                 'Wordmark-DarkBG.svg','Tray.png','Wordmark-DarkBG.png',
                 *(f'PNG/Rejuice-{n}.png' for n in (16,20,24,28,32,36,40,48,64,96,128,256,512))]:
        args+=['--add-data',str(artwork/name)+';'+str(Path('assets/rejuice')/Path(name).parent)]
    for folder,dest in [(ROOT/'bin','bin'),(dnd,'tkinterdnd2/tkdnd/win-x64')]:
        args+=['--add-data',str(folder)+';'+dest]
    subprocess.run(args+[str(ROOT/'desktop.py')],check=True)
    rt=OUT/'_rejuice'/'runtime'
    rt.mkdir()
    for file in ('dotnet.exe','LICENSE.txt','ThirdPartyNotices.txt'):shutil.copy2(DOTNET/file,rt/file)
    for folder in ('host/fxr','shared/Microsoft.NETCore.App'):
        suffix=Path(folder)/'10.0.15'
        shutil.copytree(DOTNET/suffix,rt/suffix)
    lic=OUT/'Licenses'
    lic.mkdir()
    shutil.copy2(Path(sys.base_prefix)/'LICENSE.txt',lic/'Python.txt')
    for dist in ('pillow','tkinterdnd2','pyinstaller'):
        d=importlib.metadata.distribution(dist)
        for f in d.files:
            if f.name.lower() in ('license','copying.txt','license.txt','copying'):
                shutil.copy2(d.locate_file(f),lic/(dist+'-'+f.name+'.txt'))
    for lang in ('tk8.6',):
        shutil.copy2(Path(sys.base_prefix)/'tcl'/lang/'license.terms',lic/(lang+'.txt'))

    shutil.copy2(PROJECT/'LICENSE',lic/'GPL-3.0.txt')
    shutil.copy2(PROJECT/'THIRD_PARTY.md',lic/'THIRD_PARTY.md')
    for dist in ('pillow','tkinterdnd2','pyinstaller'):
        if not list(lic.glob(dist+'-*')):raise RuntimeError('Missing notice for '+dist)

def package():
    for name in ['README.md','Overview.md','Community-Beta.txt']:
        shutil.copy2(PROJECT/'docs'/name,OUT/name)
    files=[f for f in OUT.rglob('*') if f.is_file()]
    with zipfile.ZipFile(WORK/'portable.zip','w',zipfile.ZIP_DEFLATED,compresslevel=5) as z:
        for f in sorted(files):
            if f.is_symlink() or f.is_junction():raise ValueError(f)
            parts=f.relative_to(OUT).parts
            if any(k.lower() in ('private','data','raw_files','.git') for k in parts) or f.name.lower().startswith('.env') or parts[0] not in ('Rejuice.exe','_rejuice','Licenses','README.md','Overview.md','Community-Beta.txt') or f.suffix.lower() in ('.rjuice','.sqlite3','.db','.pdb','.py','.lnk','.key','.pem','.pfx','.sdf'):
                raise ValueError(f)
            z.write(f,f.relative_to(OUT))
    with zipfile.ZipFile(WORK/'portable.zip') as z:assert z.testzip() is None
    (WORK/'portable.zip').replace(ARCHIVE)
    digest=hashlib.sha256(ARCHIVE.read_bytes()).hexdigest()
    code=(PROJECT/'installer/Setup.cs').read_text('utf-8-sig').replace('__SHA__',digest)
    (WORK/'Setup.cs').write_text(code,'utf-8-sig')
    compiler=Path(os.environ['WINDIR'])/'Microsoft.NET/Framework64/v4.0.30319/csc.exe'
    subprocess.run([compiler,'/nologo','/target:winexe','/platform:x64','/optimize+','/win32icon:assets/rejuice/Rejuice.ico',
                    '/reference:System.IO.Compression.dll','/reference:System.IO.Compression.FileSystem.dll',
                    '/resource:assets/rejuice/Logo-DarkBG.png,logo.png','/resource:'+str(ARCHIVE)+',portable.zip','/out:'+str(INSTALLER),WORK/'Setup.cs'],check=True)
    lines=[hashlib.sha256(f.read_bytes()).hexdigest()+'  '+f.name+'\n' for f in (ARCHIVE,INSTALLER)]
    (DEST/'SHA256.txt').write_text(''.join(lines),encoding='ascii',newline='\n')
    print(''.join(lines))

if __name__=='__main__':
    if '--package-only' not in sys.argv:build()
    if '--build-only' not in sys.argv:package()
