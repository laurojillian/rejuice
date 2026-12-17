"""Bounded text sections for exports too large for the general reader buffer."""
import codecs,hashlib,sqlite3,zlib,os
from pathlib import Path
from engine import check,reparse

SECTION_LINES=1200
SECTION_BYTES=768*1024

def decode_file(f):
    sample=f.read(4096)
    f.seek(0)
    if sample.startswith((codecs.BOM_UTF16_LE,codecs.BOM_UTF16_BE)):
        return 'utf-16'
    if b'\0' in sample or any(0<x<8 for x in sample[:2048]):return None
    return 'utf-8-sig'

def chunks(f,encoding,sha,stop):
    decoder=codecs.getincrementaldecoder(encoding)('strict')
    text=''
    while True:
        check(stop)
        buf=f.read(512*1024)
        sha.update(buf)
        text+=decoder.decode(buf,final=not buf)
        if '\0' in text:raise UnicodeError('binary')
        while True:
            if len(text)<SECTION_BYTES and text.count('\n')<SECTION_LINES:break
            sample=text[:SECTION_BYTES]
            pieces=sample.split('\n',SECTION_LINES)
            if len(pieces)>SECTION_LINES:
                end=len(sample)-len(pieces[-1])
            else:end=sample.rfind('\n')+1 or len(sample)
            yield text[:end]
            text=text[end:]
        if not buf:break
    if text:yield text

def add_text(db,path,sha,stop):
    row=db.execute('SELECT id FROM docs WHERE digest=?',(sha,)).fetchone()
    if row:return row[0]
    with path.open('rb') as src:
        encoding=decode_file(src)
        if not encoding:return None
        doc=db.execute("INSERT INTO docs(digest,body) VALUES(?,X'')",(sha,)).lastrowid
        digest=hashlib.sha256()
        base=0
        # Discover binary data or decoding errors before writing FTS rows.
        try:
            for block in chunks(src,encoding,digest,stop):pass
        except UnicodeError:
            db.execute('DELETE FROM docs WHERE id=?',(doc,))
            return None
        if digest.digest()!=sha:raise ValueError(f'Source file changed · {path}')
        src.seek(0)
        digest=hashlib.sha256()
        for seq,text in enumerate(chunks(src,encoding,digest,stop)):
            blob=zlib.compress(text.encode('utf-8'),1)
            part=db.execute('INSERT INTO sections(doc,seq,base,body) VALUES(?,?,?,?)',(doc,seq,base,blob)).lastrowid
            db.execute('INSERT INTO sectionwords(rowid,body) VALUES(?,?)',(part,text))
            base+=text.count('\n')
        if digest.digest()!=sha:raise ValueError(f'Source file changed · {path}')
    return doc

def complete(db,roots,stats,stop,progress):
    db.execute('CREATE TABLE sections(id INTEGER PRIMARY KEY,doc INTEGER,seq INTEGER,base INTEGER,body BLOB,UNIQUE(doc,seq))')
    db.execute("""CREATE VIRTUAL TABLE sectionwords USING fts5(body,content='',detail=none,
        columnsize=0,tokenize='unicode61 remove_diacritics 0')""")
    big=[]
    for i,side in enumerate('ab'):
        big.extend((i,side,*rec) for rec in db.execute(f"SELECT path,size,sha FROM {side} WHERE kind='L'"))
    stats['large']=[0,0]
    for j,(i,side,rel,size,sha) in enumerate(big):
        check(stop)
        path=roots[i]/rel
        if j%5==0:progress(97+0.9*j/len(big),f'Large files · {j+1} / {len(big)}')
        if not path.is_relative_to(roots[i]) or '..' in Path(rel).parts or any(reparse(p.lstat()) for p in (path,*path.parents)):
            raise ValueError(f'Check source path · {rel}')
        doc=add_text(db,path,sha,stop)
        if not doc:continue
        db.execute(f"UPDATE {side} SET doc=?,kind='T' WHERE path=?",(doc,rel))
        db.execute(f"UPDATE files SET d{side}=?,category='T' WHERE path=?",(doc,rel))
        kinds=stats['kinds'][i]
        kinds.setdefault('T',[0,0])
        for k,sign in [('L',-1),('T',1)]:
            kinds[k][0]+=sign
            kinds[k][1]+=sign*size
        stats['large'][i]+=1
    stats['docs']=db.execute('SELECT count(*) FROM docs').fetchone()[0]

def blocks(db,doc):
    for seq,base,body in db.execute('SELECT seq,base,body FROM sections WHERE doc=? ORDER BY seq',(doc,)):
        yield seq,base,zlib.decompress(body).decode('utf-8')

def contains(db,doc,needle,stop,paths=False):
    previous=''
    for seq,base,text in blocks(db,doc):
        check(stop)
        folded=text.casefold()
        if paths:folded=folded.replace('\\','/')
        if needle in previous+folded:return True
        previous=folded[-len(needle):]
    return False

def matches(db,words):
    found=None
    for word in words:
        ids={row[0] for row in db.execute("""SELECT DISTINCT doc FROM sections
            WHERE id IN (SELECT rowid FROM sectionwords WHERE sectionwords MATCH ?)""",('"'+word+'"',))}
        found=ids if found is None else found&ids
        if not found:break
    return found or set()
