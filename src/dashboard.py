"""Local desktop controls for performance, recovery and private workspace data."""
import os,threading,tkinter as tk,json
from tkinter import ttk,filedialog,messagebox,simpledialog
from pathlib import Path
import library,performance,engine

def popup(parent,title):
    from desktop import BG,MINT,panel,heading
    w=tk.Toplevel(parent,bg=BG)
    w.title('.rejuice   /   '+title)
    w.transient(parent)
    w.resizable(False,False)
    box=panel(w,BG,padx=22,pady=20)
    box.pack(fill='both',expand=True)
    heading(box,title,14,MINT,True).pack(anchor='w',pady=(0,12))
    w.bind('<Escape>',lambda e:w.destroy())
    w.grab_set()
    return w,box

def saved(parent,data,kind,values,apply):
    from desktop import button,heading,panel,FIELD,DIM,MINT,TEXT,BG
    w,b=popup(parent,'Scan profiles' if kind=='scan' else 'Saved search filters')
    heading(b,'Saved locally in your .rejuice workspace',10,DIM).pack(anchor='w')
    items=library.options(data,kind)
    view=tk.Listbox(b,height=7,width=50,bg=FIELD,fg=TEXT,selectbackground='#235349',selectforeground=MINT,
                    relief='flat',bd=0,highlightthickness=0,font=('Segoe UI',11),exportselection=False)
    view.pack(pady=12,fill='x')
    for key in items:view.insert('end',key)
    if items:view.selection_set(0)
    def save():
        name=simpledialog.askstring('Save locally','Name',parent=w)
        if not name or not name.strip():return
        name=name.strip()
        if name in items and not messagebox.askyesno('Update','Replace the existing settings?',parent=w):return
        try:library.save(data,kind,name,values())
        except Exception as e:messagebox.showerror('Save failed',engine.error_text(e),parent=w);return
        w.destroy()
    def choose(remove=False):
        if not view.curselection():return
        key=view.get(view.curselection()[0])
        if remove:
            if not messagebox.askyesno('Delete','Remove this preset?',parent=w):return
            library.save(data,kind,key,None)
            view.delete(view.curselection()[0])
            return
        apply(items[key])
        w.destroy()
    row=panel(b,BG);row.pack(fill='x')
    button(row,'Save current',save).pack(side='left')
    button(row,'Delete',lambda:choose(True)).pack(side='left',padx=6)
    button(row,'Apply',choose,True).pack(side='right')
    view.bind('<Double-1>',lambda e:choose())

