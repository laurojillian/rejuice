"""Read local export images and exact game sprite coordinates for Tk display."""
from pathlib import Path,PurePosixPath
import hashlib,re
from lookup import direct
from engine import reparse

def sprite_id(name):
    value=0
    for byte in name.lower().encode('utf-8'):
        value=((value^byte)*214013+2531011)&0xffffffff
    return value-(1<<32) if value>=1<<31 else value

def clean(path):
    p=PurePosixPath(path.replace('\\','/'))
    if p.is_absolute() or '..' in p.parts or ':' in str(p) or not p.name:raise ValueError('Invalid relative image path')
    return p

def local(base,rel):
    path=base/clean(rel)
    try:
        if not path.is_file() or any(reparse(p.lstat()) for p in (path,*path.parents)):return None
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


def sprite_info(db,side,sprite):
    assert side in ('a','b')
    number,sheet=sprite
    path=str(clean(sheet))+'.decompiled'
    r=db.execute(f'SELECT doc FROM {side} WHERE path IN (?,?) order by length(path) limit 1',(path,'raw_files/'+path)).fetchone()
    if not r or not r[0]:return None
    text=direct(db,r[0])
    texture=re.search(r'myTexture\s*=\s*"([^"]+)"',text)
    if not texture:return None
    found=[]
    for block in re.findall(r'\{([^{}]*myName[^{}]*)\}',text):
        name=re.search(r'myName\s*=\s*"([^"]+)"',block)
        if not name or sprite_id(name[1])!=number:continue
        ratios=dict(re.findall(r'\bmy([XYWH])\s*=\s*([0-9eE+.\-]+)',block))
        if len(ratios)!=4:continue
        found.append((texture[1],name[1],tuple(float(ratios[x]) for x in 'XYWH')))
    return found[0] if len(found)==1 else None

def preview(db,root,side,obj,limit=180):
    """Return display pixels, evidence and file identity. Original exports are never written."""
    from PIL import Image
    if not obj:return None,'No entry'
    if not root:return None,'No export path'
    root=Path(root)
    if not root.is_absolute() or str(root).startswith(('\\\\','//')):return None,'No local path'
    slot=None
    img=None
    title=''
    if obj.get('category') in VISUALS:
        choices=variants(db,root,side,obj)
        for choice in choices:
            try:
                pic,_=read_picture(choice['path'],limit)
                return pic,choice['label']+' · '+choice['relative']
            except (ValueError,OSError,Image.DecompressionBombError):continue
        if obj.get('icon') or not obj.get('sprite'):return None,'No matching cosmetic image'
    if obj.get('icon'):
        img=image_path(root,obj['icon'])
        title='Icon · '+Path(obj['icon']).name
    if not img and obj.get('sprite'):
        info=sprite_info(db,side,obj['sprite'])
        if info:
            texture,label,slot=info
            img=image_path(root,texture)
            title=label+' · '+str(obj['sprite'][0])
    if not img and obj.get('path','').lower().endswith(('.png','.jpg','.jpeg','.dds','.webp','.bmp')):
        img=local(root,obj['path'])
        title=Path(obj['path']).name
        if img and obj.get('sha'):
            with img.open('rb') as src:
                if hashlib.file_digest(src,'sha256').hexdigest()!=obj['sha']:return None,'File differs from indexed version'
    if not img:return None,'No matching image'
    return read_picture(img,limit,slot)[0],title
