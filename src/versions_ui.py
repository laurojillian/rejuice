"""Local version manager. All long operations have an independent worker connection."""
import os,queue,shutil,threading,tkinter as tk
from tkinter import ttk,messagebox,filedialog
from pathlib import Path
import branding,engine,vault,timeline
from desktop import panel,heading,button,BG,PANEL,FIELD,MINT,TEXT,DIM,WARN

def tree(p,cols,height=5):
    shell=panel(p)
    shell.pack(fill='both',expand=True,pady=8)
    t=ttk.Treeview(shell,columns=[name for name,w in cols],show='headings',selectmode='browse',height=height)
    for name,w in cols:
        t.heading(name,text=name,anchor='w')
        t.column(name,width=w,minwidth=38)
    scrollbar=ttk.Scrollbar(shell,command=t.yview)
    scrollbar.pack(side='right',fill='y')
    t.configure(yscrollcommand=scrollbar.set)
    t.pack(fill='both',expand=True)
    return t

def entry(p,w):
    e=tk.Entry(p,width=w,bg=FIELD,fg=TEXT,insertbackground=MINT,font=('Segoe UI',10),relief='flat')
    e.pack(side='left',padx=5,ipady=6)
    return e

def combo(p,vals,w):
    e=ttk.Combobox(p,width=w,values=vals,state='readonly')
    e.current(0)
    e.pack(side='left',padx=4,ipady=3)
    return e

def put(widget,value):
    widget.delete(0,'end')
    widget.insert(0,value)

def selected(t):
    return next(iter(t.selection()),'')

