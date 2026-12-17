"""Restartable definition parsing. The finished file index is immutable."""
import itertools,json,sqlite3
from contextlib import closing,contextmanager
from engine import check
from lookup import direct
from definitions import describe,CORE
from performance import exclusive

@contextmanager
def collect(folder,raw,db,stop,progress,run):
    path=folder/'.definitions.sqlite3'
    with exclusive(folder/'.definitions.lock'),closing(sqlite3.connect(path)) as spool:
        spool.executescript('''pragma journal_mode=WAL; pragma synchronous=normal; pragma cache_size=-24576;
            create table if not exists checkpoint(version text,position integer,done integer);
            create table if not exists parsed(side integer,path text,uid text,payload text,refs text);
        ''')
        version=run+'/1'
        state=spool.execute('select * from checkpoint').fetchone()
        if not state or state[0]!=version:
            spool.execute('delete from checkpoint')
            spool.execute('delete from parsed')
            spool.execute('insert into checkpoint values(?,0,0)',(version,))
            spool.commit()
            state=(version,0,0)
        if not state[2]:
            predicate="(f.path glob '*/game system data/juice/*' or f.path glob 'game system data/juice/*' or f.ext in ("+','.join('?'*len(CORE))+")) and f.ext!='.decompiled' and (f.da is not null or f.db is not null)"
            sql=f"""select f.id,f.path,f.da,f.db,a.sha,b.sha from files f
                left join a on a.path=f.path left join b on b.path=f.path
                where f.id>? and {predicate} order by f.id"""
            count=raw.execute('select count(*) from files f where f.id>? and '+predicate,(state[1],*CORE)).fetchone()[0]
            for idx,(pos,p,da,dbid,ha,hb) in enumerate(raw.execute(sql,(state[1],*CORE))):
                check(stop)
                if idx%250==0:
                    phase='Remaining definitions' if state[1] else 'Definitions'
                    progress(4+60*idx/max(1,count),f'{phase} · {idx:,} / {count:,}')
                parsed={}
                for i,(ident,h) in enumerate(((da,ha),(dbid,hb))):
                    if not ident:continue
                    if ident not in parsed:
                        text=direct(raw,ident)
                        if not text or len(text)>8000000 or not raw.execute('select length(body) from docs where id=?',(ident,)).fetchone()[0]:continue
                        parsed[ident]=describe(p,text)
                    obj,refs=parsed[ident]
                    item=dict(obj,sha=h.hex(),doc=ident)
                    spool.execute('insert into parsed values(?,?,?,?,?)',(i,p,item['uid'],json.dumps(item,separators=(',',':')),json.dumps(list(refs))))
                if (idx+1)%1000==0:
                    spool.execute('update checkpoint set position=?',(pos,))
                    spool.commit()
            spool.execute('update checkpoint set done=1')
            spool.commit()
        check(stop)
        progress(64,'Matching identifiers')
        spool.set_progress_handler(lambda:int(stop.is_set()),25000)
        try:
            spool.executescript("""
                create temp table hits as select uid,side,count(*) n from parsed where uid!='' group by uid,side;
                create temp table duplicates as select distinct uid from hits where n>1;
                create temp table pairs as select rowid as seq,
                case when uid!='' and uid not in (select uid from duplicates) then 'u:'||uid else 'p:'||path end k
                from parsed;
                create index temp.by_key on pairs(k);
            """)
            n=spool.execute('select count(distinct k) from pairs').fetchone()[0]
            unique=spool.execute('select count(*) from hits').fetchone()[0]
            def records():
                sql='select k,side,path,uid,payload,refs from pairs join parsed on parsed.rowid=pairs.seq order by k'
                for key,rows in itertools.groupby(spool.execute(sql),lambda v:v[0]):
                    pair=[None,None]
                    for _,side,p,uid,payload,refs in rows:
                        item=json.loads(payload)
                        item['duplicate']=bool(uid and key.startswith('p:'))
                        pair[side]=item
                        db.execute('insert into locations values(?,?,?,?)',(side,p,uid,key))
                        db.executemany('insert into edges values(?,?,?,?,?)',((side,p,*ref) for ref in json.loads(refs)))
                    yield key,pair
            yield n,unique,records()
        except sqlite3.OperationalError:
            check(stop)
            raise
        finally:spool.set_progress_handler(None,0)
