"""Rows and line evidence for two synchronized panes."""
from difflib import SequenceMatcher
from lookup import direct,tokens,MODES,snippet
import segments
import re
from engine import check

LINES=200

class Evidence:
    def __init__(self,db,row,q,stop,section=None):
        self.row=row
        self.texts=[]
        self.markers=[]
        self.changes=[]
        self.positions=[]
        self.matches=[]
        self.mode=q.mode
        self.term=q.text.strip()
        self.simple=False
        self.bases=[0,0]
        self.section=0
        self.parts=1
        self.hits=[]
        docs=[row['da'],row['db']]
        counts=[db.execute('SELECT count(*) FROM sections WHERE doc=?',(doc,)).fetchone()[0] if doc else 0 for doc in docs]
        if max(counts):
            self.parts=max(counts)
            if isinstance(section,tuple):
                self.section,self.hits=section
            elif self.mode in MODES[1:4]:
                needles=[v.casefold() for v in tokens(self.term)] if self.mode==MODES[1] else [self.term.casefold()]
                matches=set()
                for i,doc in enumerate(docs):
                    if counts[i] and row['mask']&(1<<i):
                        for seq,base,text in segments.blocks(db,doc):
                            check(stop)
                            folded=text.casefold()
                            if any(n in folded for n in needles):matches.add(seq)
                self.hits=sorted(matches)
                if self.hits:self.section=self.hits[0]
            elif docs[0] and docs[1] and docs[0]!=docs[1]:
                first=db.execute("""SELECT x.seq FROM sections x LEFT JOIN sections y
                    ON y.doc=? AND x.seq=y.seq WHERE x.doc=? AND (y.doc IS NULL OR x.body<>y.body)
                    ORDER BY x.seq LIMIT 1""",(docs[1],docs[0])).fetchone()
                if first:self.section=first[0]
        for i,doc in enumerate(docs):
            check(stop)
            if counts[i]:
                part=db.execute('SELECT base,body FROM sections WHERE doc=? AND seq=?',(doc,self.section)).fetchone()
                body=None
                if part:
                    self.bases[i]=part[0]
                    body=snippet(part[1])
            else:body=direct(db,doc) if self.section==0 else None
            self.texts.append(body.splitlines() if body is not None else [])
        a,b=self.texts
        self.simple=max(len(a),len(b))>20000 or len(a)*len(b)>150000000
        if a==b or not a or not b or self.simple:
            ops=[('position',0,len(a),0,len(b))]
        else:
            ops=SequenceMatcher(None,a,b).get_opcodes()
        if self.mode==MODES[1]:
            words=tokens(self.term)
            pattern='|'.join(re.escape(w) for w in sorted(words,key=len,reverse=True))
        elif self.mode in MODES[2:4]:
            pattern=re.escape(self.term)
            if self.mode==MODES[3]:
                pattern=r'[/\\]'.join(re.escape(s) for s in self.term.replace('\\','/').split('/'))
        else:pattern=None
        self.pattern=re.compile(pattern,re.I) if pattern else None
        for op,i,j,p,t in ops:
            for n in range(max(j-i,t-p)):
                if n%1024==0:check(stop)
                ai=i+n if i+n<j else None
                bi=p+n if p+n<t else None
                left=a[ai] if ai!=None else None
                right=b[bi] if bi!=None else None
                index=len(self.positions)
                self.positions.append((ai,bi))
                if left!=right:self.changes.append(index)
                if self.pattern and ((row['mask']&1 and left and self.pattern.search(left)) or
                                     (row['mask']&2 and right and self.pattern.search(right))):
                    self.matches.append(index)
        self.focus=self.matches[0] if self.matches else self.changes[0] if self.changes else 0
    def line(self,n,side):
        i=self.positions[n][side]
        if i is None:return ''
        line=self.texts[side][i]
        if len(line)>18000:
            m=self.pattern.search(line) if self.pattern else None
            start=max(0,m.start()-150) if m else 0
            line=('… ' if start else '')+line[start:start+18000]+' …'
        return f'{self.bases[side]+i+1:>6}  '+line.replace('\x00','�')
