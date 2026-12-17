"""Chart for the selected Game Files result. Database work runs in the search worker."""
from contextlib import closing, nullcontext
from pathlib import Path
import json
import tkinter as tk
from tkinter import ttk
from decimal import Decimal
import balance, definitions, insights, monitor
from desktop import panel, heading, button, BG, PANEL, FIELD, TEXT, DIM, MINT, WARN, BORDER
from engine import check
from lookup import direct


def direct_pair(raw,row):
    """Allow a local, matching single definition before the analysis index exists."""
    if not row['da'] or not row['db']:return
    docs=[direct(raw,row['d'+s]) for s in 'ab']
    if not all(docs) or sum(map(len,docs))>=4000000:return
    a,b=[dict(definitions.describe(row['path'],text)[0],doc=row['d'+s],sha=row['h'+s])
         for s,text in zip('ab',docs)]
    if not a['uid'] or a['uid']!=b['uid']:return
    return dict(a=a,b=b,**definitions.analyze(a,b,*docs))


def prepare(folder,raw,ev,stop,full=False,mode='',section=None,cache=None):
    """Read the exact selected path, including linked values when the cache is ready."""
    row=ev.row
    if ev.parts>1:return None
    roots=[Path(json.loads(raw.execute('select val from meta where key=?',(s,)).fetchone()[0])[0]) for s in 'ab']
    cached=insights.ready(folder)
    with closing(insights.open_cache(folder)) if cached else nullcontext(None) as db:
        key=monitor.find_key(db,row['path']) if db else 'f:'+row['path']
        indexed=not key.startswith('f:')
        record=insights.item(db,key) if indexed else direct_pair(raw,row)
        if not record:return None
        check(stop)
        report=balance.Report(db,raw,roots,quick=True)
        if cached:
            if cache is None:cache={}
            if 'types' not in cache:cache['types']=balance.dictionaries(db,raw)
            report.types=cache['types']
        check(stop)
        entry=report.entry(key,record)
        if not entry:return None
        if not full:return entry,report.icons.get(entry['icon'])
        html=report.render(key,mode,section) if indexed else report.page([entry],mode,1,section)
        check(stop)
        return balance.write(folder,html,'File-Chart.html')


def delta(v):
    a,b=v['a'],v['b']
    if not a or not b:return ('Added' if b else 'Removed','')
    if not v['changed']:return ('Unchanged','')
    x,y=Decimal(a['raw']),Decimal(b['raw'])
    diff=y-x
    scale=100 if v['unit']=='%' else 1
    sign='+' if diff>0 else '−'
    d=sign+format(abs(diff*scale).normalize(),'f')+(' pp' if scale==100 else v['unit'])
    rel=sign+f'{abs(diff/x)*100:,.2f}% relative' if x else ''
    return d,rel


def stack_pair(rows):
    result=[]
    for kind in ('rate','cap'):
        matching=[r for r in rows if r['kind']==kind]
        if len(matching)!=1:return
        r=matching[0]
        if not all(r[s] and r[s]['value']>=0 for s in 'ab'):return
        if kind=='cap' and not all(r[s]['value'].is_integer() and 0<r[s]['value']<=100000 for s in 'ab'):return
        result.append(r)
    return result


def display(value):
    return f'{value:,.4f}'.rstrip('0').rstrip('.')


