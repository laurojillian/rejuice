""".rejuice Windows desktop launcher. Tk calls only happen on the main thread."""
import ctypes
import json
import os
from pathlib import Path
import queue
import subprocess
import threading
import tkinter as tk
import branding
from tkinter import ttk, messagebox
import engine,library,performance,dashboard
from update_ui import UpdateManager
from updates import VERSION

BG='#0b1118'
PANEL='#141f2b'
FIELD='#0e1620'
TEXT='#eef4f7'
MINT='#63e2c3'
DIM='#a4b7ca'
BORDER='#293948'
WARN='#ffb16e'

def panel(parent,bg=PANEL,**kw):
    return tk.Frame(parent,bg=bg,**kw)

def heading(parent,text,size=10,color=TEXT,bold=False,**kw):
    return tk.Label(parent,text=text,bg=parent['bg'],fg=color,anchor='w',bd=0,
                    font=('Segoe UI',size,'bold' if bold else 'normal'),**kw)

def button(parent,text,action,primary=False):
    return tk.Button(parent,text=text,command=action,bg=MINT if primary else '#223344',
        fg='#082722' if primary else TEXT,font=('Segoe UI',10,'bold' if primary else 'normal'),
        cursor='hand2',relief='flat',bd=0,padx=14,pady=7,activebackground='#a2f5de',
        activeforeground=BG,disabledforeground='#788898',highlightthickness=0)

