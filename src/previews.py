"""Read local export images and exact game sprite coordinates for Tk display."""
from pathlib import Path,PurePosixPath
import base64,hashlib,io,re
from lookup import direct
from engine import reparse

def sprite_id(name):
    value=0
    for byte in name.lower().encode('utf-8'):
        value=((value^byte)*214013+2531011)&0xffffffff
    return value-(1<<32) if value>=1<<31 else value

def clean(path):
    p=PurePosixPath(path.replace('\\','/'))
    if (p.is_absolute() or ':' in str(p) or not p.name or '\0' in str(p)
            or any(part.endswith((' ','.')) for part in p.parts)):
        raise ValueError('Invalid relative image path')
    return p

def local(base,rel):
    path=base/clean(rel)
    try:
        if any(reparse(p.lstat()) for p in (*reversed(path.parents),path)) or not path.is_file():return None
    except OSError:return None
    return path

def image_root(root):
    root=Path(root)
    if root.name.lower()=='images':return root
    return (root.parent if root.name.lower()=='raw_files' else root)/'images'


def image_path(root,ref,shortened=False):
    """Match only the declared filename and consecutive trailing directories."""
    ref=clean(ref)
    base=image_root(root)
    def candidates(tail):
        for ext in ('.png','.webp','.dds','.jpg','.jpeg'):
            match=local(base,str(tail.with_suffix(ext)))
            if match:yield match
    start=1 if ref.parts[0].lower()=='hunter' and len(ref.parts)>1 else 0
    for i in range(start+1):
        path=next(candidates(PurePosixPath(*ref.parts[i:])),None)
        if path:return path
    if shortened:
        # Some Hunter exports omit a different number of parent directories for each image.
        found={p for i in range(start+1,len(ref.parts)) for p in candidates(PurePosixPath(*ref.parts[i:]))}
        if len(found)==1:return found.pop()
    return None


VISUALS=('Cosmetic','Outfit')
FIELDS={'myCustomPreviewTexture':'Preview','myIcon':'Icon','myImage':'Bundle',
        'mySpotlightImage':'Spotlight','myLargeSpotlightTexture':'Large spotlight',
        'mySkinTexture':'Skin texture','myColorTexture':'Color texture','myNormalTexture':'Normal map'}
IMAGE_FIELD=re.compile(r'^(my\w+)\s+(?:=\s*)?"?([^"]+\.(?:dds|png|webp|jpe?g))"?$',re.I)


def references(db,obj):
    """Keep the original field and line. Do not infer identity from display names."""
    fields={}
    if obj.get('doc') and db is not None:
        for n,line in enumerate(direct(db,obj['doc']).splitlines(),1):
            m=IMAGE_FIELD.fullmatch(line.strip())
            if m and m[1] in FIELDS:fields.setdefault(m[1],{}).setdefault(m[2],n)
    if obj.get('icon') and 'myIcon' not in fields:fields['myIcon']={obj['icon']:None}
    for key,label in FIELDS.items():
        values=fields.get(key,{})
        if len(values)==1:
            ref,line=next(iter(values.items()))
            yield key,label,ref,line


def variants(db,root,side,obj):
    """Resolve local image files for one item on one side, with no cross-export fallback."""
    if not root or not obj:return []
    root=Path(root)
    if not root.is_absolute() or str(root).startswith(('\\\\','//')):return []
    if side not in ('a','b'):raise ValueError('Invalid side')
    base=image_root(root)
    result=[]
    seen=set()
    for key,label,ref,line in references(db,obj):
        try:
            path=image_path(root,ref,shortened=True)
            if not path or path in seen:continue
            relative=path.relative_to(base).as_posix()
            if db is not None and path.is_relative_to(root):
                # A season-wide index can include the image itself. Check it before displaying it.
                indexed=path.relative_to(root).as_posix().lower()
                row=db.execute(f'SELECT sha FROM {side} WHERE path=?',(indexed,)).fetchone()
                if row:
                    with path.open('rb') as src:
                        if not row[0] or hashlib.file_digest(src,'sha256').digest()!=row[0]:continue
            seen.add(path)
            result.append(dict(label=label,field=key,line=line,ref=ref,path=path,relative=relative))
        except (ValueError,OSError):continue
    return result


def read_picture(path,limit,slot=None):
    from PIL import Image
    with Image.open(path) as original:
        w,h=original.size
        if w*h>33000000:raise ValueError('Preview too large')
        if slot:
            x,y,width,height=slot
            box=(round(x*w),round(y*h),round((x+width)*w),round((y+height)*h))
            if not (0<=box[0]<box[2]<=w and 0<=box[1]<box[3]<=h):raise ValueError('Sprite outside atlas')
            pic=original.crop(box).convert('RGBA')
        else:pic=original.convert('RGBA')
        pic.thumbnail((limit,limit),Image.Resampling.LANCZOS)
        return pic,(w,h)