class Chart:
    def __init__(self,parent,owner,entry,icon):
        self.owner=owner
        self.entry=entry
        self.frame=panel(parent,FIELD,padx=12,pady=8)
        self.frame.pack(fill='both',expand=True)
        self.header=panel(self.frame,FIELD)
        self.header.pack(fill='x')
        self.rows=[]
        self.page=0
        self.per_page=4
        self.mode='Base'
        self.section=0
        self.stack=None
        self.icon=None
        if icon:
            try:
                self.icon=tk.PhotoImage(data=icon.split(',',1)[1],master=parent)
                self.icon=self.icon.subsample(max(1,(max(self.icon.width(),self.icon.height())+43)//44))
                tk.Label(self.header,image=self.icon,bg=FIELD).pack(side='left',padx=(0,8))
            except tk.TclError:pass
        self.full=button(self.header,'Full chart  ↗',owner.full_chart)
        if entry:self.full.pack(side='right',padx=2)
        self.toggle=button(self.header,'',self.swap)
        self.title=heading(self.header,entry['name'] if entry else 'Text changes',14,TEXT,True)
        self.title.pack(side='left',fill='x',expand=True)
        if entry:
            parts=entry['sections']
            self.section=next((i for i,p in enumerate(parts) if any(v['changed'] for v in p['rows'])),0)
            if len(parts)>1:
                choices=[f"{i+1}   ·   "+(str(p['tier'])+' pc   ·   ' if p.get('tier') else '')+p['title'] for i,p in enumerate(parts)]
                self.selector=ttk.Combobox(self.frame,values=choices,state='readonly',style='Rejuice.TCombobox',width=24)
                self.selector.current(self.section)
                self.selector.pack(fill='x',pady=4)
                self.selector.bind('<<ComboboxSelected>>',lambda e:self.choose(self.selector.current()))
        self.bottom=panel(self.frame,FIELD)
        self.bottom.pack(side='bottom',fill='x')
        self.canvas=tk.Canvas(self.frame,bg=FIELD,height=200,width=100,highlightthickness=0)
        self.canvas.pack(fill='both',expand=True,pady=(5,0))
        self.canvas.bind('<Configure>',lambda e:self.draw())
        self.canvas.bind('<Button-1>',self.jump)
        self.actions=[]
        self.choose(self.section)

    def choose(self,index):
        self.section=index
        if self.entry:
            part=self.entry['sections'][index]
            rows=part['rows']
            row=next((r for r in rows if r['changed']),rows[0] if rows else {})
            self.mode=row.get('mode','Base')
            self.toggle.pack_forget()
            if len({v['mode'] for v in rows})>1:
                self.toggle.pack(side='right',before=self.full,padx=4)
        self.populate()

    def swap(self):
        self.mode='Base' if self.mode=='PvP' else 'PvP'
        self.populate()

    def populate(self):
        for w in self.bottom.winfo_children():w.destroy()
        self.page=0
        self.canvas.config(cursor="")
        self.stack=None
        if self.entry:
            part=self.entry['sections'][self.section]
            self.rows=[v for v in part['rows'] if v['mode']==self.mode]
            self.toggle.config(text='Show '+('PvP' if self.mode=='Base' else 'Base'))
            self.stack=stack_pair(self.rows)
        if self.stack:
            rate,cap=self.stack
            maximum=int(max(cap[s]['value'] for s in 'ab'))
            self.value=tk.IntVar(master=self.frame,value=int(cap['b']['value']))
            self.readout=heading(self.bottom,'',10,TEXT,True)
            self.readout.pack(side='left',padx=(0,12))
            self.slider=tk.Scale(self.bottom,orient='horizontal',variable=self.value,from_=0,to=maximum,
                bg=FIELD,fg=TEXT,troughcolor=BORDER,activebackground=MINT,highlightthickness=0,
                showvalue=False,sliderlength=15,width=13,command=lambda n:self.draw())
            self.slider.pack(side='left',fill='x',expand=True)
        elif self.rows:
            if len(self.rows)>1:
                for text,step in [('Next →',1),('←',-1)]:
                    control=button(self.bottom,text,lambda step=step:self.advance(step))
                    control.config(pady=2,padx=6)
                    if step==1:self.next=control
                    else:self.prev=control
            tip='pp = percentage points'
            if not self.entry['sections'][self.section]['paths']:tip+='    ·    Select a row to see its source lines'
            heading(self.bottom,tip,9,DIM).pack(side='left',fill='x',expand=True)
        self.draw()

    def advance(self,step):
        self.page=(self.page+step)%((len(self.rows)+self.per_page-1)//self.per_page)
        self.draw()

    def jump(self,event):
        for y1,y2,v in self.actions:
            if y1<=event.y<=y2:
                self.owner.source_row(v)
                return

    def text(self,x,y,text,fg=TEXT,size=10,bold=False,anchor='w',**kw):
        self.canvas.create_text(x,y,text=text,fill=fg,anchor=anchor,font=('Segoe UI',size,'bold' if bold else 'normal'),**kw)

    def rect(self,x,y,w,h,fill):
        self.canvas.create_rectangle(x,y,x+w,y+h,fill=fill,outline='')

    def draw(self):
        cv=self.canvas
        w,h=cv.winfo_width(),cv.winfo_height()
        if w<100 or h<50:return
        cv.delete('all')
        self.actions=[]
        for i,col in enumerate((WARN,MINT)):
            self.text(4+w*.5*i,12,'AB'[i]+'   '+self.owner.meta['labels'][i][:22],col,10,True)
        if self.entry:self.text(w-4,12,self.mode,DIM,10,True,'e')
        if not self.entry:
            ev=self.owner.ev
            self.text(4,45,'Line comparison'+(' · current block' if ev.parts>1 else ''),TEXT,12,True)
            high=max(1,len(ev.positions))
            for i,(name,count,color) in enumerate([('Differing lines',len(ev.changes),WARN),('Matching lines',high-len(ev.changes),MINT)]):
                y=75+35*i
                self.text(5,y,name)
                self.rect(w*.31,y-5,w*.49,10,BORDER)
                self.rect(w*.31,y-5,w*.49*count/high,10,color)
                self.text(w-5,y,f'{count:,}',color,11,True,'e')
            self.text(4,min(190,h-15),'No matched numeric fields. Use Text diff to inspect the original lines.',DIM,9,width=w-12)
            return
        if not self.rows:
            self.text(4,53,self.entry['sections'][self.section]['note'] or 'No comparable fields.',DIM,width=w-12)
            return
        if self.stack:
            self.draw_stacks(w,h)
            return
        part=self.entry['sections'][self.section]
        self.per_page=max(1,min(4,int((h-58)/70)))
        pages=(len(self.rows)+self.per_page-1)//self.per_page
        self.page=min(self.page,pages-1)
        if len(self.rows)>1:
            for ctl in (self.next,self.prev):
                if pages>1 and not ctl.winfo_manager():ctl.pack(side='right',padx=2)
                if pages==1 and ctl.winfo_manager():ctl.pack_forget()
            self.next.config(text=f'{self.page+1} / {pages} →')
        subset=self.rows[self.page*self.per_page:(self.page+1)*self.per_page]
        count=sum(v['changed'] for v in self.rows)
        title=part['title'] if part['paths'] else part['category']+' effects'
        self.text(4,42,title[:36],TEXT,11,True)
        self.text(w-4,42,f'{count} of {len(self.rows)} changed',DIM,10,False,'e')
        height=min(114,(h-61)/len(subset))
        for i,v in enumerate(subset):
            y=58+i*height
            self.rect(0,y,w,height-4,PANEL)
            if not part['paths']:self.actions.append((y,y+height-4,v))
            d,rel=delta(v)
            label=v['label']
            if len(label)>int(w/16):label=label[:int(w/16)-1]+'…'
            self.text(10,y+height*.20,label,TEXT,10,True)
            self.text(w-10,y+height*.20,d,MINT if d.startswith('+') else WARN if d.startswith('−') else DIM,10,True,'e')
            maximum=max([abs(v[s]['value']) for s in 'ab' if v[s]]+[1e-80])
            for j,(s,col) in enumerate(zip('ab',(WARN,MINT))):
                value=v[s]
                yy=y+height*(.49+.26*j)
                amount=value['display']+v['unit'] if value else '—'
                if len(amount)>13:amount=f"{value['value']:.5g}"+v['unit']
                self.text(10,yy,s.upper()+'   '+amount,col,10,True)
                if value:
                    self.rect(w*.26,yy-3,w*.44,6,BORDER)
                    self.rect(w*.26,yy-3,w*.44*abs(value['value'])/maximum,6,col)
                    self.text(w-10,yy,rel if j==0 else 'Lines '+str((v['a'] or {}).get('line','–'))+' → '+str(value['line']),DIM,9,False,'e')
        cv.config(cursor='hand2' if self.actions else '')

    def draw_stacks(self,w,h):
        rate,cap=self.stack
        n=self.value.get()
        self.readout.configure(text=f'Stacks applied   {n}')
        max_n=max(cap[s]['value'] for s in 'ab')
        high=max([rate[s]['value']*cap[s]['value'] for s in 'ab']+[1])
        for i,(s,col) in enumerate(zip('ab',(WARN,MINT))):
            x=i*w*.5
            v=rate[s]['value']
            limit=cap[s]['value']
            self.rect(x,28,w*.5-5,58,PANEL)
            self.text(x+10,45,f'{display(limit)} × {display(v)}%   ·   At cap',DIM,9,True)
            self.text(x+10,69,display(limit*v)+'%',col,17,True)
            self.text(x+w*.5-14,69,display(min(limit,n)*v)+'% now',TEXT,11,True,'e')
        self.text(3,104,'Damage / stack   '+delta(rate)[0]+'       Stack cap   '+delta(cap)[0],TEXT,10,True)
        self.text(w-6,104,'pp = percentage points',DIM,9,False,'e')
        top,bottom=129,h-27
        if bottom<=top+14:return
        px=lambda t:70+(w-92)*t/max_n
        py=lambda t:bottom-(bottom-top)*t/high
        cv=self.canvas
        for i in range(5 if bottom-top>115 else 3):
            y=high*i/(4 if bottom-top>115 else 2)
            self.text(62,py(y),display(y)+'%',DIM,9,False,'e')
            cv.create_line(70,py(y),w-22,py(y),fill=BORDER)
        for t in sorted({0,cap['a']['value'],cap['b']['value']}):
            self.text(px(t),bottom+14,display(t),DIM,9,False,'center')
        cv.create_line(px(n),top,px(n),bottom,fill=TEXT,dash=(3,4))
        for s,col in (('b',MINT),('a',WARN)):
            limit=cap[s]['value']
            v=rate[s]['value']
            cv.create_line(px(0),py(0),px(limit),py(v*limit),px(max_n),py(v*limit),
                width=3,fill=col,dash=(6,4) if s=='a' else ())
            x,y=px(n),py(v*min(limit,n))
            cv.create_oval(x-4,y-4,x+4,y+4,fill=col,outline=FIELD)