class Window(dashboard.Dashboard):
    def __init__(self,root,data=engine.DATA,opener=None):
        self.root=root
        branding.window_icon(root)
        self.data=data
        self.opener=opener or os.startfile
        self.active=False
        self.closing=False
        self.events=queue.Queue()
        self.inspectors=[]
        self.controls=[]
        self.entries=[]
        self.labels=[tk.StringVar(value=s) for s in ('Before','After')]
        self.paths=[tk.StringVar(),tk.StringVar()]
        self.profile=tk.StringVar(value=engine.PROFILES[2])
        self.status=tk.StringVar(value='Ready  ·  Select two local export folders.')
        root.title('.rejuice   /   Game Files Inspector')
        root.configure(bg=BG)
        root.protocol('WM_DELETE_WINDOW',self.close)
        style=ttk.Style(root)
        style.theme_use('clam')
        style.configure('E.Horizontal.TProgressbar',troughcolor=FIELD,background=MINT,
                        bordercolor=FIELD,lightcolor=MINT,darkcolor=MINT,thickness=6)
        style.configure('Treeview',background=PANEL,foreground=TEXT,fieldbackground=PANEL,
                        borderwidth=0,bordercolor=BORDER,lightcolor=BORDER,darkcolor=BORDER,rowheight=32,font=('Segoe UI',10))
        style.map('Treeview',background=[('selected','#20433f')],foreground=[('selected',MINT)])
        style.configure('Treeview.Heading',background=FIELD,foreground=DIM,borderwidth=0,
                        padding=6,font=('Segoe UI',9,'bold'))
        style.map('Treeview.Heading',background=[('active',FIELD)])
        style.configure('Vertical.TScrollbar',background=BORDER,troughcolor=FIELD,arrowcolor=DIM,borderwidth=0)
        outer=panel(root,BG)
        outer.pack(fill='both',expand=True,padx=20,pady=12)
        head=panel(outer,BG)
        head.pack(fill='x',pady=(0,10))
        branding.lockup(head)
        heading(head,' /   '+('Community Beta' if VERSION.startswith('0.') else 'Release'),11,DIM).pack(side='left')
        heading(head,'●   LOCAL   /   '+VERSION,9,MINT,True).pack(side='left',padx=14)
        self.updates=UpdateManager(root,head,self.opener,engine.STATE if opener is None else data.parent)
        self.ridge=branding.Ridge(outer)
        self.ridge.pack(fill='x',pady=(0,9))
        card=panel(outer,padx=16,pady=9)
        card.pack(fill='x')
        title=panel(card)
        title.pack(fill='x',pady=(0,8))
        heading(title,'Compare exports',15,TEXT,True).pack(side='left')
        self.swap_button=button(title,'⇅   Swap A and B',self.swap)
        self.swap_button.pack(side='right')
        self.controls.append(self.swap_button)
        group=panel(card)
        group.pack(fill='x')
        group.columnconfigure(2,weight=1)
        for col,name in enumerate(('Side','Label','Export folder   /   raw_files or season')):
            heading(group,name,9,DIM).grid(row=0,column=col,sticky='w',padx=(0,12))
        for i in range(2):
            heading(group,'AB'[i],13,MINT,True).grid(row=i+1,column=0,sticky='w')
            for j,var in enumerate((self.labels[i],self.paths[i])):
                e=tk.Entry(group,textvariable=var,width=20 if not j else 34,relief='flat',
                        bg=FIELD,fg=TEXT,insertbackground=MINT,highlightthickness=1,
                        highlightbackground=BORDER,highlightcolor=MINT,disabledbackground=FIELD,
                        disabledforeground=DIM,font=('Segoe UI',10))
                e.grid(row=i+1,column=j+1,sticky='ew',ipady=7,padx=(0,9),pady=4)
                self.controls.append(e)
                if j:self.entries.append(e)
            browse=button(group,'Browse …',lambda i=i:self.choose(i))
            browse.grid(row=i+1,column=3,sticky='ew')
            self.controls.append(browse)
        self.tools(head,card)
        options=panel(card)
        options.pack(fill='x',pady=(12,3))
        heading(options,'Profile',10,DIM).pack(side='left',padx=(0,12))
        for name in engine.PROFILES:
            option=tk.Radiobutton(options,text=name,variable=self.profile,value=name,indicatoron=False,
                font=('Segoe UI',10),fg=TEXT,bg='#213040',selectcolor='#256154',relief='flat',
                padx=14,pady=6,bd=0,highlightthickness=0,activebackground='#264a52',activeforeground=TEXT,cursor='hand2')
            option.pack(side='left',padx=2)
            self.controls.append(option)
        self.incremental=tk.BooleanVar(value=True)
        self.reuse=tk.Checkbutton(title,text='Incremental · match path, size and time',variable=self.incremental,
            bg=PANEL,fg=MINT,activebackground=PANEL,activeforeground=TEXT,selectcolor=FIELD,
            font=('Segoe UI',10),cursor='hand2',bd=0,highlightthickness=0)
        self.reuse.pack(side='right',padx=15)
        self.controls.append(self.reuse)
        self.start_button=button(options,'Start comparison  →',self.start,True)
        self.start_button.pack(side='right')
        self.controls.append(self.start_button)
        self.cancel_button=button(options,'Cancel',self.cancel)
        self.cancel_button.pack(side='right',padx=8)
        self.cancel_button.configure(state='disabled')
        self.pause_button=button(options,'Pause',self.toggle_pause)
        self.pause_button.pack(side='right')
        self.pause_button.config(state='disabled')
        self.space_hint=heading(card,'',9,DIM)
        self.space_hint.pack(side='bottom',fill='x',pady=(5,0))
        self.hint=heading(card,'',9,DIM)
        self.hint.pack(fill='x',pady=(3,8))
        self.profile.trace_add('write',lambda *a:self.describe())
        self.describe()
        self.bar=ttk.Progressbar(card,maximum=100,style='E.Horizontal.TProgressbar')
        self.bar.pack(fill='x',pady=(4,6))
        self.statusline=heading(card,'',10,MINT,textvariable=self.status,wraplength=790)
        self.statusline.pack(fill='x')
        line=panel(outer,BG)
        line.pack(fill='x',pady=(11,6))
        heading(line,'History',13,TEXT,True).pack(side='left')
        self.open_button=button(line,'Open report  ↗',self.open_report)
        self.open_button.pack(side='right')
        self.analyze_button=button(line,'Analysis  ↗',self.open_analysis,True)
        self.analyze_button.pack(side='right',padx=4)
        self.md_button=button(line,'Findings.md',lambda:self.open_report('Findings.md'))
        self.md_button.pack(side='right',padx=8)
        self.load_button=button(line,'Reuse sources',self.restore)
        self.load_button.pack(side='right')
        self.versions_button=button(line,'Versions & storage',self.open_versions,True)
        self.versions_button.pack(side='right',padx=5)
        self.controls.append(self.versions_button)
        self.snapshots_button=button(line,'Snapshots',self.open_snapshots,True)
        self.snapshots_button.pack(side='right',padx=3)
        self.controls.append(self.snapshots_button)
        self.history_tools(outer)
        area=panel(outer)
        area.pack(fill='both',expand=True)
        self.tree=ttk.Treeview(area,columns=('time','names','type','findings'),height=4,show='headings',selectmode='browse')
        for col,name,width in [('time','Date and time',148),('names','Comparison',298),('type','Profile',155),('findings','Result',205)]:
            self.tree.heading(col,text=name,anchor='w')
            self.tree.column(col,width=width,minwidth=60,stretch=col in ('names','findings'))
        scroll=ttk.Scrollbar(area,orient='vertical',command=self.tree.yview)
        scroll.pack(side='right',fill='y')
        self.tree.configure(yscrollcommand=scroll.set)
        self.tree.pack(side='left',fill='both',expand=True)
        self.tree.bind('<<TreeviewSelect>>',self.selection)
        self.tree.bind('<Double-1>',lambda e:self.open_report())
        self.tree.bind('<Return>',lambda e:self.open_report())
        heading(outer,('Drop folders on A / B    ·    ' if self.drop else '')+'Ctrl+O   Detect    ·    Ctrl+P   Profiles    ·    Ctrl+Enter   Start    ·    F6   Pause    ·    Ctrl+R   Recovery    ·    Ctrl+D   Favorite',9,DIM).pack(fill='x',pady=(6,0))
        self.refresh()
        if self.records:
            self.status.set('Workspace connected   /   '+str(len(self.records))+' saved comparisons   ·   Select a row to inspect it.')
            self.restore()
            if not any(r['profile']==engine.PROFILES[2] for r in self.records.values()):
                self.profile.set(engine.PROFILES[2])
        self.root.update_idletasks()
        if root.winfo_reqheight()>root.winfo_screenheight()-95:
            self.ridge.config(height=48)
            root.update_idletasks()
        if root.winfo_reqheight()>root.winfo_screenheight()-60:
            self.ridge.pack_forget()
            root.update_idletasks()
        root.minsize(min(1030,root.winfo_screenwidth()-40),min(root.winfo_reqheight()-70,root.winfo_screenheight()-90))
        root.geometry(f"{min(max(1150,root.winfo_reqwidth()+10),root.winfo_screenwidth()-50)}x{min(root.winfo_reqheight()+24,root.winfo_screenheight()-90)}")
        self.tail()
        self.timer=self.root.after(80,self.poll)

    def describe(self):
        hints=('Compare Prototype layouts by field and follow attribute references.',
               'Compare Schematics and files directly in the item folder. Subfolders are excluded.',
               'Select raw_files or a season folder. Disable Incremental to hash every file, especially if timestamps were preserved.')
        if self.profile.get()==engine.PROFILES[2]:self.reuse.pack(side='right',padx=15)
        else:self.reuse.pack_forget()
        self.hint.config(text=hints[engine.PROFILES.index(self.profile.get())])
        self.estimate_space()

    def estimate_space(self):
        import vault,shutil
        estimate=''
        if self.profile.get()=='Game Files':
            for run in getattr(self,'records',{}).values():
                if run['profile']!='Game Files' or not vault.RUN.fullmatch(run['id']):continue
                path=self.data/run['id']
                try:
                    total=sum((path/file).stat().st_size for file in vault.INDEXES)
                    free=shutil.disk_usage(self.data).free
                    estimate='Last complete index pair   '+vault.size(total)+'   ·   Similar scan estimate only, plus temporary space   ·   Free   '+vault.size(free)
                    break
                except OSError:continue
        self.space_hint.configure(text=estimate)

    def selection(self,event=None):
        sel=self.tree.selection()
        self.ridge.show(self.records.get(sel[0]) if sel else None)
        self.star_button.configure(text='★  Unfavorite' if sel and sel[0] in self.stars else '☆  Favorite')
        full=bool(sel and self.records[sel[0]]['profile']==engine.PROFILES[2])
        self.analyze_button.config(state='normal' if full else 'disabled')
        self.open_button.configure(text='Search index  ↗' if full else 'Open report  ↗')

    def tail(self):
        for e in self.entries:e.xview_moveto(1)

    def choose(self,i):
        from folder_picker import FolderPicker
        path=FolderPicker(self.root,self.paths[i].get()).choose()
        if path:
            p=Path(path)
            self.paths[i].set(str(p))
            self.labels[i].set(p.parent.name if p.name.lower() in ('raw_files','models','images','materials','sounds') else p.name)
            self.tail()

    def swap(self):
        for a,b in (self.paths,self.labels):
            prev=a.get()
            a.set(b.get())
            b.set(prev)
        self.tail()

    def refresh(self):
        self.records={r['id']:r for r in engine.history(self.data)}
        self.estimate_space()
        self.stars=library.options(self.data,'star')
        jobs=list(performance.jobs(self.data))
        self.recover_button.configure(text=f'Recovery  ·  {len(jobs)}' if jobs else 'Recovery',fg=WARN if jobs else TEXT)
        self.filter_history()

    def filter_history(self):
        for i in self.tree.get_children():self.tree.delete(i)
        for rid,row in self.records.items():
            s=json.loads(row['summary'])
            title='  →  '.join(json.loads(row['labels']))
            if self.starred.get() and rid not in self.stars:continue
            if self.query.get().strip().casefold() not in (title+' '+row['profile']+' '+row['created']).casefold():continue
            if rid in self.stars:title='★  '+title
            info=f"{s['effects']} with value changes · {row['seconds']:.1f} s"
            if row['profile']==engine.PROFILES[2]:
                info=f"{sum(s['counts']):,} paths"
            if s['errors'] or s['ambiguous']:info='⚠ '+info
            self.tree.insert('', 'end',iid=rid,values=(row['created'][:19].replace('T','  '),title,row['profile'],info))
        visible=self.tree.get_children()
        self.latest.set(f'{len(visible)} of {len(self.records)} comparisons    ·    {len(self.stars)} favorites')
        if visible:self.tree.selection_set(visible[0])
        self.selection()
        for b in (self.open_button,self.md_button,self.load_button):
            b.configure(state='normal' if visible and not self.active else 'disabled')

    def restore(self):
        if self.active or not self.tree.selection():return
        record=self.records[self.tree.selection()[0]]
        for vars,key in [(self.labels,'labels'),(self.paths,'roots')]:
            for v,value in zip(vars,json.loads(record[key])):v.set(value)
        self.profile.set(record['profile'])
        self.tail()

    def open_snapshots(self):
        if self.active:return
        if hasattr(self,'snapshots') and not self.snapshots.closed:
            self.snapshots.root.deiconify()
            self.snapshots.root.lift()
            return
        from snapshot_ui import Snapshots
        self.snapshots=Snapshots(self)
        self.inspectors=[i for i in self.inspectors if not i.closed]+[self.snapshots]

    def open_versions(self):
        if self.active:return
        if hasattr(self,'versions') and not self.versions.closed:
            self.versions.root.deiconify()
            self.versions.root.lift()
            return
        from versions_ui import Versions
        self.versions=Versions(self.root,self.data,self.opener)
        self.inspectors=[i for i in self.inspectors if not i.closed]+[self.versions]

    def packed(self):
        p=self.data/self.tree.selection()[0]
        if (p/'ECHO-Indexes.zip').is_file():
            self.open_versions()
            self.versions.tab('Index storage')
            self.versions.runs.selection_set(p.name)
            self.versions.message('Restore these indexes to use Search or Analysis.',True)
            return True
        return False

    def open_analysis(self):
        if not self.tree.selection() or self.active and self.task in ('backup','restore'):return
        if self.packed():return
        from analysis_window import Analysis
        try:
            self.analysis=Analysis(self.root,self.data/self.tree.selection()[0],self.opener)
            self.inspectors=[i for i in self.inspectors if not i.closed]+[self.analysis]
        except Exception as e:
            messagebox.showerror('Open analysis',engine.error_text(e),parent=self.root)

    def open_report(self,name='Rejuice.html'):
        if not self.tree.selection() or self.active and self.task in ('backup','restore'):return
        path=self.data/self.tree.selection()[0]/name
        try:
            if name=='Rejuice.html' and self.records[self.tree.selection()[0]]['profile']==engine.PROFILES[2]:
                if self.packed():return
                from inspector import Inspector
                self.inspector=Inspector(self.root,path.parent,self.opener)
                self.inspectors=[i for i in self.inspectors if not i.closed]+[self.inspector]
                return
            if name=='Rejuice.html':path=engine.report_path(path.parent)
            if not path.is_file():raise OSError(f"Report missing · {path}")
            try:
                self.opener(str(path))
            except OSError:
                if name!='Findings.md':raise
                subprocess.Popen(['notepad.exe',str(path)])
        except Exception as e:
            messagebox.showerror("Could not open file",engine.error_text(e),parent=self.root)

    def start(self,task='scan',arg=None):
        if self.active:return
        if task=='estimate' and self.profile.get()!='Game Files':
            self.status.set('Size estimates are available for the Game Files profile.')
            return
        if task in ('scan','estimate') and self.profile.get()==engine.PROFILES[2]:
            for path in self.paths:
                chosen=Path(path.get().strip())
                if not chosen.is_absolute() or str(chosen).startswith(('\\\\','//')):continue
                import catalog
                if chosen.name.lower() in ('sdf','sdf_streaming'):
                    self.statusline.config(fg=WARN)
                    self.status.set(catalog.ARCHIVE_NOTICE)
                    return
        if task=='scan' and not arg and self.profile.get()=='Game Files':
            mismatch=library.coverage([Path(v.get().strip()) for v in self.paths])
            if mismatch and not messagebox.askyesno('Different export coverage',mismatch+'\n\nMissing folders can appear as additions or removals. Compare anyway?',parent=self.root):
                self.status.set('Check both export folders before comparing.')
                return
        self.active=True
        self.task=task
        self.stop=performance.Control(self.workers.get(),self.budget.get(),arg if task=='scan' else None)
        self.pause_button.configure(state='normal',text='Pause')
        self.bar['value']=0
        self.statusline.config(fg=MINT)
        self.status.set('Starting '+task+' …')
        for c in self.controls+[self.load_button]:c.configure(state='disabled')
        self.cancel_button.config(state='normal')
        roots=[p.get().strip() for p in self.paths]
        labels=[v.get().strip() for v in self.labels]
        profile=self.profile.get()
        use_cache=self.incremental.get()
        def worker():
            try:
                def update(n,s):
                    if task=='scan' and profile=='Game Files':n=performance.weighted(n,use_cache)
                    self.events.put(('progress',(n,s)))
                if task=='estimate':
                    counts=performance.inventory(roots,self.stop,update)
                    self.events.put(('estimate',performance.forecast(counts,self.data)))
                    return
                if task in ('backup','restore'):
                    dest=library.backup(self.data,arg,self.stop,update) if task=='backup' else library.restore(*arg,self.stop,update)
                    self.events.put((task,dest))
                    return
                result=engine.run(roots,labels,profile,self.stop,update,self.data,incremental=use_cache)
                self.events.put(('done',result))
            except engine.Cancelled:
                self.events.put(('cancel','Canceled. Use Recovery to resume.' if self.stop.job else 'Canceled. Previous comparisons are unchanged.'))
            except Exception as e:
                self.events.put(('error',engine.error_text(e)))
        threading.Thread(target=worker,daemon=False).start()

    def poll(self):
        while not self.events.empty():
            kind,value=self.events.get_nowait()
            if kind=='progress':
                n,s=value
                self.bar['value']=n
                if self.stop.running.is_set() and not self.stop.wait(0):
                    if ' peak · ' in s:self.space_hint.configure(text=s)
                    self.status.set(s+(self.stop.eta(n) if self.task!='estimate' else ''))
                continue
            self.active=False
            if self.closing:
                self.root.destroy()
                return
            for c in self.controls:c.configure(state='normal')
            self.cancel_button.config(state='disabled')
            self.pause_button.config(state='disabled',text='Pause')
            if kind=='done':
                self.starred.set(False);self.query.set('')
            self.refresh()
            if kind=='estimate':
                self.space_hint.configure(text=performance.summary(value))
                self.status.set('Estimated peak exceeds available space.' if value['peak']>value['free'] else 'Estimate ready. Actual usage depends on text content and duplicates.')
                self.bar['value']=0
                continue
            if kind in ('backup','restore'):
                self.status.set('Verified '+kind+' · '+str(value))
                self.bar['value']=100
                if kind=='restore' and messagebox.askyesno('Restore complete','Open the restored workspace? The current folder will stay intact.',parent=self.root):
                    try:
                        self.data=library.activate(value)
                        self.query.set('');self.starred.set(False);self.refresh();self.restore()
                    except Exception as e:self.status.set(engine.error_text(e))
                continue
            if kind=='done':
                s=value['stats']
                extra=f" · {s['errors']} errors · {s['ambiguous']} ambiguous" if s['errors'] or s['ambiguous'] else ''
                self.statusline.config(fg=WARN if extra else MINT)
                tip='Open the index from History' if value['profile']==engine.PROFILES[2] else f"{s['fields']} effect fields · Open report"
                if s.get('reuse'):
                    tip=f"{sum(v['files'] for v in s['reuse']):,} files reused · Open Analysis"
                self.status.set(f"Completed in {value['seconds']:.1f} s  ·  {s['counts'][1]} files changed{extra}  ·  {tip}.")
            else:
                self.bar['value']=0
                self.statusline.config(fg=WARN)
                self.status.set(value)
        self.timer=self.root.after(80,self.poll)

    def cancel(self):
        if self.active:
            self.stop.set()
            self.cancel_button.configure(state='disabled')
            self.status.set('Cancellation requested …')

    def close(self):
        self.updates.shutdown()
        for inspector in self.inspectors:
            if not inspector.closed:inspector.close()
        if self.active:
            self.closing=True
            self.cancel()
        else:
            self.root.after_cancel(self.timer)
            self.root.destroy()