def sprite_info(db,side,sprite,root=None):
    assert side in ('a','b')
    number,sheet=sprite
    sheet=clean(sheet)
    if sheet.suffix.lower()!='.spritesheet':return None
    path=str(sheet)+'.decompiled'
    if db is not None:
        rows=db.execute(f'SELECT doc FROM {side} WHERE path IN (?,?)',(path,'raw_files/'+path)).fetchall()
        if len(rows)!=1 or not rows[0][0]:return None
        text=direct(db,rows[0][0])
    else:
        # The lightweight profiles never build an index. Read only the declared sidecar.
        if not root:return None
        f=local(root,path)
        if not f or f.stat().st_size>8*1024*1024:return None
        text=f.read_text('utf-8-sig')
    textures=re.findall(r'\bmyTexture\s*=\s*F?"([^"]+)"',text)
    if len(textures)!=1:return None
    found=[]
    for block in re.findall(r'\{([^{}]*myName[^{}]*)\}',text):
        name=re.search(r'myName\s*=\s*"([^"]+)"',block)
        if not name or sprite_id(name[1])!=number:continue
        ratios=dict(re.findall(r'\bmy([XYWH])\s*=\s*([0-9eE+.\-]+)',block))
        if len(ratios)!=4 or found:return None
        slot=tuple(float(ratios[x]) for x in 'XYWH')
        if not all(0<=v<=1 for v in slot):return None
        found.append((textures[0],name[1],slot))
    return found[0] if len(found)==1 else None

def _icon_picture(db,root,side,ref,limit,slot=None):
    """Use converted images first, then an exact, readable texture in raw_files."""
    from PIL import Image
    if side not in ('a','b'):raise ValueError('Invalid side')
    rel=clean(ref)
    if rel.suffix.lower() not in ('.dds','.png','.webp','.jpg','.jpeg','.bmp'):return None
    img=image_path(root,ref)
    if not img:
        raw=root if root.name.lower()=='raw_files' else root/'raw_files'
        img=local(raw,ref)
    if not img:img=image_path(root,ref,shortened=True)
    if not img:return None
    if db is not None and img.is_relative_to(root):
        key=img.relative_to(root).as_posix()
        row=db.execute(f'SELECT sha FROM {side} WHERE path=?',(key,)).fetchone()
        if row:
            with img.open('rb') as f:
                if not row[0] or hashlib.file_digest(f,'sha256').digest()!=row[0]:return None
    pic,_=read_picture(img,limit,slot)
    # A red-only channel on opaque black encodes coverage, not the icon color.
    # Preserve real color artwork and any existing transparency.
    red,green,blue,alpha=pic.getextrema()
    if green[1]==blue[1]==0 and red[0]==0 and red[1] and alpha[0]==255:
        mask=pic.getchannel('R')
        pic=Image.new('RGBA',pic.size,'white')
        pic.putalpha(mask)
    return pic


class IconBank:
    """One report, one cache per side. Embed each rendered PNG only once."""
    def __init__(self,db,roots,limit,images=None):
        self.db=db
        self.roots=roots
        self.limit=limit
        self.images={} if images is None else images
        self.cache={}

    def add(self,side,obj):
        if not obj:return ''
        icon=obj.get('icon') or ''
        sprite=tuple(obj.get('sprite') or ())
        cosmetic=obj.get('category') in VISUALS
        if not (icon or sprite or cosmetic):return ''
        # Cosmetic variants depend on the definition, even when two icons match.
        ref=(side,icon,sprite)
        if not cosmetic and ref in self.cache:return self.cache[ref]
        from PIL import Image
        key=''
        try:
            pic,_=preview(self.db,self.roots[side],side,obj,self.limit)
            if pic is not None:
                out=io.BytesIO()
                pic.save(out,format='PNG')
                data=out.getvalue()
                key=hashlib.sha256(data).hexdigest()[:24]
                if key not in self.images:
                    self.images[key]='data:image/png;base64,'+base64.b64encode(data).decode('ascii')
        except (OSError,ValueError,Image.DecompressionBombError,OverflowError,KeyError):
            pass
        if not cosmetic:self.cache[ref]=key
        return key


def preview(db,root,side,obj,limit=180):
    """Return display pixels, evidence and file identity. Original exports are never written."""
    from PIL import Image
    if not obj:return None,'No entry'
    if not root:return None,'No export path'
    if side not in ('a','b'):raise ValueError('Invalid side')
    root=Path(root)
    if not root.is_absolute() or str(root).startswith(('\\\\','//')):return None,'No local path'
    if obj.get('category') in VISUALS:
        choices=variants(db,root,side,obj)
        for choice in choices:
            try:
                pic,_=read_picture(choice['path'],limit)
                return pic,choice['label']+' · '+choice['relative']
            except (ValueError,OSError,Image.DecompressionBombError):continue
        if obj.get('icon') or not obj.get('sprite'):return None,'No matching cosmetic image'
    if obj.get('icon'):
        try:
            pic=_icon_picture(db,root,side,obj['icon'],limit)
            if pic is not None:return pic,'Icon · '+Path(obj['icon']).name
        except (OSError,ValueError,Image.DecompressionBombError,OverflowError):
            pass
    if obj.get('sprite'):
        try:
            info=sprite_info(db,side,obj['sprite'],root)
            if info:
                texture,label,slot=info
                pic=_icon_picture(db,root,side,texture,limit,slot)
                if pic is not None:return pic,label+' · '+str(obj['sprite'][0])
        except (OSError,ValueError,Image.DecompressionBombError,OverflowError):
            pass
    if obj.get('path','').lower().endswith(('.png','.jpg','.jpeg','.dds','.webp','.bmp')):
        img=local(root,obj['path'])
        title=Path(obj['path']).name
        if img and obj.get('sha'):
            with img.open('rb') as src:
                if hashlib.file_digest(src,'sha256').hexdigest()!=obj['sha']:return None,'File differs from indexed version'
        if img:return read_picture(img,limit)[0],title
    return None,'No matching image'
