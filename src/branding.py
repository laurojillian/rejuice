"""Shared .rejuice desktop and offline report artwork."""
import base64
from functools import lru_cache
import os
from pathlib import Path
import tkinter as tk

ASSETS=Path(__file__).resolve().parent/'assets'/'rejuice'
ICO=ASSETS/'Rejuice.ico'


def app_id():
    """Give the Windows taskbar an identity separate from the Python interpreter."""
    if os.name=='nt':
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID('Rejuice.GameFilesInspector')


def window_icon(window):
    if os.name=='nt':
        window.iconbitmap(str(ICO))
        if isinstance(window,tk.Tk):
            window.iconbitmap(default=str(ICO))
    else:
        window.iconphoto(isinstance(window,tk.Tk),tk.PhotoImage(master=window,file=str(ASSETS/'PNG/Rejuice-64.png')))


def logo(parent,size=32):
    # Use the supplied pixel-aligned sizes, including the simplified small variants.
    scale=max(1,parent.winfo_fpixels('1i')/96)
    px=min((28,32,40,48,64,96,128),key=lambda n:abs(n-size*scale))
    image=tk.PhotoImage(master=parent,file=str(ASSETS/f'PNG/Rejuice-{px}.png'))
    widget=tk.Label(parent,image=image,bg=parent['bg'],borderwidth=0,highlightthickness=0)
    widget.image=image
    widget.pack(side='left',padx=(0,10))
    return widget


@lru_cache(maxsize=3)
def uri(name):
    media='svg+xml' if name.endswith('.svg') else 'png'
    return 'data:image/'+media+';base64,'+base64.b64encode((ASSETS/name).read_bytes()).decode('ascii')


def report_html(template):
    """Embed the exact assets so an exported report can move to another computer."""
    icons=('<link rel="icon" type="image/png" sizes="32x32" href="'+uri('PNG/Rejuice-32.png')+'">'
           '<link rel="icon" type="image/svg+xml" sizes="any" href="'+uri('Rejuice-Tray.svg')+'">')
    mark=('<img class="rejuice-mark" alt="" width="34" height="34" src="'+uri('Rejuice.svg')+'">')
    css=('header img.rejuice-mark{width:34px;height:34px;flex:none;vertical-align:middle;margin-right:9px}'
         '.nav .brand img.rejuice-mark,header>img.rejuice-mark{margin-right:0}'
         '@media(max-width:600px){header img.rejuice-mark{width:26px;height:26px;margin-right:5px}}')
    word='<img class="rj-type" width="92" height="25" alt=".rejuice" src="'+uri('Wordmark-DarkBG.svg')+'">'
    css+='header img.rj-type,.nav img.rj-type{width:92px;height:25px;vertical-align:middle;object-fit:contain;flex:none;margin:0}@media(max-width:600px){header img.rj-type,.nav img.rj-type{width:72px;height:20px}}'
    template=template.replace('<!--REJUICE-MARK--><strong>.rejuice</strong>','<!--REJUICE-MARK-->'+word).replace('<!--REJUICE-MARK-->.rejuice','<!--REJUICE-MARK-->'+word)
    return (template.replace('<title>',icons+'<title>',1).replace('</style>',css+'</style>',1)
            .replace('<!--REJUICE-MARK-->',mark,1))

def lockup(parent):
    from PIL import Image,ImageTk
    scale=min(1.65,max(1,parent.winfo_fpixels('1i')/96))
    w=int(176*scale)
    with Image.open(ASSETS/'Logo-DarkBG.png') as src:
        art=ImageTk.PhotoImage(src.resize((w,round(w*src.height/src.width)),Image.Resampling.LANCZOS),master=parent)
    label=tk.Label(parent,image=art,bg=parent['bg'],bd=0,highlightthickness=0)
    label.image=art
    label.pack(side='left',padx=(0,10))

class Ridge(tk.Canvas):
    def __init__(self,parent):
        super().__init__(parent,height=102,bg='#0b1b25',bd=0,highlightthickness=0)
        self.row=None
        self.img=None
        self.bind('<Configure>',self.paint)
    def show(self,record):
        self.row=record
        self.paint()
    def paint(self,*a):
        import json
        from PIL import ImageTk,Image
        w,h=self.winfo_width(),self.winfo_height()
        if w<50:return
        if not self.img or self.img.width()!=w or self.img.height()!=h:
            with Image.open(ASSETS/'Ridgeline.png') as src:
                self.img=ImageTk.PhotoImage(src.resize((w,h),Image.Resampling.LANCZOS),master=self)
        self.delete('all')
        self.create_image(0,0,image=self.img,anchor='nw')
        def line(x,y,txt,size,fg,limit=0):
            import tkinter.font as font
            face=('Segoe UI',size,'bold')
            if limit:
                f=font.Font(self,font=face)
                if f.measure(txt)>limit:
                    while txt and f.measure(txt+'…')>limit:txt=txt[:-1]
                    txt+='…'
            self.create_text(x,y,text=txt,font=face,fill=fg,anchor='w')
        r=self.row
        title='Compare two builds' if not r else '   →   '.join(json.loads(r['labels']))
        if h<75:
            line(17,h/2,title,12,'#eaf6ff',w*.66)
            return
        line(18,18,'SELECTED COMPARISON    /    '+r['profile'].upper() if r else 'GAME FILES INSPECTOR',9,'#66efd7',w*.62)
        line(17,48,title,16,'#f4fcff',w*.68)
        if r:
            counts=json.loads(r['summary'])['counts']
            line(18,80,f'{counts[1]:,} changed      /      {counts[3]:,} added      /      {counts[2]:,} removed      /      {counts[0]:,} unchanged',10,'#c7dddF',w*.71)
        else:
            line(18,80,'Choose matching export folders or open a saved workspace.',10,'#c7dddf',w*.66)