class Versions:
    def __init__(self,parent,data,opener):
        self.data=Path(data)
        self.opener=opener
        self.closed=self.busy=False
        self.stop=threading.Event()
        self.buttons=[]
        self.q=queue.Queue()
        self.root=w=tk.Toplevel(parent)
        branding.window_icon(w)
        w.title('.rejuice 0.9.2   /   Versions & storage')
        w.configure(bg=BG)
        w.geometry(f'{min(w.winfo_screenwidth()-60,1120)}x{min(w.winfo_screenheight()-90,755)}')
        w.minsize(min(935,w.winfo_screenwidth()-60),min(600,w.winfo_screenheight()-90))
        w.protocol('WM_DELETE_WINDOW',self.close)
        outer=panel(w,BG,padx=19,pady=17)
        outer.pack(fill='both',expand=True)
        top=panel(outer,BG);top.pack(fill='x')
        branding.logo(top)
        heading(top,'.rejuice    /    VERSIONS & STORAGE',13,MINT,True).pack(side='left')
        self.open_button=self.action(top,'Open timeline  ↗',self.open,True,'right')
        self.action(top,'Sync snapshots',lambda:self.sync(False),False,'right')
        self.info=heading(outer,'',10,TEXT)
        self.info.pack(fill='x',pady=(12,7))
        self.usage=heading(outer,'',9,DIM)
        self.usage.pack(fill='x',pady=(0,12))
        row=panel(outer,BG);row.pack(fill='x')
        self.tabs={}
        self.pages={}
        for name in ['Snapshots','Index storage','Saved originals','Watch rules']:
            self.tabs[name]=button(row,name,lambda s=name:self.tab(s))
            self.tabs[name].pack(side='left',padx=(0,4))
            self.pages[name]=panel(outer,padx=13,pady=12)
        foot=panel(outer,BG);foot.pack(side='bottom',fill='x',pady=(10,0))
        self.cancel=button(foot,'Cancel',self.stop.set);self.cancel.pack(side='right')
        self.cancel.configure(state='disabled')
        self.note=heading(foot,'',10,MINT,wraplength=790);self.note.pack(side='left',fill='x',expand=True)
        p=self.pages['Snapshots']
        self.hint(p,'Timeline order runs from top to bottom. Select a version to edit it. Hidden snapshots stay on disk.')
        self.snaps=tree(p,[('#',34),('Version',220),('Stage',80),('Season',76),('Files',95),('Export size',108),('Runs',52),('Visibility',90)])
        self.snaps.bind('<<TreeviewSelect>>',self.load)
        row=self.row(p)
        heading(row,'Label',9,DIM).pack(side='left')
        self.label=entry(row,26)
        self.stage=combo(row,vault.TYPES,9)
        heading(row,'Season',9,DIM).pack(side='left')
        self.season=entry(row,9)
        self.hidden=tk.BooleanVar(value=False)
        tk.Checkbutton(row,text='Hide',variable=self.hidden,bg=PANEL,fg=TEXT,selectcolor=FIELD,activebackground=PANEL,activeforeground=MINT).pack(side='left')
        self.action(row,'Save',self.save,True)
        self.action(row,'↑ Earlier',lambda:self.shift(-1))
        self.action(row,'↓ Later',lambda:self.shift(1))
        self.hint(p,'PTS, Live and Hotfix are suggested from labels. Edit the stage if the label is ambiguous. Original scan labels stay intact.')
        p=self.pages['Index storage']
        self.hint(p,'Pack older comparisons to reclaim disk space. Restoring is required for file search, Analysis and incremental reuse.')
        self.runs=tree(p,[('Comparison ID',195),('Labels',280),('State',120),('Active indexes',120),('Archive',104)])
        self.runs.bind('<<TreeviewSelect>>',self.estimate)
        self.forecast=heading(p,'',9,MINT);self.forecast.pack(fill='x')
        row=self.row(p)
        self.action(row,'Pack indexes',self.pack)
        self.action(row,'Restore indexes',self.restore,True)
        self.action(row,'Compact version store',self.compact)
        self.hint(p,'Only the two SQLite indexes are packed. The timeline, exported reports, notes and original export folders remain available.')
        p=self.pages['Saved originals']
        self.hint(p,'Preserve selected source files before removing a Hunter export. Choose a snapshot on the Snapshots tab first.')
        self.which=heading(p,'',10,MINT);self.which.pack(fill='x',pady=4)
        self.saved=tree(p,[('Version',165),('Original relative path',485),('Size',94),('Stored',94)])
        row=self.row(p)
        self.action(row,'Keep original…',self.keep,True)
        self.action(row,'Save copy as…',self.export)
        self.action(row,'Forget stored copy',self.forget)
        self.hint(p,'Up to 64 MiB per file. SHA-256 must match the selected snapshot. Identical originals share one compressed copy.')
        p=self.pages['Watch rules']
        self.hint(p,'Use Exact file for an indexed relative path, including binary assets. Category is exact. Other rules match fragments.')
        self.rules=tree(p,[('Match',155),('Pattern',620)])
        row=self.row(p)
        self.kind=combo(row,timeline.RULES,11)
        self.pattern=entry(row,40)
        self.action(row,'Add rule',self.add,True)
        self.action(row,'Remove',self.remove)
        self.hint(p,'Existing watched definitions from Analysis are included automatically. Open the timeline to refresh all matches.')
        self.tab('Snapshots')
        self.refresh()
        self.message('Open the timeline to sync completed analyses. First import may take a moment.')

    def row(self,p):
        row=panel(p)
        row.pack(fill='x',pady=7)
        return row

    def hint(self,p,t):
        heading(p,t,9,DIM,wraplength=890).pack(fill='x',pady=4)

    def action(self,p,t,fn,primary=False,side='left'):
        b=button(p,t,fn,primary);b.pack(side=side,padx=3)
        self.buttons.append(b)
        return b

    def tab(self,name):
        for k,w in self.pages.items():
            w.pack_forget()
            self.tabs[k].config(bg='#205247' if k==name else '#223344',fg=MINT if k==name else TEXT)
        self.pages[name].pack(fill='both',expand=True,pady=(5,0))

    def message(self,t,error=False):
        self.note.config(text=t,fg=WARN if error else MINT)

    def fill(self,t,rows):
        last=selected(t)
        t.delete(*t.get_children())
        for i,row in rows:t.insert('','end',iid=str(i),values=row)
        if t.get_children():
            pick=last if last and t.exists(last) else t.get_children()[0]
            t.selection_set(pick);t.see(pick)

    def refresh(self):
        items=vault.disk(self.data)
        self.records={r['id']:r for r in items}
        self.fill(self.runs,[(r['id'],[r['id'],r['labels'],r['state'],vault.size(r['active']),vault.size(r['packed'])]) for r in items])
        with vault.connect(self.data) as db:
            self.versions={str(s['id']):s for s in vault.snapshots(db,True)}
            self.fill(self.snaps,[(key,[s['pos'],s['label'],s['stage'],s['season'],f"{s['files']:,}",vault.size(s['bytes']),s['uses'],
                  'Hidden' if s['hidden'] else 'Visible']) for key,s in self.versions.items()])
            self.fill(self.rules,[(i,[k,p]) for i,k,p in db.execute('select * from rules')])
            self.copies={str(i):(sid,path) for i,sid,path in db.execute('select rowid,snap,path from kept')}
            self.fill(self.saved,[(i,[self.versions[str(sid)]['label'],path,vault.size(n),vault.size(m)]) for i,sid,path,n,m in
                db.execute('select k.rowid,k.snap,k.path,o.bytes,length(o.body) from kept k join originals o on k.sha=o.sha')])
            st=vault.stats(db)
        self.info.configure(text=f"{len(self.versions)} snapshots    /    {st['pools']} unique exports    /    {st['texts']:,} shared texts    /    {vault.size((self.data/vault.NAME).stat().st_size)} version database")
        self.usage.configure(text=f"Indexes   {vault.size(sum(r['active'] for r in items))}      Archives   {vault.size(sum(r['packed'] for r in items))}      Duplicate text avoided   {vault.size(st['reused'])}      Free on drive   {vault.size(shutil.disk_usage(self.data).free)}")
        self.load();self.estimate()

    def estimate(self,*_):
        r=self.records.get(selected(self.runs))
        if not r:return
        need=r['active']+32*vault.MIB
        if r['packed']:
            import zipfile
            try:
                with zipfile.ZipFile(self.data/r['id']/vault.PACK) as z:need=sum(z.getinfo(f).file_size for f in vault.INDEXES)+32*vault.MIB
            except (OSError,ValueError,KeyError,zipfile.BadZipFile):
                self.forecast.config(text='Unreadable archive. Check the original comparison.');return
        self.forecast.config(text=('Restore' if r['packed'] else 'Pack')+' · Reserve '+vault.size(need)+' temporary disk space.')

    def load(self,*_):
        s=self.versions.get(selected(self.snaps))
        if not s:
            self.which.config(text='No snapshot selected');return
        put(self.label,s['label']);put(self.season,s['season']);self.stage.set(s['stage']);self.hidden.set(bool(s['hidden']))
        self.which.config(text='Selected snapshot · '+s['label'])

    def change(self,fn):
        try:
            with vault.connect(self.data) as db:fn(db)
            self.refresh();self.message('Saved locally. Open the timeline to refresh the report.')
        except Exception as e:self.message(engine.error_text(e),True)

    def save(self):
        sid=selected(self.snaps)
        if sid:self.change(lambda db:vault.edit(db,sid,self.label.get(),self.stage.get(),self.season.get(),self.hidden.get()))

    def shift(self,n):
        sid=selected(self.snaps)
        if sid:self.change(lambda db:vault.move(db,int(sid),n))

    def add(self):
        self.change(lambda db:timeline.rule(db,self.kind.get(),self.pattern.get()))

    def remove(self):
        if selected(self.rules):
            def delete(db):
                with db:db.execute('delete from rules where id=?',(selected(self.rules),))
            self.change(delete)

    def keep(self):
        sid=selected(self.snaps)
        if not sid:return self.message('Select a snapshot first.',True)
        with vault.connect(self.data) as db:root=db.execute('select root from sources where snap=? order by run desc',(sid,)).fetchone()[0]
        names=filedialog.askopenfilenames(parent=self.root,title='Keep verified originals',initialdir=root)
        if names:
            def task(progress):
                with vault.connect(self.data) as db:
                    for n in names:
                        progress('Checking '+Path(n).name)
                        vault.retain(db,self.data,sid,n,self.stop)
                return 'Stored and verified '+str(len(names))+' file(s).'
            self.start(task)

    def export(self):
        key=selected(self.saved)
        if not key:return
        sid,path=self.copies[key]
        dest=filedialog.asksaveasfilename(parent=self.root,title='Save as a new file',initialfile=Path(path).name)
        if dest:self.change(lambda db:vault.recover(db,sid,path,dest))

    def forget(self):
        key=selected(self.saved)
        if key and messagebox.askyesno('Forget stored copy','Remove the selected archived copy? The original export will not be touched.',parent=self.root):
            self.change(lambda db:vault.forget(db,*self.copies[key]))

    def compact(self):
        self.start(lambda progress:vault.compact(self.data))
        self.cancel.config(state='disabled')

    def pack(self):
        rid=selected(self.runs)
        if not rid:return
        if messagebox.askyesno('Pack indexes',f'Replace the two active indexes for {rid} with a verified ZIP archive? Close its open windows first. Search and Analysis will require a restore.',parent=self.root):
            self.start(lambda progress:vault.pack(self.data,rid,self.stop,progress))

    def restore(self):
        rid=selected(self.runs)
        if rid:self.start(lambda progress:vault.restore(self.data,rid,self.stop,progress))

    def open(self):
        self.sync(True)

    def sync(self,show):
        def task(progress):
            count=vault.sync(self.data,self.stop,progress)
            if show:return timeline.write(self.data,self.stop,progress)
            return f'{count} new comparison(s) synchronized. Open Analysis first for any missing scans.'
        self.start(task)

    def start(self,fn):
        if self.busy:return
        self.busy=True;self.stop.clear()
        for b in self.buttons:b.config(state='disabled')
        self.cancel.config(state='normal')
        self.message('Working locally…')
        def run():
            try:self.q.put(('done',fn(lambda msg:self.q.put(('progress',msg)))))
            except Exception as e:self.q.put(('error',engine.error_text(e)))
        self.thread=threading.Thread(target=run,daemon=False)
        self.thread.start()
        self.timer=self.root.after(70,self.poll)

    def poll(self):
        if self.closed:return
        while not self.q.empty():
            kind,v=self.q.get_nowait()
            if kind=='progress':self.message(v);continue
            self.busy=False
            for b in self.buttons:b.config(state='normal')
            self.cancel.config(state='disabled')
            try:
                self.refresh()
                if kind=='error':self.message(v,True)
                elif isinstance(v,tuple):
                    self.opener(v[0]);self.message(f'Offline timeline ready · {v[1]} watched change'+('' if v[1]==1 else 's')+' in the latest step.')
                else:self.message(v if isinstance(v,str) else 'Storage updated.')
            except Exception as e:self.message(engine.error_text(e),True)
            return
        self.timer=self.root.after(70,self.poll)

    def close(self):
        if self.closed:return
        self.closed=True
        if self.busy:self.stop.set();self.root.after_cancel(self.timer)
        self.root.destroy()
