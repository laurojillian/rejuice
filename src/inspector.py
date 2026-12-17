"""Offline desktop search. SQLite and text comparison stay outside the Tk event loop."""
from pathlib import Path
from engine import error_text,check,report_path
import threading,queue,time,json,sqlite3
import tkinter as tk
import branding
from tkinter import ttk,messagebox
from desktop import panel,heading,button,BG,TEXT,MINT,DIM,BORDER,FIELD,PANEL,WARN
from lookup import Query,lookup,page,export,connection,MODES,SCOPES,FILTERS,PAGE,KINDS,STATES,Cancelled
from viewer import Evidence,LINES
from insights import metadata
import file_chart

def fmt(n):return f'{n:,}'

def session(path,jobs,out,stop):
    dbctx=db=None
    chart_types={}
    def progress(s):out.put(('progress',s))
    try:
        while True:
            job,arg=jobs.get()
            if job=='quit':break
            started=time.monotonic()
            try:
                if job=='search':
                    if db:dbctx.__exit__(None,None,None)
                    db=None
                    dbctx=connection(path,stop)
                    db=dbctx.__enter__()
                    q=arg
                    total=lookup(db,q,stop,progress)
                    result=(q,total,0,page(db,0),time.monotonic()-started)
                elif job=='page':
                    result=(q,total,arg,page(db,arg),None)
                elif job=='detail':
                    result=Evidence(db,arg[0],q,stop,arg[1]) if isinstance(arg,tuple) else Evidence(db,arg,q,stop)
                elif job in ('chart','full_chart'):
                    result=file_chart.prepare(path.parent,db,arg[0],stop,job=='full_chart',*arg[1:],cache=chart_types)
                    check(stop)
                elif job=='export':
                    result=export(db,path.parent,q,stop,progress)
                out.put((job,result))
            except Cancelled:out.put(('cancel',job))
            except Exception as e:out.put(('error',(job,error_text(e))))
    finally:
        if db:dbctx.__exit__(None,None,None)

def entry(parent,var,width):
    return tk.Entry(parent,textvariable=var,width=width,font=('Segoe UI',11),fg=TEXT,bg=FIELD,
                    insertbackground=MINT,relief='flat',highlightbackground=BORDER,
                    highlightthickness=1,highlightcolor=MINT,selectbackground='#296a65')

def combo(parent,var,values,width,editable=False):
    return ttk.Combobox(parent,textvariable=var,width=width,values=values,
        state='normal' if editable else 'readonly',font=('Segoe UI',10),style='Rejuice.TCombobox')

