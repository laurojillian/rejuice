"""Analysis window for completed .rejuice comparisons."""
import tkinter as tk
import branding
from tkinter import ttk,messagebox,filedialog
from pathlib import Path
from engine import error_text
import threading,queue,sqlite3,json,time
import page_export,keychanges,player_impact,performance,zoom
from decimal import Decimal
from desktop import panel,heading,button,BG,TEXT,MINT,DIM,BORDER,FIELD,PANEL,WARN
from inspector import Inspector,entry,combo,fmt
from lookup import Query,connection
import balance,blueprints,cosmetics,reward_intel
import engine,insights,monitor,previews,definitions
from lookup import direct

MODES=('Balance','New','Key changes','Recurring flags','Presentation only','Watchlist','File groups')
DETAILS=('Comparison','Details','References','Images','Watch')
EXTRA=('Linked changes','Changes','Numeric changes','Other change','A only','Flag only','Format','Moved','Review','Unchanged','All')
PAGE=150

def val(field):
    if not field:return '–'
    if not field['percent']:return field['raw']
    return format((Decimal(field['raw'])*100).normalize(),'f')+' %'

def textline(parent,s,color=TEXT,bold=False,size=10,width=710):
    h=heading(parent,s,size,color,bold,justify='left',wraplength=width)
    h.pack(fill='x',pady=3)
    return h

def description(obj):
    if not obj:return 'Not recorded'
    if obj['path'].lower().endswith('.mgearset'):return blueprints.set_type(obj)
    if obj['category']=='Blueprint':return 'Blueprint'
    kind=obj['category']
    return ' · '.join(dict.fromkeys(x for x in (kind,obj.get('quality'),obj.get('typ')) if x))

def small_button(parent,text,callback):
    b=button(parent,text,callback)
    b.configure(padx=10,pady=4)
    return b

