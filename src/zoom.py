"""Local pan and zoom for resolved image previews."""
import tkinter as tk
from desktop import panel,button,heading,BG,FIELD,TEXT,DIM,MINT
from PIL import Image,ImageTk
import branding

def show(parent,title,pic):
    if not pic:return
    win=tk.Toplevel(parent,bg=BG)
    branding.window_icon(win)
    win.title('.rejuice   /   '+title)
    win.geometry(f'{min(960,win.winfo_screenwidth()-95)}x{min(760,win.winfo_screenheight()-110)}')
    row=panel(win,BG,padx=12,pady=10);row.pack(fill='x')
    view=tk.Canvas(win,bg=FIELD,highlightthickness=0,cursor='fleur')
    view.pack(fill='both',expand=True)
    label=heading(row,'',10,MINT,True);label.pack(side='left')
    level=None
    def draw(scale=None):
        nonlocal level
        w,h=max(20,view.winfo_width()),max(20,view.winfo_height())
        if scale is None:scale=min((w-10)/pic.width,(h-10)/pic.height)
        level=min(max(.05,scale),12,4096/max(pic.size))
        size=tuple(max(1,round(n*level)) for n in pic.size)
        image=pic.resize(size,Image.Resampling.LANCZOS)
        view.art=ImageTk.PhotoImage(image,master=win)
        view.delete('all')
        width,height=max(w,size[0]),max(h,size[1])
        view.create_image(width/2,height/2,image=view.art)
        view.configure(scrollregion=(0,0,width,height))
        view.xview_moveto((width-w)/2/width);view.yview_moveto((height-h)/2/height)
        label.configure(text=f'{pic.width} × {pic.height} px    /    {level:.0%}')
    def change(n):draw((level or 1)*n)
    for text,fn in [('Fit',draw),('100%',lambda:draw(1)),('＋',lambda:change(1.25)),('−',lambda:change(.8))]:
        button(row,text,fn).pack(side='right',padx=3)
    heading(row,'Scroll to zoom   ·   Drag to pan',9,DIM).pack(side='right',padx=10)
    view.bind('<Configure>',lambda e:draw(level))
    view.bind('<MouseWheel>',lambda e:change(1.25 if e.delta>0 else .8))
    view.bind('<ButtonPress-1>',lambda e:view.scan_mark(e.x,e.y))
    view.bind('<B1-Motion>',lambda e:view.scan_dragto(e.x,e.y,gain=1))
    win.bind('<Escape>',lambda e:win.destroy())
    return win