class Inspector:
    def __init__(self,parent,folder,opener,initial_query=None):
        self.children=[]
        self.folder=Path(folder)
        self.opener=opener
        self.path=self.folder/'Index.sqlite3'
        self.stop=threading.Event()
        with connection(self.path,self.stop) as db:
            self.meta=metadata(db)
        self.jobs=queue.Queue()
        self.out=queue.Queue()
        self.worker=threading.Thread(target=session,args=(self.path,self.jobs,self.out,self.stop),daemon=True)
        self.worker.start()
        self.busy=False
        self.closed=False
        self.rows=[]
        self.page=0
        self.total=0
        self.trail=[]
        self.query=None
        self.pending=None
        self.ev=None
        self.chart=None
        self.focus=0
        self.root=w=tk.Toplevel(parent)
        branding.window_icon(w)
        w.configure(bg=BG)
        w.protocol('WM_DELETE_WINDOW',self.close)
        w.title('.rejuice 0.9.5   /   Game Files   ·   '+' → '.join(self.meta['labels']))
        sw,sh=w.winfo_screenwidth(),w.winfo_screenheight()
        w.geometry(f'{min(1480,sw-66)}x{min(925,sh-95)}')
        w.minsize(min(1060,sw-66),min(645,sh-95))
        style=ttk.Style(w)
        style.configure('Rejuice.TCombobox',fieldbackground=FIELD,foreground=TEXT,background=BORDER,
            bordercolor=BORDER,arrowcolor=MINT,padding=6,lightcolor=BORDER,darkcolor=BORDER)
        style.map('Rejuice.TCombobox',fieldbackground=[('readonly',FIELD)],foreground=[('readonly',TEXT)],
                  selectbackground=[('readonly',FIELD)],selectforeground=[('readonly',TEXT)])
        style.configure('Rejuice.Treeview',font=('Segoe UI',10),rowheight=29)
        body=panel(w,BG,padx=18,pady=14)
        body.pack(fill='both',expand=True)
        top=panel(body,BG)
        top.pack(fill='x',pady=(0,12))
        branding.logo(top)
        heading(top,'.rejuice    /    GAME FILES',12,MINT,True).pack(side='left')
        button(top,'Overview  ↗',lambda:opener(str(report_path(self.folder)))).pack(side='right')
        self.save=button(top,'Export JSON',self.save_hits)
        self.save.pack(side='right',padx=8)
        button(top,'Analysis  ↗',self.analyze,True).pack(side='right',padx=4)
        self.back=button(top,'← Back',self.return_to)
        self.back.pack(side='right')
        heading(top,'   ·   '+'  →  '.join(self.meta['labels']),11,TEXT).pack(side='left',padx=7)
        stats=self.meta['stats']
        counts=stats['counts']
        menu=panel(body,BG)
        menu.pack(fill='x',pady=(0,10))
        self.tiles={}
        for i in [0,3,5,4,2,6]:
            name=FILTERS[i]
            n=sum(counts) if i==0 else counts[i-2]
            b=button(menu,f'{name}   {fmt(n)}',lambda i=i:self.pick_filter(i))
            b.pack(side='left',fill='x',expand=True,padx=(0,5 if i!=6 else 0))
            self.tiles[name]=b
        filters=panel(body,PANEL,padx=10,pady=8)
        filters.pack(fill='x')
        self.term=tk.StringVar()
        self.mode=tk.StringVar(value=MODES[0])
        self.state=tk.StringVar(value=FILTERS[0])
        self.suffix=tk.StringVar()
        self.scope=tk.StringVar(value=SCOPES[0])
        self.pathvar=tk.StringVar()
        filters.columnconfigure(1,weight=1)
        self.modebox=combo(filters,self.mode,MODES,13)
        self.modebox.grid(row=0,column=0,sticky='ew',padx=(0,6))
        self.searchbox=entry(filters,self.term,28)
        self.searchbox.grid(row=0,column=1,sticky='ew',ipady=6,padx=(0,6))
        self.statebox=combo(filters,self.state,FILTERS,15)
        self.statebox.grid(row=0,column=2,padx=(0,6))
        self.scopebox=combo(filters,self.scope,SCOPES,20)
        self.scopebox.grid(row=0,column=3,padx=(0,6))
        self.find=button(filters,'Search  ↵',self.search,True)
        self.find.grid(row=0,column=4,sticky='ew',padx=(0,6))
        self.abort=button(filters,'Cancel',self.stop.set)
        self.abort.grid(row=0,column=5)
        heading(filters,'Path contains',10,DIM).grid(row=1,column=0,sticky='w',pady=(6,0))
        self.pathbox=entry(filters,self.pathvar,24)
        self.pathbox.grid(row=1,column=1,sticky='ew',ipady=5,padx=(0,6),pady=(6,0))
        heading(filters,'Extension',10,DIM).grid(row=1,column=2,pady=(6,0))
        self.typebox=combo(filters,self.suffix,['']+[s or '(none)' for s,n in stats['exts']],20,True)
        self.typebox.grid(row=1,column=3,padx=(0,6),pady=(6,0))
        button(filters,'Reset',self.reset).grid(row=1,column=4,sticky='ew',padx=(0,6),pady=(6,0))
        def presets():
            if self.busy:return
            from dashboard import saved
            def load(item):
                self.fill(Query(**item))
                self.search()
            saved(w,self.folder.parent,'search',lambda:vars(self.form()),load)
        button(filters,'Saved',presets).grid(row=1,column=5,sticky='ew',pady=(6,0))
        w.bind('<Control-p>',lambda e:presets())
        for widget in (self.searchbox,self.pathbox,self.typebox):
            widget.bind('<Return>',lambda e:self.search())
        self.hint=heading(filters,'',9,DIM)
        self.hint.grid(row=2,column=0,columnspan=6,sticky='w',pady=(6,0))
        self.mode.trace_add('write',lambda *a:self.describe())
        self.describe()
        self.status=tk.StringVar(value='Opening index …')
        info=panel(body,BG)
        info.pack(fill='x',pady=6)
        self.line=heading(info,'',10,MINT,textvariable=self.status)
        self.line.pack(side='left')
        self.next=button(info,'Next  →',lambda:self.turn(1))
        self.next.pack(side='right')
        self.page_info=heading(info,'',10,DIM)
        self.page_info.pack(side='right',padx=(4,10))
        self.page_num=tk.StringVar(value='1')
        self.pager=entry(info,self.page_num,6)
        self.pager.config(justify='right')
        self.pager.pack(side='right',padx=(10,0),ipady=3)
        self.pager.bind('<Return>',self.go_page)
        self.prev=button(info,'←  Previous',lambda:self.turn(-1))
        self.prev.pack(side='right')
        panes=tk.PanedWindow(body,bg=BORDER,orient='horizontal',borderwidth=0,sashwidth=5,sashrelief='flat')
        panes.pack(fill='both',expand=True)
        left=panel(panes)
        right=panel(panes)
        panes.add(left,minsize=280,width=min(465,int(sw*.32)))
        panes.add(right,minsize=540)
        self.tree=ttk.Treeview(left,show='headings',columns=('name','how','where'),selectmode='browse',style='Rejuice.Treeview')
        for col,label,size in [('name','File',300),('how','Status',85),('where','Match',50)]:
            self.tree.heading(col,text=label,anchor='w')
            self.tree.column(col,width=size,minwidth=38 if col!='name' else 125,stretch=col=='name')
        sy=ttk.Scrollbar(left,orient='vertical',command=self.tree.yview)
        sx=ttk.Scrollbar(left,orient='horizontal',command=self.tree.xview)
        sy.pack(side='right',fill='y')
        sx.pack(side='bottom',fill='x')
        self.tree.configure(yscrollcommand=sy.set,xscrollcommand=sx.set)
        self.tree.pack(fill='both',expand=True)
        self.tree.bind('<<TreeviewSelect>>',self.select)
        detail=panel(right,PANEL,padx=10,pady=9)
        detail.pack(fill='x')
        bar=panel(detail)
        bar.pack(fill='x')
        self.chart_button=button(bar,'Chart',self.show_chart,True)
        self.chart_button.pack(side='right',padx=(4,0))
        self.diff_button=button(bar,'Text diff',self.text_diff)
        self.diff_button.pack(side='right')
        self.path_label=heading(bar,'Select a result',10,TEXT,True,wraplength=730,justify='left')
        self.path_label.pack(side='left',fill='x',expand=True)
        detail.bind('<Configure>',lambda e:self.path_label.config(wraplength=max(170,e.width-221)))
        self.detail=detail
        self.content=panel(right,PANEL)
        self.content.pack(fill='both',expand=True)
        self.right=right
        right=self.content
        actions=panel(right,PANEL,padx=10,pady=4)
        actions.pack(fill='x',pady=(6,0))
        self.buttons=[]
        for title,fn in [('Copy path',self.copy_path),('File references',self.references),('Find selection',self.selected_text),('Hash A',lambda:self.by_hash('a')),('Hash B',lambda:self.by_hash('b'))]:
            b=button(actions,title,fn)
            b.config(padx=8,pady=4)
            b.pack(side='left',padx=(0,5))
            self.buttons.append(b)
        tools=panel(right,FIELD,padx=7,pady=4)
        tools.pack(fill='x')
        for title,fn in [('‹ 200',lambda:self.jump(-LINES)),('200 ›',lambda:self.jump(LINES)),
                         ('Next match',lambda:self.jump_to(False)),('Next change',lambda:self.jump_to(True))]:
            b=button(tools,title,fn)
            b.pack(side='left',padx=2)
            self.buttons.append(b)
        self.parts=panel(right,FIELD,padx=6)
        self.partnum=tk.StringVar(value='1')
        button(self.parts,'‹ Block',lambda:self.show_part(-1)).pack(side='left')
        self.pentry=entry(self.parts,self.partnum,6)
        self.pentry.pack(side='left',padx=4)
        self.pentry.bind('<Return>',lambda e:self.show_part(0))
        self.partlabel=heading(self.parts,'',9,DIM)
        self.partlabel.pack(side='left',padx=3)
        button(self.parts,'Block ›',lambda:self.show_part(1)).pack(side='left')
        button(self.parts,'Next matching block',lambda:self.show_part(2)).pack(side='left',padx=5)
        self.tools=tools
        self.range=heading(tools,'',9,DIM)
        self.range.pack(side='right',padx=4)
        heading(right,'    A − Before    /    B + After     ·     Right-click selected text to search for references',9,DIM).pack(fill='x',pady=5)
        pair=panel(right,FIELD)
        pair.pack(fill='both',expand=True)
        self.texts=[]
        self.heads=[]
        self.scroll=ttk.Scrollbar(pair,orient='vertical',command=self.move_y)
        self.scroll.pack(side='right',fill='y')
        for i in (0,1):
            area=panel(pair,FIELD)
            area.pack(side='left',expand=True,fill='both',padx=1)
            label=heading(area,'',9,WARN if i==0 else MINT,True)
            label.pack(fill='x',padx=5,pady=5)
            self.heads.append(label)
            t=tk.Text(area,width=10,height=6,bg=FIELD,fg=TEXT,insertofftime=0,insertwidth=0,wrap='none',
                      font=('Consolas',10),selectbackground='#357a75',relief='flat',padx=4,pady=5,tabs=('24p',))
            t.tag_configure('diff',background='#382b25' if i==0 else '#123e38',foreground='#ffe0b9' if i==0 else '#bcffeb')
            t.tag_configure('hit',background='#ebc76c',foreground=BG)
            t.tag_raise('sel')
            self.texts.append(t)
            bar=ttk.Scrollbar(area,orient='horizontal',command=t.xview)
            bar.pack(side='bottom',fill='x')
            t.configure(xscrollcommand=bar.set,state='disabled')
            t.pack(fill='both',expand=True)
            t.bind('<MouseWheel>',self.wheel)
            t.bind('<Button-3>',lambda e:self.selected_text())
        self.texts[0].config(yscrollcommand=self.scroll.set)
        self.footer=heading(right,'',9,DIM,wraplength=730,justify='left')
        self.footer.pack(fill='x',padx=10,pady=5)
        w.bind('<Control-f>',lambda e:self.searchbox.focus_set())
        w.bind('<Escape>',lambda e:self.stop.set() if self.busy else None)
        w.bind('<Control-g>',lambda e:self.show_chart())
        self.timer=w.after(40,self.poll)
        if initial_query:self.fill(initial_query)
        self.searchbox.focus_set()
        self.search()

    def sync_view(self):
        active=self.chart is not None
        enabled=bool(self.ev and any(self.ev.texts)) and not self.busy
        self.chart_button.config(state='normal' if enabled and not active else 'disabled',
            bg='#205348' if active else MINT,disabledforeground=MINT if active else DIM)
        self.diff_button.config(state='normal' if active and not self.busy else 'disabled',
            bg='#223344' if active else '#205348',disabledforeground=MINT)
        if active:
            self.chart.full.config(state='disabled' if self.busy else 'normal')

    def show_chart(self):
        if self.busy or self.chart or not self.ev or not any(self.ev.texts):return
        self.request('chart',(self.ev,))

    def show_result(self,result):
        self.content.pack_forget()
        self.chart=file_chart.Chart(self.right,self,*(result or (None,None)))
        self.sync_view()
        self.status.set('File chart   ·   Select Text diff to return to the original lines.')

    def full_chart(self):
        if self.busy or not self.chart:return
        self.request('full_chart',(self.ev,self.chart.mode,self.chart.section))

    def text_diff(self):
        if self.chart:
            self.chart.frame.destroy()
            self.chart=None
            self.content.pack(fill='both',expand=True)
            self.status.set(f'{fmt(self.total)} paths · {self.query.state}')
        self.sync_view()

    def source_row(self,row):
        if self.busy:return
        for i,s in enumerate('ab'):
            if not row[s]:continue
            line=row[s]['line']-1
            index=next((k for k,p in enumerate(self.ev.positions) if p[i]==line),None)
            if index is None:continue
            self.text_diff()
            self.focus=index
            self.paint()
            for col,text in enumerate(self.texts):
                if not row['ab'[col]]:continue
                idx=next((k for k,p in enumerate(self.ev.positions) if p[col]==row['ab'[col]]['line']-1),None)
                if idx is not None and idx//LINES==self.focus//LINES:
                    text.tag_configure('source',background='#256156',foreground='white')
                    text.tag_add('source',f'{idx%LINES+1}.0',f'{idx%LINES+1}.end')
                    text.see(f'{idx%LINES+1}.0')
            return

    def analyze(self):
        from analysis_window import Analysis
        path=self.ev.row['path'] if self.ev else None
        image=bool(path and path.lower().endswith(('.png','.dds','.jpg','.jpeg','.webp','.bmp')))
        self.analysis=Analysis(self.root,self.folder,self.opener,path,'Images' if image else 'Comparison')
        self.children=[c for c in self.children if not c.closed]+[self.analysis]

    def describe(self):
        self.hint.configure(text={
          'Path':'File name or path. Use Full text for names like Afterburn. Select a file and choose Chart (Ctrl+G).',
          'Full text':'Search whole words inside files. Select a result and choose Chart (Ctrl+G) or Text diff.',
          'Substring':'Matches a literal string anywhere in the text. Narrow the path or file type to speed up the search.',
          'Reference':'Find an exact UID, name or path in the text. Results may include definitions and references.',
          'SHA-256':'Enter a SHA-256 hash or a prefix of at least four characters. Includes binary files.'}[self.mode.get()])

    def form(self):
        return Query(*(v.get() for v in (self.term,self.mode,self.state,self.suffix,self.scope,self.pathvar)))

    def fill(self,q):
        for v,val in zip((self.term,self.mode,self.state,self.suffix,self.scope,self.pathvar),vars(q).values()):v.set(val)

    def lock(self,busy,job=None):
        self.busy=busy
        self.sync_view()
        for b in [self.find,self.prev,self.next,self.save,self.back,*self.buttons]:
            b.config(state='disabled' if busy else 'normal')
        self.abort.config(state='normal' if busy else 'disabled')
        if not busy:
            if not self.trail:self.back.config(state='disabled')
            if not self.page:self.prev.config(state='disabled')
            if (self.page+1)*PAGE>=self.total:self.next.config(state='disabled')
            if not self.total:self.save.config(state='disabled')
            if self.ev is None:
                for b in self.buttons:b.config(state='disabled')

    def request(self,name,arg):
        if self.busy:return
        if name in ('detail','search','page'):self.text_diff()
        self.lock(True,name)
        self.stop.clear()
        if name!='detail':self.status.set({'search':'Searching index …','page':'Loading page …','export':'Writing JSON …','chart':'Preparing chart …','full_chart':'Building offline chart …'}[name])
        self.jobs.put((name,arg))

    def search(self):
        if self.busy:return
        self.request('search',self.form())

    def reset(self):
        if self.busy:return
        self.fill(Query())
        self.search()

    def pick_filter(self,i):
        if self.busy:return
        self.state.set(FILTERS[i])
        self.search()

    def turn(self,change):
        dest=self.page+change
        if not self.busy and 0<=dest*PAGE<self.total:self.request('page',dest)

    def go_page(self,event=None):
        value=self.page_num.get().strip()
        if value.isascii() and value.isdigit() and len(value)<=9 and 1<=int(value)<=max(1,(self.total+PAGE-1)//PAGE):
            self.turn(int(value)-1-self.page)
        else:
            self.page_num.set(str(self.page+1))

    def select(self,event=None):
        sel=self.tree.selection()
        if not sel or self.busy:return
        row=self.rows[int(sel[0])]
        if self.ev and self.ev.row['id']==row['id']:return
        self.path_label.configure(text=row['path'])
        self.request('detail',row)

    def save_hits(self):
        if not self.total:return
        if self.form()!=self.query:
            self.status.set('Select Search to apply the filters first.')
            return
        self.request('export',None)

    def copy_path(self):
        if self.ev:
            self.root.clipboard_clear()
            self.root.clipboard_append(self.ev.row['path'])
            self.status.set('Relative path copied.')

    def by_hash(self,side):
        if not self.ev:return
        digest=self.ev.row['h'+side]
        if digest:self.follow(digest,'SHA-256')
        else:self.status.set('No hash available on this side.')

    def follow(self,term,mode='Reference'):
        if self.busy or not term:return
        if self.query:
            self.trail.append((self.query,self.page,int((self.tree.selection() or ('0',))[0]),self.focus))
            self.trail=self.trail[-40:]
        self.fill(Query(term,mode))
        self.search()

    def references(self):
        if self.ev:self.follow(self.ev.row['path'].split('/')[-1])

    def selected_text(self):
        s=''
        for t in self.texts:
            if t.tag_ranges('sel'):
                s=t.get('sel.first','sel.last').strip()
                break
        if not s:
            self.status.set('Select a UID or phrase in the text first.')
            return
        self.follow(s[:2048])

    def return_to(self):
        if not self.trail or self.busy:return
        q,p,i,pos=self.trail.pop()
        self.pending=(p,i,pos)
        self.fill(q)
        self.search()

    def move_y(self,*args):
        for t in self.texts:t.yview(*args)

    def wheel(self,e):
        self.move_y('scroll',-int(e.delta/120)*3,'units')
        return 'break'

    def show_part(self,step):
        if not self.ev or self.busy or self.ev.parts<=1:return
        ev=self.ev
        if step==2:
            if not ev.hits:return
            n=next((k for k in ev.hits if k>ev.section),ev.hits[0])
        elif step:n=ev.section+step
        else:
            try:n=int(self.partnum.get())-1
            except ValueError:return
        if 0<=n<ev.parts:
            self.request('detail',(ev.row,(n,ev.hits)))

    def jump(self,d):
        if self.ev and self.ev.positions:
            pos=max(0,min(self.focus+d,len(self.ev.positions)-1))
            self.focus=pos if d>0 else (pos//LINES)*LINES
            self.paint()

    def jump_to(self,change):
        if not self.ev:return
        indexes=self.ev.changes if change else self.ev.matches
        if not indexes:return
        import bisect
        self.focus=indexes[bisect.bisect_right(indexes,self.focus)%len(indexes)]
        self.paint()

    def clear(self):
        self.ev=None
        self.parts.pack_forget()
        self.path_label.config(text='No results for these filters')
        self.range.config(text='')
        self.footer.config(text='')
        for i,t in enumerate(self.texts):
            self.heads[i].config(text='')
            t.config(state='normal')
            t.delete('1.0','end')
            t.config(state='disabled')

    def paint(self):
        ev=self.ev
        row=ev.row
        if ev.parts>1:
            self.parts.pack(fill='x',after=self.tools)
            self.partnum.set(str(ev.section+1))
            self.partlabel.config(text=f'/ {ev.parts} · {len(ev.hits)} with matches')
        else:self.parts.pack_forget()
        self.path_label.config(text=row['path'])
        start=(self.focus//LINES)*LINES
        end=min(len(ev.positions),start+LINES)
        self.range.config(text=f'{start+1}–{end} / {fmt(len(ev.positions))}' if end else 'Metadata')
        changes=set(n for n in ev.changes if start<=n<end)
        for i,(side,t) in enumerate(zip('ab',self.texts)):
            t.config(state='normal')
            t.delete('1.0','end')
            kind=row['k'+side]
            details=(KINDS[kind]+' · '+fmt(row['s'+side])+' B') if kind else 'Not recorded'
            self.heads[i].config(text=side.upper()+' · '+details)
            if ev.texts[i]:
                for lineno in range(start,end):
                    line=ev.line(lineno,i)
                    t.insert('end',line+'\n','diff' if lineno in changes else '')
                    if ev.pattern and row['mask']&(1<<i):
                        for m in ev.pattern.finditer(line,8):
                            t.tag_add('hit',f'{lineno-start+1}.{m.start()}',f'{lineno-start+1}.{m.end()}')
            else:
                reason='No indexed text.\nComparing SHA-256 hashes.' if kind else 'No entry on this side.'
                if kind=='T' and ev.section>0:reason='End of file on this side.'
                t.insert('end',row['e'+side] or reason)
            t.config(state='disabled')
            t.yview(f'{max(1,self.focus-start-3)}.0')
            hit=t.tag_nextrange('hit',f'{self.focus-start+1}.0',f'{self.focus-start+2}.0')
            t.xview_moveto(0)
            if hit:t.see(hit[0])
        extra=' · Compared by line position' if ev.simple else ''
        info=f'{fmt(len(ev.matches))} matching lines · {fmt(len(ev.changes))} differing lines{extra}' if ev.positions else 'File metadata only'
        self.footer.config(text=info+' · SHA-256\n'+
                           'A   '+(row['ha'] or '–')+'\nB   '+(row['hb'] or '–'))

    def populate(self,values):
        self.query,self.total,self.page,self.rows,elapsed=values
        if elapsed is not None:self.elapsed=elapsed
        if self.pending and self.pending[0]!=self.page and self.pending[0]*PAGE<self.total:
            self.request('page',self.pending[0])
            return
        self.clear()
        self.tree.delete(*self.tree.get_children())
        for i,r in enumerate(self.rows):
            self.tree.insert('', 'end',iid=str(i),values=(r['path'].split('/')[-1],STATES[r['state']],['–','A','B','A+B'][r['mask']]))
        for key,b in self.tiles.items():
            b.configure(bg='#255044' if key==self.query.state else '#223344',fg=MINT if key==self.query.state else TEXT)
        self.save.configure(text=f'JSON · {fmt(self.total)}')
        self.status.set(f'''{fmt(self.total)} {'path' if self.total==1 else 'paths'} · {self.query.state} · {self.elapsed:.2f} s''')
        self.page_num.set(str(self.page+1))
        self.page_info.config(text=f'/ {fmt(max(1,(self.total+PAGE-1)//PAGE))}')
        if self.rows:
            sel=str(min(len(self.rows)-1,self.pending[1] if self.pending else 0))
            self.tree.selection_set(sel)
            self.tree.focus(sel)
            self.tree.see(sel)
            self.select()
        else:
            self.pending=None
            self.lock(False)
            if self.query.mode=='Path' and self.query.text.strip():
                self.path_label.config(text='No path matched. Try Full text to search for display names inside files.')

    def poll(self):
        if self.closed:return
        while not self.out.empty():
            kind,val=self.out.get_nowait()
            if kind=='progress':
                self.status.set(val)
                continue
            self.lock(False)
            if kind in ('search','page'):
                self.populate(val)
            elif kind=='detail':
                self.ev=val
                self.focus=min(self.pending[2],max(0,len(val.positions)-1)) if self.pending else val.focus
                # Keep nearby value edits in view when the match is far along a UI string.
                if not self.pending and self.query.state=='Changed' and val.matches and val.changes:
                    nearest=min(val.changes,key=lambda pos:abs(pos-val.focus))
                    if abs(nearest-val.focus)<=12:
                        self.focus=next(pos for pos in val.changes if abs(pos-val.focus)<=12)
                self.pending=None
                self.paint()
                self.lock(False)
                self.select()
            elif kind=='chart':
                self.show_result(val)
                self.select()
            elif kind=='full_chart':
                if val:
                    try:
                        self.opener(val)
                        self.status.set('Opened local chart · '+val.name)
                    except OSError:self.status.set('Open the report manually · '+str(val))
                else:self.status.set('No chart available for this file.')
                self.select()
            elif kind=='export':
                self.status.set(f'{fmt(self.total)} paths exported.')
                messagebox.showinfo('Selection saved',str(val),parent=self.root)
            elif kind in ('cancel','error'):
                job=val if kind=='cancel' else val[0]
                self.pending=None
                if job=='search':
                    self.clear()
                    self.tree.delete(*self.tree.get_children())
                    self.query=None
                    self.total=0
                    self.page=0
                    self.rows=[]
                    self.lock(False)
                self.status.set('Canceled.' if kind=='cancel' else val[1][:95])
        self.timer=self.root.after(40,self.poll)

    def close(self):
        self.closed=True
        for child in self.children:
            if not child.closed:child.close()
        self.stop.set()
        self.jobs.put(('quit',None))
        self.root.after_cancel(self.timer)
        self.root.destroy()
