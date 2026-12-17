"""English folder picker independent of Windows display language."""
import ctypes
import os
from pathlib import Path
import tkinter as tk
import branding
from tkinter import ttk
import catalog
from desktop import panel, heading, button, BG, PANEL, FIELD, TEXT, DIM, MINT, WARN

def local_drives():
    if os.name!='nt':return [Path('/')]
    return [Path(p) for p in os.listdrives() if ctypes.windll.kernel32.GetDriveTypeW(p) in (2,3,6)]

class FolderPicker:
    def __init__(self,parent,initial):
        self.result=None
        self.current=None
        self.drives=local_drives()
        self.window=w=tk.Toplevel(parent)
        branding.window_icon(w)
        w.title('.rejuice · Select an export folder')
        w.transient(parent)
        w.configure(bg=BG,padx=16,pady=16)
        w.geometry(f'{min(780,w.winfo_screenwidth()-80)}x{min(525,w.winfo_screenheight()-100)}')
        controls=panel(w,BG)
        controls.pack(fill='x')
        button(controls,'Up',lambda:self.show(self.current.parent if self.current else Path.home())).pack(side='left')
        button(controls,'Home',lambda:self.show(Path.home())).pack(side='left',padx=6)
        for drive in self.drives:
            button(controls,str(drive),lambda p=drive:self.show(p)).pack(side='left',padx=2)
        line=panel(w,BG)
        line.pack(fill='x',pady=10)
        self.path=tk.StringVar(master=w)
        button(line,'Open',self.open_typed).pack(side='right',padx=(8,0))
        self.entry=tk.Entry(line,textvariable=self.path,bg=FIELD,fg=TEXT,insertbackground=MINT,
                            relief='flat',font=('Segoe UI',11))
        self.entry.pack(side='left',expand=True,fill='x',ipady=7)
        self.entry.bind('<Return>',self.open_typed)
        bar=panel(w,BG)
        bar.pack(side='bottom',fill='x',pady=(12,0))
        button(bar,'Select folder',self.confirm,True).pack(side='right')
        button(bar,'Cancel',w.destroy).pack(side='right',padx=6)
        self.hint=heading(bar,'',9,DIM,wraplength=390,justify='left')
        self.hint.pack(side='left',fill='x',expand=True)
        self.tree=tree=ttk.Treeview(w,show='tree',selectmode='browse')
        scroll=ttk.Scrollbar(w,orient='vertical',command=tree.yview)
        scroll.pack(side='right',fill='y')
        tree.configure(yscrollcommand=scroll.set)
        tree.pack(fill='both',expand=True)
        tree.bind('<Double-1>',self.open_selected)
        tree.bind('<Return>',self.open_selected)
        w.bind('<Escape>',lambda e:w.destroy())
        w.bind('<Alt-Up>',lambda e:self.show(self.current.parent) if self.current else None)
        if not self.show(Path(initial)):self.show(Path.home())
        self.entry.focus_set()

    def choose(self):
        self.window.grab_set()
        self.window.wait_window()
        return self.result

    def show(self,path):
        try:
            if path not in self.drives:catalog.root_path(path)
            with os.scandir(path) as entries:
                folders=sorted((e.name for e in entries if e.is_dir(follow_symlinks=False)
                                and not e.is_junction()),key=str.casefold)
        except (OSError,ValueError):
            self.hint.configure(text='Choose an accessible local folder.',fg=WARN)
            return False
        self.current=path
        self.path.set(str(path))
        self.entry.xview_moveto(1)
        self.tree.delete(*self.tree.get_children())
        for name in folders:self.tree.insert('','end',text=name)
        self.hint.configure(text='Double-click to open a folder. Select a row or use the current path.',fg=DIM)
        return True

    def open_typed(self,event=None):
        self.show(Path(self.path.get().strip().strip('"')))

    def open_selected(self,event=None):
        if self.tree.selection():
            self.show(self.current/self.tree.item(self.tree.selection()[0],'text'))

    def confirm(self):
        dest=Path(self.path.get().strip().strip('"'))
        if dest==self.current and self.tree.selection():
            dest=dest/self.tree.item(self.tree.selection()[0],'text')
        try:self.result=catalog.root_path(dest)
        except (OSError,ValueError):
            self.hint.configure(text='Select a local export folder below the drive root.',fg=WARN)
            return
        self.window.destroy()
