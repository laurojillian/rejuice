"""Local gallery of new cosmetic references. Keep the original media in the export."""
from branding import report_html
import json
import os
from pathlib import Path
import tempfile
from urllib.parse import quote

import engine, insights, previews


def link(folder,path):
    try:
        return quote(Path(os.path.relpath(path,folder)).as_posix(),safe='/')
    except ValueError:  # Separate local volumes on Windows.
        return path.as_uri()


def build(folder,db,raw,root,stop):
    from PIL import Image
    folder=Path(folder).resolve()
    entries=[]
    for key, in db.execute("""select k from objects where status='B only'
            and category in ('Cosmetic','Outfit') order by category,name collate nocase,k"""):
        engine.check(stop)
        obj=insights.item(db,key)['b']
        images=[]
        for v in previews.variants(raw,root,'b',obj):
            if v['path'].suffix.lower() not in ('.png','.webp','.jpg','.jpeg'):continue
            try:
                with Image.open(v['path']) as im:
                    w,h=im.size
                    if w*h>33000000 or im.format not in ('PNG','WEBP','JPEG'):continue
            except (OSError,ValueError,Image.DecompressionBombError):continue
            images.append(dict(label=v['label'],field=v['field'],line=v['line'],width=w,height=h,
                               relative=v['relative'],url=link(folder,v['path'])))
        kind={'WeaponSkinItem':'Skin','ArmorItem':'Apparel','PatchItem':'Patch','VanitySet':'Outfit'}.get(obj['typ'],obj['category'])
        entries.append(dict(name=obj['name'],kind=kind,path=obj['path'],uid=obj['uid'],images=images))
    if not entries:raise ValueError('This comparison has no new cosmetic or outfit records.')
    payload=dict(labels=insights.metadata(raw)['labels'],entries=entries)
    data=json.dumps(payload,ensure_ascii=True,separators=(',',':')).replace('<',r'\u003c')
    template=Path(__file__).with_name('cosmetics.html').read_text('utf8')
    path=folder/'Cosmetics.html'
    with tempfile.TemporaryDirectory(dir=folder) as tmp:
        output=Path(tmp)/path.name
        output.write_text(report_html(template).replace('__DATA__',data),'utf8')
        engine.check(stop)
        output.replace(path)
    return path