class Analysis:
    def __init__(self,parent,folder,opener,initial=None,tab='Comparison'):
        self.folder=Path(folder).resolve()
        self.initial=initial
        self.opener=opener
        self.tab=tab
        self.stop=performance.Control()
        self.queue=queue.Queue()
        self.closed=False
        self.db=self.ctx=self.watch=None
        self.children=[]
        self.timer=None
        self.key=None
        self.r=None
        self.field_diff=None
        self.stack=[]
        self.images=[]
        self.reward_rows={}
        self.page=0
        self.graphpage=0
        self.offset=0
        self.rows=[]
        self.ready=False
        self.rendering=False
        self.root=w=tk.Toplevel(parent)
        branding.window_icon(w)
        w.title('.rejuice 0.9.4   /   Analysis')
        w.configure(bg=BG)
        sw,sh=w.winfo_screenwidth(),w.winfo_screenheight()
        w.geometry(f'{min(1480,sw-66)}x{min(920,sh-85)}')
        w.minsize(min(1100,sw-65),min(675,sh-85))
        w.protocol('WM_DELETE_WINDOW',self.close)
        self.body=panel(w,BG,padx=19,pady=16)
        self.body.pack(fill='both',expand=True)
        if insights.ready(self.folder):
            try:self.display()
            except Exception:
                self.close()
                raise
        else:
            title=panel(self.body,BG)
            title.pack(fill='x')
            branding.logo(title)
            heading(title,'.rejuice    /    ANALYSIS',16,MINT,True).pack(side='left')
            self.load=textline(self.body,'Building the analysis index for this comparison. Your file index stays intact.',DIM)
            self.bar=ttk.Progressbar(self.body,maximum=100,style='E.Horizontal.TProgressbar')
            self.bar.pack(fill='x',pady=15)
            actions=panel(self.body,BG)
            actions.pack(anchor='w')
            def pause():
                paused=self.stop.running.is_set()
                self.stop.pause(paused)
                toggle.config(text='Resume' if paused else 'Pause')
                self.load.configure(text='Paused · F6 to resume' if paused else 'Resuming …')
            toggle=button(actions,'Pause',pause)
            toggle.pack(side='left',padx=(0,8))
            w.bind('<F6>',lambda e:pause() if not self.ready else None)
            button(actions,'Stop and close',self.close).pack(side='left')
            def task():
                try:
                    insights.build(self.folder,self.stop,lambda n,s:self.queue.put((n*.88,s)))
                    try:
                        import vault,timeline
                        report=lambda s:self.queue.put((93,'History · '+s))
                        vault.sync(self.folder.parent,self.stop,report)
                        _,count=timeline.write(self.folder.parent,self.stop,report)
                        self.history_message=f'History updated  ·  {count} watched change'+('' if count==1 else 's')+' in the latest step'
                    except engine.Cancelled:return
                    except Exception as exc:self.history_message='History pending · '+error_text(exc)
                    self.queue.put((100,'Analysis ready'))
                except engine.Cancelled:return
                except Exception as e:self.queue.put((-1,error_text(e)))
            self.thread=threading.Thread(target=task,daemon=False)
            self.thread.start()
            self.timer=w.after(80,self.poll)

    def poll(self):
        self.timer=None
        while not self.queue.empty():
            n,msg=self.queue.get_nowait()
            if n<0:
                self.load.configure(text=msg,fg=WARN)
                return
            self.bar['value']=n
            if self.stop.running.is_set():self.load.configure(text=msg+self.stop.eta(n))
            if n==100:
                self.stop.pause(False)
                self.root.unbind('<F6>')
                for x in self.body.winfo_children():x.destroy()
                self.display()
                return
        self.timer=self.root.after(70,self.poll)

    def display(self):
        self.db=insights.open_cache(self.folder)
        self.ctx=connection(self.folder/'Index.sqlite3',self.stop)
        self.raw=self.ctx.__enter__()
        self.watch=monitor.watchdb(self.folder.parent)
        self.meta=insights.metadata(self.raw)
        self.sources=[Path(json.loads(self.raw.execute('select val from meta where key=?',(s,)).fetchone()[0])[0]) for s in 'ab']
        self.summary=json.loads(self.db.execute('select summary from about').fetchone()[0])
        self.root.title('.rejuice 0.9.4   /   Analysis   ·   '+' → '.join(self.meta['labels']))
        top=panel(self.body,BG)
        top.pack(fill='x',pady=(0,12))
        branding.logo(top)
        heading(top,'.rejuice    /    ANALYSIS',13,MINT,True).pack(side='left')
        self.patch_button=button(top,'Patch Intelligence  ↗',lambda:self.interactive('Patch Intelligence'),True)
        self.patch_button.pack(side='right',padx=4)
        self.loot_button=button(top,'Loot Explorer  ↗',lambda:self.interactive('Loot Explorer'),True)
        self.loot_button.pack(side='right',padx=4)
        self.studio_button=button(top,'Export Studio  ↗',lambda:self.interactive('Export Studio'),True)
        self.studio_button.pack(side='right',padx=4)
        button(top,'File search  ↗',self.open_raw).pack(side='right',padx=4)
        self.export_button=button(top,'Export page as JSON',self.export)
        self.export_button.pack(side='right',padx=4)
        heading(top,'    '+'  →  '.join(self.meta['labels']),11,TEXT).pack(side='left')
        self.tiles={}
        strip=panel(self.body,BG)
        strip.pack(fill='x')
        for mode in MODES:
            b=button(strip,mode,lambda m=mode:self.switch(m))
            b.pack(side='left',fill='x',expand=True,padx=(0,5))
            self.tiles[mode]=b
        self.counts={m:monitor.objects(self.db,m,limit=0)[0] for m in MODES[:-2]}
        self.groups=monitor.buckets(self.db)
        self.counts['File groups']=len(self.groups)
        self.mode=tk.StringVar(value='Balance')
        self.term=tk.StringVar()
        self.kind=tk.StringVar(value='All categories')
        self.channel=tk.StringVar(value='All fields')
        self.include=tk.BooleanVar(value=False)
        self.batch=tk.StringVar(value='All flags')
        self.series=monitor.series(self.db)
        self.categories=[r[0] for r in self.db.execute('select distinct category from objects order by category')]
        style=ttk.Style(self.root)
        style.configure('Rejuice.TCombobox',fieldbackground=FIELD,foreground=TEXT,background=BORDER,
            bordercolor=BORDER,arrowcolor=MINT,padding=6,lightcolor=BORDER,darkcolor=BORDER)
        style.map('Rejuice.TCombobox',fieldbackground=[('readonly',FIELD)],foreground=[('readonly',TEXT)],
                  selectbackground=[('readonly',FIELD)],selectforeground=[('readonly',TEXT)])
        filters=panel(self.body,PANEL,padx=10,pady=10)
        filters.pack(fill='x',pady=(10,6))
        self.search=entry(filters,self.term,25)
        self.search.pack(side='left',expand=True,fill='x',ipady=6,padx=(0,7))
        self.search.bind('<Return>',lambda e:self.refresh())
        self.modebox=combo(filters,self.mode,MODES+EXTRA,21)
        self.modebox.pack(side='left',padx=3)
        self.modebox.bind('<<ComboboxSelected>>',lambda e:self.switch(self.mode.get()))
        self.kindbox=combo(filters,self.kind,['All categories']+self.categories,21)
        self.channelbox=combo(filters,self.channel,['All fields','Base','PvP'],12)
        self.batchbox=combo(filters,self.batch,['All flags']+[f'{k}  ·  {n}' for k,n in self.series],32)
        for ctrl in (self.kindbox,self.channelbox,self.batchbox):
            ctrl.pack(side='left',padx=3)
            ctrl.bind('<<ComboboxSelected>>',lambda e:self.refresh())
        button(filters,'Search',self.refresh,True).pack(side='left',padx=4)
        button(filters,'All',lambda:self.switch('All')).pack(side='left')
        self.hint=heading(self.body,'',10,DIM,wraplength=1330,justify='left')
        self.hint.pack(fill='x',pady=(1,9))
        main=tk.PanedWindow(self.body,bg=BORDER,orient='horizontal',borderwidth=0,sashwidth=5,sashrelief='flat')
        main.pack(fill='both',expand=True)
        self.left=left=panel(main)
        self.right=right=panel(main)
        main.add(left,width=490,minsize=340)
        main.add(right,minsize=640)
        controls=panel(left,FIELD,padx=9,pady=6)
        controls.pack(side='bottom',fill='x')
        self.count_label=heading(controls,'',10,MINT)
        self.count_label.pack(side='left')
        self.next=small_button(controls,'Next →',lambda:self.refresh(self.page+1))
        self.prev=small_button(controls,'←',lambda:self.refresh(self.page-1))
        for b in (self.next,self.prev):b.pack(side='right',padx=2)
        style.configure('Analysis.Treeview',font=('Segoe UI',10),rowheight=31)
        style.configure('Blueprint.Analysis.Treeview',font=('Segoe UI',10),rowheight=42)
        self.tree=tree=ttk.Treeview(left,show='headings',selectmode='browse',columns=('name','cat','state'),style='Analysis.Treeview')
        for key,width in [('name',192),('cat',130),('state',133)]:
            tree.column(key,width=width,minwidth=60,stretch=key=='name')
        tree.tag_configure('New',foreground=MINT)
        tree.tag_configure('Linked changes',foreground=MINT)
        tree.tag_configure('Numeric changes',foreground='#ffcb95')
        sc=ttk.Scrollbar(left,orient='vertical',command=tree.yview)
        sc.pack(side='right',fill='y')
        tree.config(yscrollcommand=sc.set)
        tree.pack(fill='both',expand=True)
        tree.bind('<<TreeviewSelect>>',self.select)
        tree.bind('<Double-1>',lambda e:self.open_raw())
        self.titlebar=panel(right,PANEL,padx=15,pady=12)
        self.titlebar.pack(fill='x')
        self.back=small_button(self.titlebar,'← Back',self.return_to)
        self.back.pack(side='right')
        self.raw_button=small_button(self.titlebar,'Source diff  ↗',self.open_raw)
        self.raw_button.pack(side='right',padx=5)
        self.visual=small_button(self.titlebar,'Interactive view  ↗',self.interactive)
        self.visual.config(bg=MINT,fg=BG,disabledforeground='#2c5e57')
        self.visual.pack(side='right',padx=3)
        self.title=heading(self.titlebar,'',15,TEXT,True)
        self.title.pack(side='left',fill='x',expand=True)
        self.bartext=heading(right,'',10,DIM,wraplength=765,justify='left')
        self.bartext.pack(fill='x',padx=15,pady=(0,10))
        tabs=panel(right,FIELD,padx=9,pady=7)
        tabs.pack(fill='x')
        self.tabs={}
        for name in DETAILS:
            b=small_button(tabs,name,lambda t=name:self.show(t))
            b.pack(side='left',padx=3)
            self.tabs[name]=b
        self.canvas=cv=tk.Canvas(right,bg=PANEL,highlightthickness=0)
        bar=ttk.Scrollbar(right,orient='vertical',command=cv.yview)
        bar.pack(side='right',fill='y')
        cv.pack(fill='both',expand=True)
        self.panel=panel(cv,PANEL,padx=14,pady=11)
        self.embedded=cv.create_window(0,0,anchor='nw',window=self.panel)
        def size(e):
            h=max(cv.winfo_height(),self.panel.winfo_reqheight())
            # Let Tk follow the requested content height when linked cards wrap.
            cv.itemconfigure(self.embedded,width=cv.winfo_width())
            cv.config(scrollregion=(0,0,cv.winfo_width(),h))
        cv.configure(yscrollcommand=bar.set)
        cv.bind('<Configure>',size)
        self.panel.bind('<Configure>',size)
        def wheel(e):
            if str(e.widget).startswith(str(cv)):cv.yview_scroll(-int(e.delta/120),'units')
        self.root.bind('<MouseWheel>',wheel)
        self.status=heading(self.body,'',9,DIM)
        self.status.pack(fill='x',pady=(8,0))
        self.root.bind('<Control-f>',lambda e:self.search.focus_set())
        self.ready=True
        self.switch('Balance' if self.counts['Balance'] else 'New' if self.counts['New'] else 'All')
        if self.initial:
            self.tree.selection_remove(*self.tree.selection())
            self.focus_key(monitor.find_key(self.db,self.initial))
            self.initial=None
        self.search.focus_set()

    def switch(self,mode):
        self.mode.set(mode)
        self.term.set('')
        self.kind.set('All categories')
        self.channel.set('All fields')
        self.batch.set('All flags')
        self.stack.clear()
        if mode=='Recurring flags':
            self.batchbox.pack(side='left',after=self.modebox,padx=4)
        else:self.batchbox.pack_forget()
        for ctrl in (self.kindbox,self.channelbox):
            ctrl.configure(state='disabled' if mode in ('Watchlist','File groups') else 'readonly')
        self.refresh()

    def args(self):
        return [self.mode.get(),'' if self.kind.get()=='All categories' else self.kind.get(),
            '' if self.channel.get()=='All fields' else self.channel.get(),self.term.get(),
            self.batch.get().split('  ·  ')[0] if self.mode.get()=='Recurring flags' and self.batch.get()!='All flags' else '']

    def refresh(self,page=0):
        self.offset=0
        self.graphpage=0
        self.page=max(page,0)
        self.last=self.args()
        mode=self.last[0]
        self.counts['Watchlist']=self.watch.execute('select count(*) from watch').fetchone()[0]
        for name,b in self.tiles.items():
            b.configure(text=f'{name}   {fmt(self.counts[name])}',bg='#21524b' if mode==name else '#1a2a3a',fg=MINT if mode==name else TEXT)
        self.hint.configure(text={
          'Balance':'Direct and linked values · Select a result and open Interactive view. Choose Linked changes in the filter for all linked findings.',
          'Linked changes':'Includes references through shared configurations and bundles. Inspect the path before inferring an effect.',
          'New':'Definitions found only in B. Categories use UIDs, types and tags. In-game availability is unconfirmed.',
          'Recurring flags':'New flags that recur across definitions. A definition can also contain changed effect values.',
          'Key changes':'Select a finding to compare fields. Search by name, tag or value. Choose Other change to isolate structural changes, including cosmetics.',
          'Other change':'Changes to tags, flags, text, loot groups and other fields. Open Change list for all entries, including cosmetics.',
          'Watchlist':'Saved across comparisons. A → B shows whether the watch text was found in each file. A question mark means no text was available.',
          'File groups':'All differing paths grouped by extension. Double-click to open the filtered file search.',
          'Presentation only':'Only text or presentation fields changed in the parsed definition.',
          'Review':'Check missing quality, multiple definitions and ambiguous fields. These findings need review.'
        }.get(mode,'Search display names, internal names, paths, UIDs or changed fields. Use File search for all file formats.'))
        headings=('Name','Category','Finding')
        if mode in ('Watchlist','File groups'):
            term=self.term.get().strip().casefold()
            if mode=='File groups':
                headings=('File type','Changed','A only / B only')
                rows=[dict(k='ext:'+r['ext'],name=r['ext'] or '(none)',category=fmt(r['modified']),status=f"{fmt(r['only_a'])} / {fmt(r['only_b'])}",**r) for r in self.groups]
            else:
                headings=('Name','Search text','A → B')
                rows=list(monitor.entries(self.db,self.raw,self.watch))
            self.extra=[r for r in rows if term in str(r).casefold()]
            self.total=len(self.extra)
            self.page=min(self.page,max(0,(self.total-1)//PAGE))
            self.rows=self.extra[self.page*PAGE:(self.page+1)*PAGE]
        else:
            if mode in ('Key changes','Other change'):
                keychanges.prepare(self.db,self.raw,self.stop)
            self.total,self.rows=monitor.objects(self.db,*self.last,offset=self.page*PAGE)
        self.reward_rows={}
        if mode not in ('File groups','Watchlist'):
            reader=reward_intel.Reader(self.db,self.raw)
            for row in self.rows:
                if row['category'] in reward_intel.CATEGORIES and row['status']=='B only':
                    info=reader.read(insights.item(self.db,row['k'])['b'])
                    self.reward_rows[row['k']]=info
                    if info['difficulty']:row['displayName']=row['name']+' · '+info['difficulty']
        blueprint_list=mode not in ('File groups','Watchlist') and self.last[1]=='Blueprint'
        source_list=blueprint_list and mode=='New'
        has_labels=source_list or any(r.get('caption') for r in self.rows)
        if blueprint_list:
            headings=('Blueprint','Set or item type','Source' if source_list else 'Finding')
            self.hint.configure(text='Search by blueprint, set or source. Details shows how each source was identified.')
        elif has_labels:
            headings=('Name / Set','Category','Finding')
        self.tree.configure(style='Blueprint.Analysis.Treeview' if has_labels else 'Analysis.Treeview')
        self.tree.column('cat',width=156 if blueprint_list else 112 if has_labels else 130)
        self.tree.column('state',width=114 if source_list else 95 if mode=='New' else 133)
        for key,name in zip(('name','cat','state'),headings):self.tree.heading(key,text=name,anchor='w')
        self.tree.delete(*self.tree.get_children())
        for i,row in enumerate(self.rows):
            title=row.get('displayName',row['name'])
            category=row['category']
            if blueprint_list:
                category=row.get('caption','').replace(' · ','\n',1) or '—'
            elif row.get('caption'):
                title+='\n'+row['caption']
            finding=row['acquisitionLabel'] if source_list else row.get('finding',row['status'])
            if source_list and len(title)>22 and title.endswith(' Blueprint'):
                title=title[:-10]+'\nBlueprint'
            elif source_list and len(title)>22 and ': Reconfigure' in title:
                title=title.replace(': Reconfigure',':\nReconfigure')
            self.tree.insert('', 'end',iid=str(i),values=(title,category,finding),
                 tags=('New' if row['status']=='B only' else row['status'],))
        self.count_label.config(text=f"{fmt(self.total)} {'result' if self.total==1 else 'results'}  ·  {self.page+1} / {max(1,(self.total+PAGE-1)//PAGE)}")
        self.prev.config(state='normal' if self.page else 'disabled')
        self.next.config(state='normal' if (self.page+1)*PAGE<self.total else 'disabled')
        self.export_button.config(state='normal' if self.total else 'disabled',text=f'Export page as JSON · {len(self.rows)}')
        self.key=None
        self.r=None
        self.field_diff=None
        self.stack.clear()
        if self.rows:
            self.tree.selection_set('0')
            self.tree.focus('0')
            self.select()
        else:self.show()
        self.status.config(text=getattr(self,'history_message',None) or f"Local analysis   ·   {fmt(self.summary['objects'])} entries   ·   {fmt(self.summary['edges'])} reference sites (including file imports)   ·   Static export data")

    def select(self,event=None):
        sel=self.tree.selection()
        if not sel or not self.rows:return
        key=self.rows[int(sel[0])]['k']
        if key==self.key:return
        self.stack.clear()
        self.focus_key(key)

    def focus_key(self,key):
        self.key=key
        self.offset=self.graphpage=0
        self.r=monitor.get(self.db,self.raw,key)
        self.field_diff=keychanges.evidence(self.db,self.raw,key,self.r)
        if self.has_rewards():
            self.r['rewardInfo']=self.reward_rows.get(key) or reward_intel.Reader(self.db,self.raw).read(self.r['b'])
        self.show()

    def follow(self,key):
        if key.startswith('?:'):
            self.open_query(Query(key[2:],'Reference'))
            return
        self.stack.append((self.key,self.tab,self.graphpage))
        self.focus_key(key)

    def return_to(self):
        if self.stack:
            key,self.tab,p=self.stack.pop()
            self.focus_key(key)
            self.graphpage=p
            self.show()

    def open_query(self,q):
        child=Inspector(self.root,self.folder,self.opener,initial_query=q)
        self.children=[c for c in self.children if not c.closed]+[child]

    def open_raw(self):
        if self.key and self.key.startswith('ext:'):
            self.open_query(Query(state='Differences',suffix=self.key[4:] or '(none)'))
        elif self.r:
            self.open_query(Query((self.r['b'] or self.r['a'])['path']))
        else:self.open_query(Query())

    def show(self,tab=None):
        if tab:self.tab=tab
        for widget in self.panel.winfo_children():widget.destroy()
        if getattr(self,'thumb',None):
            self.thumb.destroy()
            self.thumb=None
        self.images.clear()
        self.canvas.itemconfigure(self.embedded,height=0)
        self.canvas.yview_moveto(0)
        for name,b in self.tabs.items():
            b.configure(bg='#205348' if name==self.tab else '#223344',fg=MINT if name==self.tab else TEXT)
        self.back.config(state='normal' if self.stack else 'disabled')
        if self.key!=None and self.key.startswith('ext:'):
            for b in self.tabs.values():b.config(state='disabled')
        else:
            for b in self.tabs.values():b.config(state='normal')
        self.sync_visual()
        if not self.r:
            if self.key and self.key.startswith('ext:'):
                r=next(g for g in self.groups if g['ext']==self.key[4:])
                self.title.config(text=r['ext'] or '(none)')
                self.bartext.config(text='Path comparison across the full index')
                for code,label,state in [('modified','Changed','Changed'),('only_a','A only','A only'),('only_b','B only','B only'),('error','Unresolved','Unresolved')]:
                    if r[code]:
                        button(self.panel,f"{label}  ·  {fmt(r[code])}  →",lambda state=state:self.open_query(Query(state=state,suffix=r['ext'] or '(none)'))).pack(fill='x',pady=4)
                return
            self.title.config(text='Not recorded' if self.key else 'No results')
            self.bartext.config(text='Check your filters and export coverage.')
            if self.key:
                textline(self.panel,'This watched entry is missing from the current comparison.',WARN)
                button(self.panel,'Remove from watchlist',self.unwatch).pack(anchor='w')
            return
        o=self.r['b'] or self.r['a']
        difficulty=self.r.get('rewardInfo',{}).get('difficulty')
        self.title.config(text=self.r.get('displayName',o['name'])[:52]+(' · '+difficulty if difficulty else ''))
        info=self.r.get('blueprint',{}).get('b' if self.r['b'] else 'a',{})
        label=blueprints.caption(info)
        bar='   ·   '.join(x for x in (label,description(o),' / '.join(self.r['tags'])) if x)
        if self.mode.get()=='Balance' and self.tab=='Comparison':
            bar=description(o)+'   ·   A   '+self.meta['labels'][0]+'    →    B   '+self.meta['labels'][1]
        self.bartext.config(text=bar)
        self.tabs['Watch'].config(text='★ Watching' if self.saved() else '☆ Watch')
        {'Comparison':self.compare,'Details':self.details,'References':self.graph,'Images':self.assets,'Watch':self.watch_form}[self.tab]()

    def miniature(self,o,side):
        try:
            from PIL import ImageTk
            pic,msg=previews.preview(self.raw,self.sources['ab'.index(side)],side,o,62)
            if pic:
                image=ImageTk.PhotoImage(pic,master=self.root)
                self.images.append(image)
                icon=tk.Label(self.titlebar,image=image,bg=PANEL,cursor='hand2')
                icon.pack(side='left',before=self.title,padx=(0,12))
                icon.bind('<Button-1>',lambda e:self.show('Images'))
                self.thumb=icon
        except Exception:pass  # Optional thumbnail. The Images tab reports errors.

    def has_gallery(self):
        return bool(self.r and not self.r['a'] and self.r['b'] and self.r['b']['category'] in previews.VISUALS)

    def has_rewards(self):
        return bool(self.r and not self.r['a'] and self.r['b'] and self.r['b']['category'] in reward_intel.CATEGORIES)

    def has_blueprints(self):
        return bool(self.r and not self.r['a'] and self.r['b'] and self.r['b']['category']=='Blueprint')

    def visual_mode(self):
        if self.has_gallery():return 'Image gallery'
        if self.has_rewards():return 'Reward list'
        if self.has_blueprints():return 'Source list'
        if self.r and self.field_diff and not self.can_compare():return 'Change list'
        return 'Interactive view'

    def sync_visual(self):
        label=self.visual_mode()
        enabled=(label!='Interactive view' or self.can_compare()) and not self.rendering
        self.visual.config(text=label+'  ↗',
                           state='normal' if enabled else 'disabled')

    def interactive(self,override=None):
        if (not self.r and not override) or self.rendering:return
        key=self.key
        channel=self.channel.get()
        self.rendering=True
        self.visual.config(state='disabled')
        view=override or self.visual_mode()
        self.patch_button.config(state='disabled')
        self.loot_button.config(state='disabled')
        self.studio_button.config(state='disabled')
        self.status.config(text='Building the offline '+view.lower()+'…')
        def render():
            from contextlib import closing
            try:
                with closing(insights.open_cache(self.folder)) as db,connection(self.folder/'Index.sqlite3',self.stop) as raw:
                    if view=='Export Studio':
                        import studio
                        path=studio.write(self.folder,db,raw,self.stop,key,lambda t:self.queue.put((102,t)))
                    elif view=='Loot Explorer':
                        import loot
                        path=loot.write(self.folder,db,raw,self.stop,key,lambda t:self.queue.put((102,t)))
                    elif view=='Patch Intelligence':
                        import patchintel
                        path=patchintel.write(self.folder,self.stop)
                    elif view=='Change list':
                        path=keychanges.write(self.folder,db,raw,self.meta['labels'],self.stop,key)
                    elif view=='Source list':
                        path=blueprints.write_sources(self.folder,db,self.meta['labels'],self.stop)
                    elif view=='Reward list':
                        path=reward_intel.build(self.folder,db,raw,self.stop)
                    elif view=='Image gallery':
                        path=cosmetics.build(self.folder,db,raw,self.sources[1],self.stop)
                    else:
                        html=balance.Report(db,raw,self.sources).render(key,channel)
                        engine.check(self.stop)
                        path=balance.write(self.folder,html)
                self.queue.put((101,path))
            except Exception as exc:
                self.queue.put((-1,error_text(exc)))
        def complete():
            if self.closed:return
            try:code,result=self.queue.get_nowait()
            except queue.Empty:
                self.timer=self.root.after(70,complete)
                return
            if code==102:
                self.status.config(text=view+' · '+result)
                self.timer=self.root.after(25,complete)
                return
            self.timer=None
            self.rendering=False
            self.patch_button.config(state='normal')
            self.loot_button.config(state='normal')
            self.studio_button.config(state='normal')
            self.sync_visual()
            if code<0:
                self.status.config(text=view+' · '+result)
                return
            try:
                self.opener(result)
                self.status.config(text='Offline '+view.lower()+' · '+str(result))
            except OSError:
                self.status.config(text='Open the local report manually · '+str(result))
        self.thread=threading.Thread(target=render,daemon=False)
        self.thread.start()
        self.timer=self.root.after(70,complete)

    def can_compare(self):
        return bool(self.r and (self.r.get('linked') or self.r['changes']))

    def change_grid(self,obj,changes,start=0,follow=None):
        """Use a common scale per A/B pair. Missing values never draw a zero bar."""
        uid=obj.get('uid','')
        context=balance.CONTEXT.get(uid)
        if context:
            textline(self.panel,context[0],MINT,True,11,560)
            textline(self.panel,context[1],TEXT,False,11,555)
        grid=panel(self.panel,FIELD,padx=5,pady=4)
        grid.pack(fill='x',pady=(9,5))
        for col,weight in enumerate((42,20,20,18)):
            grid.columnconfigure(col,weight=weight,uniform='balance')
        channels={c['channel'] for c in changes}
        metric='Effect' if len(channels)!=1 else 'Effect   /   '+next(iter(channels))
        for col,(s,color) in enumerate(((metric,DIM),('A · Before',WARN),('B · After',MINT),('Change',DIM))):
            heading(grid,s,10,color,True).grid(row=0,column=col,sticky='w',padx=9,pady=6)
        # Use a common scale across the backpack tooltip and modifier where units agree.
        scale_all=None
        if context and len({balance.FIELDS.get((c['b'] or c['a'])['attr'],('', '', None))[2] for c in changes})==1:
            scale_all=max(abs(Decimal(v['raw'])) for c in changes for v in (c['a'],c['b']) if v)
        if not follow:self.change_cells={}
        for j,c in enumerate(changes,1):
            label,left,right,diff=balance.display_change(c,uid)
            if len(channels)>1:label=c['channel']+' · '+label
            def activate(event,index=start+j-1):
                if follow:self.follow(follow)
                else:self.line_detail(index)
            values=[abs(Decimal(v['raw'])) if v else None for v in (c['a'],c['b'])]
            scale=(scale_all or max(values)) if None not in values else None
            for col,s in enumerate((label,left,right,diff.replace(' PP',' pp'))):
                cell=panel(grid,'#192938' if j%2 else '#12202d',padx=9,pady=8)
                cell.grid(row=j,column=col,sticky='nsew',pady=1)
                if not follow:self.change_cells.setdefault(start+j-1,[]).append(cell)
                color=(TEXT,WARN,MINT,TEXT)[col]
                if col==3 and s.startswith(('+','-')):color=MINT if s[0]=='+' else WARN
                size=11 if col==0 or len(s)>8 else 14
                t=heading(cell,s,size,color,True,wraplength=208 if col==0 else 90,justify='left')
                t.pack(anchor='w',expand=True)
                if col in (1,2) and scale:
                    bar=panel(cell,BORDER,height=4)
                    bar.pack(fill='x',pady=(5,0))
                    panel(bar,color).place(relwidth=float(values[col-1]/scale),relheight=1)
                def bind(widget):
                    widget.config(cursor='hand2')
                    widget.bind('<Button-1>',activate)
                    for ch in widget.winfo_children():bind(ch)
                bind(cell)
        return grid

    def linked_changes(self):
        textline(self.panel,'Linked changes',MINT,True,12)
        for link in self.r['linked']:
            target=insights.item(self.db,link['k'])
            paths=link['paths']
            stable=len(paths)==2
            label=link['name'][:43]+'  ·  '+(link['status'] if stable else 'Reference in '+next(iter(paths)).upper()+' only')
            small_button(self.panel,label+'  ↗',lambda k=link['k']:self.follow(k)).pack(anchor='w',pady=4)
            if stable and target['changes']:
                self.change_grid(target['b'] or target['a'],target['changes'][:5],follow=link['k'])
                if len(target['changes'])>5:textline(self.panel,'Open the linked entry for all changes.',DIM,False,9)
            if self.mode.get()=='Balance':continue
            for s,path in paths.items():
                route=' → '.join(Path(h['path']).name+' L'+str(h['line']) for h in path)
                textline(self.panel,s.upper()+' · '+route+' → '+Path(target[s]['path']).name,DIM,False,9,575)
        textline(self.panel,'Select a linked entry or row to inspect it. Interactive view includes source paths. pp = percentage points.',DIM,False,9,570)

    def reward_summary(self,info):
        p=self.panel
        if info['announcement']:
            box=panel(p,FIELD,padx=12,pady=8)
            box.pack(fill='x',pady=6)
            textline(box,'POLAR LIGHT    /    Ubisoft · TU Y8S4.1 · Dec 16, 2026',MINT,True,10)
            textline(box,info['announcement'],TEXT,False,11)
        for notice in info['notice']:textline(p,notice,WARN)
        textline(p,'Export B   /   '+self.meta['labels'][1],TEXT,True,12)
        textline(p,'Static references only. Group chances and weights do not establish live drop rates.',DIM,False,9)
        for label,content in info['summary']:
            row=panel(p,FIELD,padx=10,pady=4)
            row.pack(fill='x',pady=2)
            heading(row,label,10,MINT,True,width=20).pack(side='left',anchor='n')
            textline(row,content,TEXT,width=500)
        if not info['summary']:textline(p,'No supported direct reward or loot reference found.',DIM)
        for table in info['tables']:
            key=monitor.find_key(self.db,table['path'])
            small_button(p,table['label']+'  ·  '+table['name']+'  →',lambda key=key:self.follow(key)).pack(anchor='w',pady=3)
        if info.get('nextPath'):
            key=monitor.find_key(self.db,info['nextPath'])
            small_button(p,'Next bounty  →',lambda key=key:self.follow(key)).pack(anchor='w',pady=3)

    def structural_changes(self,info):
        p=self.panel
        changes=info['changes']
        textline(p,info['summary'],TEXT,True,13,565)
        for note in info['notes']:textline(p,note,DIM,False,10,570)
        if not changes:return
        nav=panel(p)
        nav.pack(fill='x',pady=(8,4))
        count=len(changes)
        self.offset=min(self.offset,count-1)
        if self.offset:small_button(nav,'← Previous',lambda:self.field_page(-5)).pack(side='left')
        if self.offset+5<count:small_button(nav,'Next →',lambda:self.field_page(5)).pack(side='right')
        heading(nav,f'Field evidence   ·   {self.offset+1}–{min(count,self.offset+5)} of {count:,}',10,MINT,True).pack(side='left',padx=4)
        for c in changes[self.offset:self.offset+5]:
            card=panel(p,FIELD,padx=10,pady=7)
            card.pack(fill='x',pady=4)
            head=c['label']+'    /    '+('Explicit override' if c.get('default') else c['op'])
            if c['field']!=c['label']:head+='    ·    '+c['field']
            textline(card,head,TEXT,True,10,535)
            if ' / ' in c['context']:
                textline(card,keychanges.trail(c)[-155:],DIM,False,9,535)
            pair=panel(card,FIELD)
            pair.pack(fill='x')
            for i,s in enumerate('ab'):
                pair.columnconfigure(i,weight=1,uniform='diff')
                box=panel(pair,'#192938',padx=9,pady=5)
                box.grid(row=0,column=i,sticky='nsew',padx=(0,4))
                value,where=keychanges.display(c,s)
                title=s.upper()+' · '+self.meta['labels'][i]+('   /   '+where if where else '')
                textline(box,title,MINT if i else WARN,True,9,241)
                textline(box,value[:260]+('…' if len(value)>260 else ''),TEXT,True,11,245)
            if 'default' in c:
                d=c['default']
                textline(card,f"Default · {d['path']} · L{d['line']}  /  L{d['inheritanceLine']}",DIM,False,9,535)
        textline(p,'Open Source diff for the original lines or Change list for all field changes.',DIM,False,9,565)

    def compare(self):
        r=self.r
        p=self.panel
        a,b=r['a'],r['b']
        o=b or a
        if r.get('rewardInfo'):self.reward_summary(r['rewardInfo'])
        if self.r.get('blueprint'):
            self.blueprint_sets()
            self.acquisition()
        if o['uid'] and not self.can_compare() and not self.field_diff:textline(p,'UID   '+o['uid'],MINT,False,9)
        if o['category'] in previews.VISUALS:
            small_button(p,'View images  →',lambda:self.show('Images')).pack(anchor='w',pady=6)
        if o.get('sprite') or o.get('icon') or o['category'] in previews.VISUALS:
            self.miniature(o,'b' if b else 'a')
        for note in r['notes'][:3]:textline(p,note,WARN)
        impact=player_impact.for_record(self.db,r,self.field_diff,self.raw)
        if impact:
            card=panel(p,'#122c30',padx=11,pady=8)
            card.pack(fill='x',pady=(1,9))
            textline(card,'Player impact   ·   '+impact['basis'],MINT,True,10,542)
            textline(card,impact['text'],TEXT,False,11,542)
            if impact['sources']:
                textline(card,'See Change list for the matching rules and source lines.',DIM,False,9,542)
        if r.get('linked'):self.linked_changes()
        if r['changes']:
            self.offset=min(self.offset,len(r['changes'])-1)
            self.change_grid(o,r['changes'][self.offset:self.offset+5],self.offset)
            nav=panel(p)
            nav.pack(fill='x',pady=2)
            if self.offset:small_button(nav,'←',lambda:self.field_page(-5)).pack(side='left')
            if self.offset+5<len(r['changes']):small_button(nav,'Next →',lambda:self.field_page(5)).pack(side='right')
            hint='Select a row for raw values'
            if any(balance.display_change(c,o['uid'])[3].endswith(' PP') for c in r['changes'][self.offset:self.offset+5]):
                hint+='   ·   pp = percentage points'
            heading(nav,hint,9,DIM).pack(side='left',padx=5)
            self.source=textline(p,'',DIM,False,10,555)
            self.line_detail(self.offset)
        elif self.field_diff:
            self.structural_changes(self.field_diff)
        elif r.get('linked'):
            pass
        elif not a or not b:
            textline(p,'Only present in export '+('B' if b else 'A'),MINT,True,13)
            textline(p,'A definition in the export does not establish availability in the game.',DIM)
        elif 'Presentation' in r['tags']:
            textline(p,'Review presentation',TEXT,True,13)
            textline(p,'A text or image reference changed. Open Images to compare any available previews.',DIM)
        else:
            textline(p,'No numeric changes could be matched reliably.',DIM)
        if o['category']=='Blueprint':
            self.recipe()
        if r['series'] and not self.field_diff:textline(p,'New flags   ·   '+'  /  '.join(r['series'][:3]),WARN,False,9)
        if a and b and a['name']!=b['name']:textline(p,a['name']+' → '+b['name'],MINT)
        if a and b and a['sprite']!=b['sprite']:
            textline(p,'Sprite ID   ·   '+str((a['sprite'] or ['–'])[0])+'   →   '+str((b['sprite'] or ['–'])[0]),MINT)
        textline(p,'Source files',TEXT,True,11)
        if o['uid'] and (self.can_compare() or self.field_diff):textline(p,'UID   '+o['uid'],DIM,False,9,555)
        for label,record in zip('AB',(a,b)):
            if record:
                textline(p,label+'   '+record['path'],DIM,False,9,555)
                if record['path']!=o['path']:
                    small_button(p,'Open A',lambda rec=record:self.open_query(Query(rec['path']))).pack(anchor='w')
        if not r['changes']:
            for label,rec in zip('AB',(a,b)):
                if rec:textline(p,label+'   SHA-256   '+rec['sha'],DIM,False,9)

    def blueprint_sets(self):
        groups={}
        for side,info in self.r['blueprint'].items():
            if 'review' in info:
                textline(self.panel,side.upper()+' · '+info['review'],WARN)
            if 'set' not in info:continue
            group=info['set']
            identity=(group['k'],group['type'],group['name'])
            groups.setdefault(identity,[]).append(side.upper())
        for (key,kind,name),sides in groups.items():
            label=' + '.join(sides)+'   ·   '+kind+'    /    '+name+'   ↗'
            b=small_button(self.panel,label,lambda k=key:self.follow(k))
            b.configure(bg='#1a433e',fg=MINT,anchor='w',font=('Segoe UI',11,'bold'),wraplength=545)
            side=sides[-1].lower()
            target=insights.item(self.db,key)[side]
            try:
                from PIL import ImageTk
                pic,_=previews.preview(self.raw,self.sources['ab'.index(side)],side,target,40)
                if pic:
                    icon=ImageTk.PhotoImage(pic,master=self.root)
                    self.images.append(icon)
                    b.config(image=icon,compound='left',text='    '+label)
            except (ImportError,ValueError,OSError,tk.TclError,KeyError,OverflowError):
                pass
            b.pack(fill='x',pady=(0,7))

    def acquisition(self):
        for side,info in self.r['blueprint'].items():
            routes=info.get('acquisition',[])
            textline(self.panel,side.upper()+'   /   How to obtain',TEXT,True,12)
            if not routes:
                textline(self.panel,'Source unknown · No verified acquisition route found.',DIM)
            for route in routes:
                textline(self.panel,route['title'],MINT if route['kind']!='pool' else WARN,True,12,560)
                textline(self.panel,route['basis']+'   ·   '+route['note'],DIM,False,10,555)
        small_button(self.panel,'View source evidence  →',lambda:self.show('Details')).pack(anchor='w',pady=6)

    def recipe(self):
        for i,side in enumerate('ab'):
            obj=self.r[side]
            if not obj or not obj.get('doc'):continue
            entries=definitions.details(direct(self.raw,obj['doc']))
            for label,value,line,uid in entries:
                if label not in ('Result','Condition'):continue
                prefix=f'{side.upper()} · Line {line} · {label}   '
                if uid:
                    hits=self.db.execute('''select l.k,o.name from locations l join objects o on l.k=o.k
                        where l.side=? and l.uid=? limit 2''',(i,uid)).fetchall()
                    if len(hits)==1:
                        k,name=hits[0]
                        small_button(self.panel,prefix+name[:46]+'  ↗',lambda k=k:self.follow(k)).pack(anchor='w',pady=3)
                        continue
                textline(self.panel,prefix+value,MINT)
        textline(self.panel,'Open Details to see recipe fields and the description from the export.',DIM,False,9)

    def details(self):
        p=self.panel
        textline(p,'Text and values in the definition',TEXT,True,13)
        textline(p,'Line numbers point to explicit values. Placeholders and internal names are preserved. Inherited values and unlock conditions may be missing.',DIM,False,9)
        for side in 'ab':
            obj=self.r[side]
            textline(p,side.upper()+' · '+self.meta['labels']['ab'.index(side)],MINT if side=='b' else WARN,True,12)
            if not obj or not obj.get('doc') or obj['category']=='File':
                textline(p,'No parsed text definition.',DIM)
                continue
            link=self.r.get('blueprint',{}).get(side,{})
            for route in link.get('acquisition',[]):
                textline(p,route['title'],MINT,True,11,555)
                textline(p,route['basis']+'   ·   '+route['note'],TEXT,False,10,555)
                if route.get('url'):
                    textline(p,route['confirmed']+'   ·   '+route['url'],DIM,False,9,555)
                for e in route['evidence']:
                    textline(p,f"{e['path']}   ·   Line {e['line']}\n{e['field']}",DIM,False,9,560)
            if 'set' in link:
                group=link['set']
                origin=group if group['via']=='membership' else link['item']
                textline(p,group['type']+' · '+group['name'],MINT,True)
                textline(p,f"Line {group['line']} · {origin['path']}",DIM,False,9,575)
            body=direct(self.raw,obj['doc'])
            info=definitions.details(body)
            for label,value,n,uid in info[:25]:
                textline(p,f'Line {n} · {label}   '+value[:1700]+('…' if len(value)>1700 else ''),TEXT,False,10,590)
            if len(info)>25:textline(p,'See Source diff for additional fields.',DIM)
            if obj.get('roots')==1 and len(body)<1000000:
                vals,unsafe=definitions.values(body)
                shown=[v for k,v in vals.items() if k not in unsafe]
                if shown:
                    textline(p,'Numeric fields including unchanged values',DIM,True,10)
                    for v in shown[:25]:
                        label=v['label'].replace(obj['internal'].lower()+'_','')
                        shown_value=v['raw']
                        if v['attr'] in balance.FIELDS and v['key']=='myValue':
                            row=balance.field_row('',None,v,[{},{}],obj['uid'])
                            label=row['label']
                            shown_value=row['b']['display']+row['unit']+'   (raw '+v['raw']+')'
                        textline(p,f"Line {v['line']} · {v['channel']} · {label}   {shown_value}",MINT if v['channel']=='PvP' else TEXT,False,10,590)
                if len(shown)>25:textline(p,'Showing the first 25 numeric fields. Open Source diff for all lines.',DIM)
                if not shown and not info:textline(p,'No matching fields found. Open Source diff to inspect the file.',DIM)
            elif not info:textline(p,'Open Source diff to inspect this file.',DIM)

    def field_page(self,step):
        self.offset=max(0,self.offset+step)
        self.show()

    def line_detail(self,i):
        c=self.r['changes'][i]
        for n,cells in self.change_cells.items():
            color='#203b46' if i==n else '#192938' if (n-self.offset)%2==0 else '#12202d'
            for cell in cells:
                cell.config(bg=color)
                for child in cell.winfo_children():
                    if isinstance(child,tk.Label):child.config(bg=color)
        parts=[s+' · Line '+str(v['line'])+'   '+v['raw'] if v else s+' · missing' for s,v in zip('AB',(c['a'],c['b']))]
        uid=(self.r['b'] or self.r['a'])['uid']
        self.source.config(text=balance.display_change(c,uid)[0]+'   /   '+c['channel']+'    ·    '+'    →    '.join(parts)+'\n'+c['field'][-190:])

    def graph(self):
        p=self.panel
        tools=panel(p)
        tools.pack(fill='x')
        self.links=insights.relations(self.db,self.key,self.include.get())
        self.incoming=[r for r in self.links if r['direction']=='in']
        self.outgoing=[r for r in self.links if r['direction']=='out']
        self.npages=max(1,(max(len(self.incoming),len(self.outgoing))+3)//4)
        self.graphpage=min(self.graphpage,self.npages-1)
        tk.Checkbutton(tools,variable=self.include,text='Show includes',bg=PANEL,fg=TEXT,selectcolor=FIELD,activebackground=PANEL,
            activeforeground=MINT,font=('Segoe UI',10),command=lambda:self.graph_move(-self.npages)).pack(side='left')
        if self.npages>1:
            small_button(tools,'→',lambda:self.graph_move(1)).pack(side='right')
            heading(tools,f'  {self.graphpage+1} / {self.npages}  ',10,DIM).pack(side='right')
            small_button(tools,'←',lambda:self.graph_move(-1)).pack(side='right')
        textline(p,'Select a node to open it. Unresolved targets open a reference search. A and B show source line numbers.',DIM,False,9)
        self.graph_area=tk.Canvas(p,bg=FIELD,highlightthickness=0,height=330)
        self.graph_area.pack(fill='both',expand=True,pady=5)
        self.graph_area.bind('<Configure>',self.draw_graph)
        self.graph_hint=textline(p,'Arrows show reference direction. Hover over a node to see its field and full name.',MINT,False,9)

    def graph_move(self,amount):
        self.graphpage=max(0,min(self.npages-1,self.graphpage+amount))
        self.show()

    def draw_graph(self,event=None):
        c=self.graph_area
        c.delete('all')
        width,height=c.winfo_width(),c.winfo_height()
        cx,cy=width/2,height/2
        span=max(95,min(width*.138,149))
        c.create_text(14,18,anchor='w',fill=DIM,text=f'INCOMING   {len(self.incoming)}',font=('Segoe UI',9,'bold'))
        c.create_text(width-14,18,anchor='e',fill=DIM,text=f'OUTGOING   {len(self.outgoing)}',font=('Segoe UI',9,'bold'))
        for direction,links in enumerate((self.incoming,self.outgoing)):
            xx=width-span-12 if direction else span+12
            subset=links[self.graphpage*4:self.graphpage*4+4]
            for i,r in enumerate(subset):
                yy=31+(height-33)*(i+.5)/len(subset)
                color=WARN if r['k'].startswith('?:') else MINT if not r['lines'][0] else '#8dbce3' if r['lines'][1] else '#ffae73'
                x1,x2=(cx+span,xx-span) if direction else (xx+span,cx-span)
                y1,y2=(cy,yy) if direction else (yy,cy)
                c.create_line(x1,y1,(x1+x2)/2,y1,(x1+x2)/2,y2,x2,y2,fill=color,width=1.5,smooth=True,arrow='last')
                group=f'node{direction}_{i}'
                c.create_rectangle(xx-span,yy-28,xx+span,yy+28,fill=PANEL,outline=color,tags=group)
                cap=max(10,int((2*span-18)/7.6))
                title=r['name'] if len(r['name'])<=cap else r['name'][:cap-1]+'…'
                c.create_text(xx,yy-9,text=title,fill=TEXT,font=('Segoe UI',9,'bold'),tags=group)
                lines=' · '.join(s+' '+str(n) for s,n in zip('AB',r['lines']) if n)
                c.create_text(xx,yy+10,text=lines,fill=color,font=('Consolas',9),tags=group)
                c.tag_bind(group,'<Button-1>',lambda e,k=r['k']:self.follow(k))
                c.tag_bind(group,'<Enter>',lambda e,r=r:self.graph_hint.config(text=r['kind']+'   ·   '+r['name'][:95]))
        obj=self.r['b'] or self.r['a']
        c.create_rectangle(cx-span,cy-40,cx+span,cy+40,fill='#143b38',outline=MINT,width=2)
        c.create_text(cx,cy,text=obj['name'][:38],fill=MINT,width=span*2-12,justify='center',font=('Segoe UI',10,'bold'))
        if not self.links:
            c.create_text(cx,cy+66,text='No resolved references · Try includes or full-text search',fill=DIM)

    def assets(self):
        try:
            from PIL import ImageTk
        except ImportError:
            textline(self.panel,'Install Pillow to preview images.',WARN)
            return
        if (self.r['b'] or self.r['a'])['category'] in previews.VISUALS:
            sides=[(i,s) for i,s in enumerate('ab') if self.r[s]]
            strip=panel(self.panel)
            strip.pack(fill='x',pady=6)
            for column,(i,s) in enumerate(sides):
                part=panel(strip,FIELD,padx=12,pady=10)
                part.grid(row=0,column=column,sticky='nsew',padx=4)
                strip.columnconfigure(column,weight=1,uniform='cols')
                self.cosmetic_side(part,i,s,len(sides)==1)
            return
        textline(self.panel,'Local image preview   /   Click to zoom',TEXT,True,12)
        textline(self.panel,'.rejuice checks direct icons first. A sprite requires a matching atlas and sprite ID.',DIM)
        strip=panel(self.panel)
        strip.pack(fill='both',expand=True,pady=10)
        for i,s in enumerate('ab'):
            part=panel(strip,FIELD,padx=12,pady=10)
            part.grid(row=0,column=i,sticky='nsew',padx=4)
            strip.columnconfigure(i,weight=1,uniform='cols')
            textline(part,s.upper()+' · '+self.meta['labels'][i],MINT if i else WARN,True)
            obj=self.r[s]
            try:
                pic,reason=previews.preview(self.raw,self.sources[i],s,obj,200)
            except Exception as e:pic,reason=None,error_text(e)
            if pic:
                image=ImageTk.PhotoImage(pic,master=self.root)
                self.images.append(image)
                widget=tk.Label(part,image=image,bg=FIELD,cursor='hand2')
                widget.pack(pady=8)
                widget.bind('<Button-1>',lambda event,i=i,s=s,obj=obj:zoom.show(self.root,self.meta['labels'][i],previews.preview(self.raw,self.sources[i],s,obj,2048)[0]))
            textline(part,reason,TEXT,True,10,285)
            if obj:
                textline(part,obj.get('icon') or (obj['sprite'][1] if obj.get('sprite') else obj['path']),DIM,False,9,270)
        textline(self.panel,'Images come from each export folder. Unresolved references have no preview.',DIM,False,9)

    def cosmetic_side(self,part,i,side,single):
        from PIL import Image,ImageTk
        width=570 if single else 255
        limit=340 if single else 235
        textline(part,side.upper()+' · '+self.meta['labels'][i],MINT if i else WARN,True,width=width)
        source=self.sources[i]
        obj=self.r[side]
        try:
            choices=previews.variants(self.raw,source,side,obj)
            if not choices:
                pic,reason=previews.preview(self.raw,source,side,obj,limit)
                if pic:
                    photo=ImageTk.PhotoImage(pic,master=self.root)
                    self.images.append(photo)
                    widget=tk.Label(part,image=photo,bg=FIELD,cursor='hand2')
                    widget.pack(pady=8)
                    widget.bind('<Button-1>',lambda event:zoom.show(self.root,self.meta['labels'][i],previews.preview(self.raw,source,side,obj,2048)[0]))
                    textline(part,reason,DIM,width=width)
                else:
                    textline(part,'No matching image. Check the images folder for this export.',WARN,width=width)
                return
        except Exception as exc:
            textline(part,error_text(exc),WARN,width=width)
            return
        bar=panel(part,FIELD)
        bar.pack(anchor='w',pady=6)
        art=tk.Label(part,bg=FIELD,fg=WARN)
        art.pack(pady=8)
        caption=textline(part,'',TEXT,True,width=width)
        path=textline(part,'',DIM,False,9,width)
        def original():
            try:
                if selected not in previews.variants(self.raw,source,side,obj):
                    raise ValueError('The selected image is no longer available.')
                self.opener(selected['path'])
            except (OSError,ValueError) as exc:
                self.status.config(text='Image · '+error_text(exc))
        launch=small_button(part,'Open original  ↗',original)
        launch.pack(anchor='w',pady=5)
        def enlarge(event):
            try:
                if selected not in previews.variants(self.raw,source,side,obj):raise ValueError('Image unavailable.')
                zoom.show(self.root,selected['relative'],previews.read_picture(selected['path'],2048)[0])
            except (OSError,ValueError,Image.DecompressionBombError):self.status.config(text='Image unavailable.')
        art.configure(cursor='hand2')
        art.bind('<Button-1>',enlarge)
        textline(part,'Click image to zoom',DIM,width=width)
        buttons=[]
        selected=None
        def display(index):
            nonlocal selected
            selected=choices[index]
            for j,b in enumerate(buttons):
                b.configure(bg='#205348' if j==index else '#223344',fg=MINT if j==index else TEXT)
            path.config(text='images/'+selected['relative'])
            launch.configure(state='disabled')
            try:
                pic,(w,h)=previews.read_picture(selected['path'],limit)
                art.image=ImageTk.PhotoImage(pic,master=self.root)
                art.config(image=art.image,text='')
                line=selected['line']
                caption.config(text=f"{w:,} × {h:,} px   ·   "+selected['field']+(f'   ·   Line {line}' if line else ''))
                launch.configure(state='normal')
            except (ValueError,OSError,Image.DecompressionBombError):
                art.config(image='',text='Image unavailable')
                caption.config(text=selected['field'])
        for j,v in enumerate(choices):
            b=small_button(bar,v['label'],lambda j=j:display(j))
            cols=4 if single else 2
            b.grid(row=j//cols,column=j%cols,padx=(0,5),pady=2)
            buttons.append(b)
        display(0)

    def saved(self):
        return self.watch.execute('SELECT needle,note FROM watch WHERE k=?',(self.key,)).fetchone()

    def watch_form(self):
        p=self.panel
        saved=self.saved() or ('','')
        textline(p,'Watch across versions',TEXT,True,13)
        textline(p,'This entry stays on your watchlist for future comparisons. .rejuice follows a unique object UID across moves and otherwise uses the relative path.',DIM)
        textline(p,'Optional text to check',MINT,True)
        self.needle=tk.StringVar(value=saved[0])
        entry(p,self.needle,32).pack(fill='x',ipady=6)
        textline(p,'Enter a string such as myQuality to search the entire file. A missing match may indicate an inherited value.',DIM,False,9)
        textline(p,'Private note',MINT,True)
        self.note=tk.StringVar(value=saved[1])
        entry(p,self.note,32).pack(fill='x',ipady=6)
        self.outcome=textline(p,'',WARN,True)
        actions=panel(p)
        actions.pack(fill='x',pady=9)
        button(actions,'Save and check',self.store_watch,True).pack(side='left')
        button(actions,'Remove',self.unwatch).pack(side='left',padx=7)
        if self.saved():self.outcome.config(text='Current comparison   ·   '+monitor.outcome(self.raw,self.r,saved[0]))
        small_button(actions,'View history',self.history).pack(side='left')
        textline(p,'Key   '+self.key,DIM,False,9)

    def history(self):
        top=tk.Toplevel(self.root)
        branding.window_icon(top)
        top.configure(bg=BG,padx=15,pady=15)
        top.title('.rejuice · Watch history')
        textline(top,(self.r['b'] or self.r['a'])['name'],MINT,True,13)
        textline(top,'Search text   ·   '+(self.needle.get() or 'Change status'),DIM)
        t=ttk.Treeview(top,show='headings',columns=('time','sources','result'),height=9)
        for col,title,w in [('time','Date and time',155),('sources','Comparison',380),('result','Finding',155)]:
            t.heading(col,text=title,anchor='w')
            t.column(col,width=w)
        for row in monitor.timeline(self.folder.parent,self.key,self.needle.get().strip()):
            t.insert('', 'end',values=row)
        t.pack(fill='both',expand=True)

    def store_watch(self):
        monitor.save(self.watch,self.key,self.r,self.needle.get(),self.note.get())
        self.update_watch()
        if self.mode.get()=='Watchlist':
            self.refresh()
            return
        self.outcome.config(text='Saved   ·   '+monitor.outcome(self.raw,self.r,self.needle.get().strip()))
        self.tabs['Watch'].config(text='★ Watching')

    def update_watch(self):
        n=self.watch.execute('select count(*) from watch').fetchone()[0]
        self.tiles['Watchlist'].config(text=f'Watchlist   {n}')

    def unwatch(self):
        monitor.remove(self.watch,self.key)
        self.update_watch()
        if self.mode.get()=='Watchlist':self.refresh()
        else:self.show()

    def export(self):
        if self.args()!=self.last:
            self.status.config(text='Select Search to apply your filters before exporting.')
            return
        if self.mode.get() in ('Watchlist','File groups'):
            data=self.rows
        else:
            # One page with full source evidence. The scope is explicit in the filename and metadata.
            data=[]
            for row in self.rows:
                evidence=insights.item(self.db,row['k'])
                if row['status']=='Other change':
                    evidence['fieldDiff']=keychanges.evidence(self.db,self.raw,row['k'],evidence)
                impact=player_impact.for_record(self.db,evidence,evidence.get('fieldDiff'),self.raw)
                if impact:evidence['playerImpact']=impact
                if row['k'] in self.reward_rows:evidence['rewardInfo']=self.reward_rows[row['k']]
                for link in evidence.get('linked',[]):
                    target=insights.item(self.db,link['k'])
                    link['evidence']={k:target[k] for k in ('a','b','changes','notes')}
                data.append(dict(row,evidence=evidence))
        content=json.dumps(dict(run=self.meta['id'],filters=self.last,total=self.total,
              page=self.page+1,count=len(data),records=data),ensure_ascii=False,indent=2)
        def choose(name):
            return filedialog.asksaveasfilename(parent=self.root,title='Downloads unavailable · Save JSON as',
                 initialfile=name,defaultextension='.json',filetypes=[('JSON files','*.json')],confirmoverwrite=True)
        try:
            path=page_export.save(content,self.page+1,choose)
        except OSError as exc:
            self.status.config(text='JSON export failed · '+error_text(exc))
            return
        self.status.config(text=f'{len(data)} entries saved · {path}' if path else 'JSON export canceled.')

    def close(self):
        if self.closed:return
        self.closed=True
        self.stop.set()
        if self.timer:self.root.after_cancel(self.timer)
        for c in self.children:
            if not c.closed:c.close()
        if self.watch:self.watch.close()
        if self.db:self.db.close()
        if self.ctx:self.ctx.__exit__(None,None,None)
        self.root.destroy()