class Dashboard:
    def tools(self,head,card):
        from desktop import button,heading,panel,BG,PANEL,FIELD,MINT,DIM,TEXT,BORDER
        self.workers=tk.IntVar(value=6)
        self.budget=tk.IntVar(value=1024)
        self.starred=tk.BooleanVar()
        self.query=tk.StringVar()
        self.task=''
        self.drop=False
        self.recovery=None
        self.notes=tk.StringVar()
        self.latest=tk.StringVar()
        ttk.Style(self.root).configure('Limit.TMenubutton',foreground=TEXT,background=FIELD,arrowcolor=MINT,relief='flat',padding=6)
        def action(parent,label,callback,side='left',primary=False):
            b=button(parent,label,callback,primary)
            b.configure(padx=10,pady=5)
            b.pack(side=side,padx=3)
            self.controls.append(b)
            return b
        action(head,'Workspace',self.workspace,'right')
        self.recover_button=action(head,'Recovery',self.recover,'right')
        action(head,'Profiles',self.profiles,'right')
        tools=panel(card)
        tools.pack(fill='x',pady=(10,0))
        for title,var,choices in [('Reader threads',self.workers,performance.WORKERS),('Scan budget · MiB',self.budget,performance.BUDGETS)]:
            heading(tools,title,9,DIM).pack(side='left',padx=(0,8))
            menu=ttk.Menubutton(tools,textvariable=var,style='Limit.TMenubutton',width=6)
            m=tk.Menu(menu,tearoff=False,bg=FIELD,fg=TEXT,activebackground=MINT,activeforeground=BG)
            for x in choices:m.add_radiobutton(label=x,value=x,variable=var)
            menu.configure(menu=m);menu.pack(side='left',padx=(0,15))
            self.controls.append(menu)
        action(tools,'Estimate size',lambda:self.start('estimate'),'right')
        action(tools,'Detect exports',self.detect_sources,'right')
        heading(tools,'',9,MINT,textvariable=self.notes).pack(side='left')
        def change(*args):
            threads=min(self.workers.get(),self.budget.get()//128,os.cpu_count() or 1)
            self.notes.set(f'{threads} active max')
        self.workers.trace_add('write',change);self.budget.trace_add('write',change);change()
        for v in self.paths:v.trace_add('write',lambda *a:self.space_hint.configure(text=''))
        for key,fn in [('<Control-p>',self.profiles),('<Control-r>',self.recover),('<Control-Return>',self.start),
                        ('<F6>',self.toggle_pause),('<Control-d>',self.favorite),('<Control-o>',self.detect_sources)]:
            self.root.bind(key,lambda e,fn=fn:fn())
        try:
            from tkinterdnd2 import TkinterDnD,DND_FILES
            TkinterDnD.require(self.root)
            for i,entry in enumerate(self.entries):
                entry.drop_target_register(DND_FILES)
                entry.dnd_bind('<<Drop>>',lambda event,i=i:self.drop_paths(self.root.tk.splitlist(event.data),i))
            self.drop=True
        except (ImportError,RuntimeError,tk.TclError):pass

    def history_tools(self,outer):
        from desktop import panel,heading,button,BG,MINT,FIELD,TEXT,DIM,BORDER
        row=panel(outer,BG);row.pack(fill='x',pady=(0,7))
        heading(row,'',10,DIM,textvariable=self.latest).pack(side='left')
        self.star_button=button(row,'☆  Favorite',self.favorite)
        self.star_button.configure(pady=3)
        self.star_button.pack(side='right')
        tk.Checkbutton(row,text='Favorites only',variable=self.starred,command=self.filter_history,selectcolor=FIELD,
            bg=BG,fg=MINT,activebackground=BG,activeforeground=TEXT,bd=0,highlightthickness=0).pack(side='right',padx=12)
        entry=tk.Entry(row,textvariable=self.query,bg=FIELD,fg=TEXT,insertbackground=MINT,relief='flat',
                        highlightcolor=MINT,highlightthickness=1,highlightbackground=BORDER,width=23,font=('Segoe UI',10))
        entry.pack(side='right',ipady=4)
        heading(row,'Filter history',9,DIM).pack(side='right',padx=9)
        self.root.bind('<Control-f>',lambda e:entry.focus_set())
        self.query.trace_add('write',lambda *a:self.filter_history())

    def favorite(self):
        if self.active or not self.tree.selection():return
        key=self.tree.selection()[0]
        library.save(self.data,'star',key,None if key in self.stars else True)
        self.refresh()
        if self.tree.exists(key):self.tree.selection_set(key)

    def profiles(self):
        if self.active:return
        def values():
            return dict(labels=[v.get() for v in self.labels],paths=[v.get() for v in self.paths],
                        mode=self.profile.get(),workers=self.workers.get(),budget=self.budget.get(),incremental=self.incremental.get())
        def apply(obj):
            self.use(obj['paths'],obj['labels'])
            self.profile.set(obj['mode']);self.workers.set(obj['workers']);self.budget.set(obj['budget'])
            self.incremental.set(obj['incremental'])
            self.status.set('Scan profile loaded.')
        saved(self.root,self.data,'scan',values,apply)

    def use(self,paths,labels=None,start=0):
        for i,path in enumerate(paths,start):
            p=Path(path)
            self.paths[i].set(str(p))
            self.labels[i].set(labels[i] if labels else (p.parent.name if p.name.lower()=='raw_files' else p.name))
        self.tail()

    def drop_paths(self,paths,index):
        if self.active or not 1<=len(paths)<=2:return 'refuse_drop'
        try:
            import catalog
            selected=[catalog.root_path(p) for p in paths]
            if len(selected)==1 and not (selected[0]/'raw_files').is_dir() and selected[0].name.casefold() not in ('raw_files','hunter') and not any(p.name.casefold()=='raw_files' for p in selected[0].parents):
                candidates=library.detect(selected[0])
                if candidates:selected=candidates[-2:]
            selected=[p.parent if p.name.casefold()=='hunter' and p.parent.name.casefold()=='raw_files' else p for p in selected]
            if self.profile.get()!='Game Files':selected=[p/'raw_files' if (p/'raw_files').is_dir() else p for p in selected]
            self.use(selected,start=index if len(selected)==1 else 0)
            self.status.set('Dropped folders loaded. Review A and B before scanning.')
            return 'copy'
        except Exception as exc:self.status.set(engine.error_text(exc));return 'refuse_drop'

    def detect_sources(self):
        if self.active:return
        source=filedialog.askdirectory(parent=self.root,title='Select the export location')
        if not source:return
        try:
            choices=library.detect(source)
            if not choices:raise ValueError('No raw_files folders found here. Browse a custom folder directly.')
            self.use(choices[-2:],start=int(len(choices)==1))
            self.status.set(f'Found {len(choices)} exports. Loaded the most recent folders by modification date. Check order and labels.')
        except Exception as e:self.status.set(engine.error_text(e))

    def toggle_pause(self):
        if not self.active or self.stop.wait(0):return
        paused=self.stop.running.is_set()
        self.stop.pause(paused)
        self.pause_button.configure(text='Resume' if paused else 'Pause')
        self.status.set('Paused · F6 to resume' if paused else 'Resuming …')

    def recover(self):
        if self.active:return
        from desktop import button,heading,FIELD,MINT,TEXT,DIM
        jobs=list(performance.jobs(self.data))
        if not jobs:
            self.status.set('No interrupted scans. Reopen Analysis to resume definition parsing.')
            return
        w,b=popup(self.root,'Interrupted Game Files scans')
        heading(b,'Resume checks both sources first. Changed exports require a new scan.',10,DIM).pack()
        view=tk.Listbox(b,width=72,height=7,bg=FIELD,fg=TEXT,selectbackground='#235349',selectforeground=MINT,exportselection=False)
        view.pack(pady=14)
        for j in jobs:
            folder=self.data/('.scan-'+j['id'])
            from datetime import datetime
            stamp=datetime.fromtimestamp(folder.stat().st_mtime).strftime('%Y-%m-%d  %H:%M')
            view.insert('end',stamp+'     '+' → '.join(j['labels'])+'    /    '+j['id'][:6])
        view.selection_set(0)
        def choose(remove):
            if not view.curselection():return
            j=jobs[view.curselection()[0]]
            if remove:
                if not messagebox.askyesno('Discard checkpoint','Permanently remove this incomplete checkpoint?',parent=w):return
                try:performance.discard(self.data,j['id'])
                except Exception as e:messagebox.showerror('Recovery',engine.error_text(e),parent=w);return
                w.destroy();self.refresh();return
            w.destroy()
            self.use(j['roots'],j['labels']);self.incremental.set(j['incremental']);self.profile.set('Game Files')
            self.start('scan',j['id'])
        button(b,'Discard',lambda:choose(True)).pack(side='left')
        button(b,'Resume scan',lambda:choose(False),True).pack(side='right')

    def workspace(self):
        if self.active:return
        from desktop import heading,button,DIM
        w,b=popup(self.root,'Local workspace')
        heading(b,str(self.data),10,DIM,wraplength=550).pack(anchor='w',pady=(0,10))
        def task(kind):
            if any(not i.closed for i in self.inspectors):
                messagebox.showinfo('Local workspace','Close the other .rejuice tools first.',parent=w);return
            try:
                if kind=='backup':
                    path=filedialog.asksaveasfilename(parent=w,defaultextension='.zip',initialfile='Rejuice-Backup.zip',title='Choose a new private ZIP')
                    if path:w.destroy();self.start(kind,Path(path))
                if kind=='restore':
                    path=filedialog.askopenfilename(parent=w,title='Choose a trusted .rejuice backup',filetypes=[('ZIP','*.zip')])
                    if not path:return
                    folder=filedialog.askdirectory(parent=w,title='Restore into a new subfolder here')
                    if folder:w.destroy();self.start(kind,(Path(path),Path(folder)))
                if kind=='open':
                    path=filedialog.askdirectory(parent=w,title='Select an existing .rejuice Data folder')
                    if path:
                        self.data=library.activate(path)
                        w.destroy();self.query.set('');self.starred.set(False);self.refresh();self.restore()
                        self.status.set('Active workspace · '+str(self.data))
                if kind=='diagnostics':
                    path=filedialog.asksaveasfilename(parent=w,defaultextension='.json',initialfile='Rejuice-Diagnostics.json')
                    if path:
                        Path(path).write_text(json.dumps(library.diagnostics(self.data),indent=2),'utf8')
                        w.destroy();self.status.set('Local diagnostics saved. No source names or paths included.')
            except Exception as e:messagebox.showerror('Workspace',engine.error_text(e),parent=self.root)
        for k,title in [('open','Open existing Data folder'),('backup','Back up workspace'),('restore','Restore trusted backup to a new folder'),('diagnostics','Save anonymous diagnostics locally')]:
            button(b,title,lambda k=k:task(k)).pack(fill='x',pady=3)
        heading(b,'Backups include local reports, paths, notes and indexed content. Keep them private.\nClose other .rejuice instances first. Active checkpoints stay in their original folder.',9,DIM).pack(pady=(14,0))