def main():
    if os.name=='nt':ctypes.windll.user32.SetProcessDPIAware()
    branding.app_id()
    import sys
    if '--self-test' in sys.argv:
        import selfcheck
        raise SystemExit(selfcheck.run(Window))
    root=tk.Tk()
    try:
        try: workspace=library.active()
        except ValueError as err:
            from tkinter import filedialog
            root.withdraw()
            if not messagebox.askokcancel('Workspace unavailable',str(err),parent=root):
                root.destroy()
                return
            path=filedialog.askdirectory(parent=root,title='Reconnect an existing Data folder',mustexist=True)
            if not path:
                root.destroy()
                return
            workspace=library.activate(path)
            root.deiconify()
        ui=Window(root,data=workspace)
        ui.updates.start()
        if '--versions' in sys.argv:root.after(100,ui.open_versions)
        elif '--search' in sys.argv or '--analysis' in sys.argv:
            rid=next((k for k,v in ui.records.items() if v['profile']==engine.PROFILES[2]),None)
            if rid:
                ui.tree.selection_set(rid)
                ui.tree.see(rid)
                root.after(100,ui.open_analysis if '--analysis' in sys.argv else ui.open_report)
            else:
                ui.profile.set(engine.PROFILES[2])
                ui.status.set('No Game Files index yet. Choose two local folders and start a comparison.')
        root.mainloop()
    except Exception as e:
        messagebox.showerror('.rejuice · Startup failed',engine.error_text(e),parent=root)
        root.destroy()
        raise

if __name__=='__main__':main()
