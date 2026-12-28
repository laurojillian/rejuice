"""Portable snapshot library for fresh installs and existing workspaces."""
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import queue
import re
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

import branding
import catalog
from desktop import panel, heading, button, BG, PANEL, FIELD, TEXT, DIM, MINT, WARN
import engine
from page_export import downloads
import snapshots as snap
import snapshot_search as search
from versions_ui import combo, entry, tree, selected, put


def row(parent, **kw):
    frame = panel(parent, parent['bg'], **kw)
    frame.pack(fill='x', pady=4)
    return frame


def label(parent, text):
    heading(parent, text, 10, DIM).pack(side='left', padx=4)


def title(item):
    return f"{item['label']}  ·  {item['tier']}  /  {item['digest'][:7]}"


class Snapshots:
    def __init__(self, desktop):
        self.data = Path(desktop.data)
        self.closed = self.busy = False
        self.stop = threading.Event()
        self.pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix='portable')
        self.reader = None
        self.events = queue.SimpleQueue()
        self.controls = []
        self.rows = []
        self.runs = [r for r in desktop.records.values() if r['profile'] == 'Game Files']
        self.runs.sort(key=lambda r: r['id'] != selected(desktop.tree))
        w = self.root = tk.Toplevel(desktop.root)
        branding.window_icon(w)
        w.title('.rejuice   /   Portable snapshots')
        w.configure(bg=BG)
        w.protocol('WM_DELETE_WINDOW', self.close)
        style = ttk.Style(w)
        style.configure('Snapshot.TCombobox', arrowcolor=MINT, padding=4, bordercolor=FIELD,
                        lightcolor=FIELD, darkcolor=FIELD, background=FIELD)
        style.map('Snapshot.TCombobox', fieldbackground=[('readonly', FIELD)], foreground=[('readonly', TEXT)],
                  selectbackground=[('readonly', FIELD)], selectforeground=[('readonly', TEXT)])
        w.geometry(f'{min(1290, w.winfo_screenwidth()-52)}x{min(802, w.winfo_screenheight()-90)}')
        w.minsize(min(990, w.winfo_screenwidth()-52), min(612, w.winfo_screenheight()-90))
        outer = panel(w, BG, padx=16, pady=12)
        outer.pack(fill='both', expand=True)
        top = row(outer)
        branding.logo(top)
        heading(top, '.rejuice    /    PORTABLE SNAPSHOTS', 13, MINT, True).pack(side='left')
        self.action(top, 'Import .rjuice', self.choose, True, 'right')
        self.action(top, 'Export build', self.create, False, 'right')
        self.action(top, 'Library', self.browse, False, 'right')
        footer = panel(outer, BG)
        footer.pack(side='bottom', fill='x', pady=(6, 0))
        self.cancel = button(footer, 'Cancel', self.stop.set)
        self.cancel.pack(side='right')
        self.cancel.config(state='disabled')
        self.status = heading(footer, '', 10, MINT)
        self.status.pack(side='left', fill='x', expand=True)
        self.form = panel(outer, PANEL, padx=22, pady=16)
        self.library = panel(outer, BG)
        self.export_form()
        self.browser()
        for widget in self.controls:
            if isinstance(widget, ttk.Combobox):
                widget.config(style='Snapshot.TCombobox')
        self.refresh()
        self.browse()
        if not self.items and self.runs:
            self.create()
        self.timer = w.after(60, self.poll)

    def action(self, parent, text, callback, primary=False, side='left'):
        widget = button(parent, text, callback, primary)
        widget.pack(side=side, padx=3)
        self.controls.append(widget)
        return widget

    def export_form(self):
        p = self.form
        heading(p, 'Export one build', 16, TEXT, True).pack(anchor='w')
        heading(p, 'Select a saved Game Files comparison. Each side becomes its own independent file.',
                10, DIM).pack(anchor='w', pady=(4, 12))
        line = row(p)
        names = [r['created'][:16].replace('T', ' ')+'    /    '+'   →   '.join(json.loads(r['labels']))
                 for r in self.runs]
        self.run = combo(line, names or ['No saved Game Files comparison'], 75)
        self.side = combo(line, ['A  ·  Before', 'B  ·  After'], 14)
        line = row(p)
        label(line, 'Shared build label')
        self.name = entry(line, 46)
        for widget in (self.side, self.run):
            widget.bind('<<ComboboxSelected>>', self.rename)
        self.rename()
        self.edition = tk.StringVar(value=snap.TIERS[0])
        for tier, description in zip(snap.TIERS, snap.DESCRIPTIONS):
            line = row(p)
            radio = tk.Radiobutton(line, text=tier, value=tier, variable=self.edition, bg=PANEL, fg=MINT,
                                   activebackground=PANEL, activeforeground=TEXT, selectcolor=FIELD, anchor='w',
                                   highlightthickness=0, width=13, font=('Segoe UI', 11, 'bold'))
            radio.pack(side='left')
            heading(line, description, 10, TEXT, wraplength=680, justify='left').pack(side='left')
            self.controls.append(radio)
        heading(p, 'Check the label, relative paths and content before sharing. Research and Full Text include '
                'game text. Only share material you have permission to distribute.', 10, WARN,
                wraplength=860, justify='left').pack(anchor='w', pady=12)
        self.action(row(p), 'Save .rjuice…', self.save, True)
        heading(p, 'After saving, use Import .rjuice on any PC running this version. '
                'Import both builds to compare them without the original folders.', 10, DIM,
                wraplength=800, justify='left').pack(anchor='w', pady=12)
        self.controls.extend((self.side, self.run, self.name))

    def rename(self, event=None):
        if self.runs:
            put(self.name, json.loads(self.runs[self.run.current()]['labels'])[self.side.current()])

    def create(self):
        self.library.pack_forget()
        self.form.pack(fill='both', expand=True, pady=10)
        self.message('Choose an edition and save to a new file.' if self.runs else
                     'Run a Game Files comparison first or import an existing snapshot.')

    def browse(self):
        self.form.pack_forget()
        self.library.pack(fill='both', expand=True)
        self.message('Choose a single build or select A and B to compare by relative path.' if self.items else
                     'Import a .rjuice file to start. No original export folders are needed.')

    def save(self):
        if not self.runs:
            self.message('Create a Game Files comparison in History first.', True)
            return
        folder = self.data/self.runs[self.run.current()]['id']
        if not (folder/'Index.sqlite3').exists():
            self.message('Restore archived indexes in Versions & storage first.', True)
            return
        name, tier = self.name.get().strip(), self.edition.get()
        side = 'ab'[self.side.current()]
        safe = re.sub(r'[^\w.-]+', '-', name).strip('.-') or 'Build'
        path = filedialog.asksaveasfilename(parent=self.root, initialdir=downloads(), title='Save a new snapshot',
                initialfile=f'{safe}-{tier.replace(" ", "-")}.rjuice', defaultextension='.rjuice',
                filetypes=[('Portable snapshot', '*.rjuice')], confirmoverwrite=False)
        if path:
            def saved(result):
                self.message(f'Saved  ·  {result["size"]/1e6:,.2f} MB  ·  {path}')
            self.start(lambda: snap.export(folder, side, tier, path, name, self.stop, self.progress), saved)

    def choose(self):
        path = filedialog.askopenfilename(parent=self.root, title='Import snapshot',
                                          filetypes=[('Portable snapshot', '*.rjuice')])
        if not path:
            return
        try:
            meta = snap.preview(path)
            size = Path(path).stat().st_size/1e6
        except Exception as exc:
            self.message(engine.error_text(exc), True)
            return
        text = (f'{meta["label"]}\n{meta["tier"]}   /   {size:,.2f} MB   /   {meta["indexed"]:,} indexed paths\n\n'
                f'{snap.DESCRIPTIONS[snap.TIERS.index(meta["tier"])]}\n\n'
                'Only import trusted files. A separate local cache will be built after validation. '
                'It can take several times the package size. Your saved comparisons stay separate.')
        if messagebox.askyesno('Import portable snapshot?', text, parent=self.root):
            self.start(lambda: snap.install(path, self.data, self.stop, self.progress, meta), self.imported)

    def imported(self, result):
        first = self.a.get()
        self.refresh()
        target = title(result)
        if first and first != target and first in self.items:
            self.a.set(first)
            self.b.set(target)
        else:
            self.a.set(target)
            self.b.current(0)
        self.changed()
        self.browse()
        self.message('Verified and imported   /   '+target)

    def browser(self):
        body = self.library
        line = row(body)
        label(line, 'A')
        self.a = combo(line, [''], 41)
        label(line, 'B')
        self.b = combo(line, ['Single build'], 41)
        self.action(line, 'Swap', self.swap)
        self.action(line, 'Remove A', self.remove)
        self.info = heading(body, '', 10, DIM)
        self.info.pack(fill='x', padx=5, pady=4)
        line = row(body)
        self.scope = combo(line, ['Definitions'], 16)
        self.state = combo(line, search.STATES, 13)
        self.query = entry(line, 28)
        self.query.bind('<Return>', lambda e: self.find())
        self.action(line, 'Search', self.find, True)
        self.action(line, '‹', lambda: self.turn(-1))
        self.page = heading(line, '0 results', 10, TEXT)
        self.page.pack(side='left', padx=5)
        self.action(line, '›', lambda: self.turn(1))
        for box in (self.a, self.b):
            box.bind('<<ComboboxSelected>>', self.changed)
        for box in (self.scope, self.state):
            box.bind('<<ComboboxSelected>>', self.clear)
        self.controls.extend((self.a, self.b, self.query, self.scope, self.state))
        split = tk.PanedWindow(body, bg=BG, bd=0, sashwidth=9, sashrelief='flat', orient='horizontal')
        split.pack(fill='both', expand=True, pady=(4, 0))
        left = panel(split, BG)
        right = panel(split, PANEL, padx=10, pady=9)
        split.add(left, width=500, minsize=310)
        split.add(right, minsize=465)
        self.table = tree(left, [('Status', 85), ('Category', 112), ('Name or path', 259)], height=6)
        self.table.bind('<<TreeviewSelect>>', self.select)
        line = row(right)
        self.mode = combo(line, ['Overview', 'Links', 'Loot & rewards', 'Source'], 15)
        self.mode.bind('<<ComboboxSelected>>', self.select)
        self.action(line, '‹', lambda: self.detail(-1))
        self.chunk = heading(line, '1', 10, TEXT)
        self.chunk.pack(side='left', padx=3)
        self.action(line, '›', lambda: self.detail(1))
        label(line, 'Section')
        self.section = entry(line, 5)
        self.section.bind('<Return>', self.jump)
        self.action(line, 'Go', self.jump)
        self.controls.extend((self.mode, self.section))
        self.content = tk.Text(right, wrap='word', font=('Segoe UI', 10), bg=FIELD, fg=TEXT,
                               padx=14, pady=12, bd=0, width=32, height=8, highlightthickness=0,
                               insertbackground=MINT, selectbackground='#235d59', state='disabled')
        bar = ttk.Scrollbar(right, command=self.content.yview)
        bar.pack(side='right', fill='y')
        self.content.configure(yscrollcommand=bar.set)
        self.content.pack(fill='both', expand=True)
        self.content.tag_configure('accent', foreground=MINT, font=('Segoe UI', 10, 'bold'))
        self.content.tag_configure('side', foreground=WARN, font=('Segoe UI', 11, 'bold'))
        self.content.tag_configure('hit', foreground=BG, background=MINT)

    def refresh(self):
        self.items = {title(m): m for m in snap.library(self.data)}
        self.a.config(values=list(self.items) or [''])
        self.b.config(values=['Single build', *self.items])
        self.a.current(0)
        self.b.current(0)
        self.changed()

    def changed(self, event=None):
        self.clear()
        a, b = self.items.get(self.a.get()), self.items.get(self.b.get())
        self.scope.config(values=search.scopes(a, b) if a else ['Definitions'])
        self.scope.current(0)
        self.state.config(values=search.STATES if b else ['All'])
        self.state.current(0)
        self.mode.config(values=['Overview', 'Links', 'Loot & rewards'] +
                         (['Source'] if 'Indexed text' in self.scope['values'] else []))
        self.mode.current(0)
        def summary(key, item):
            c = item['counts']
            files = f'{c["files"]:,} files' if 'files' in c else 'catalog only'
            noun = 'definition' if c['objects'] == 1 else 'definitions'
            return f'{key}   {c["objects"]:,} {noun}  ·  {files}'
        self.info.config(text='     /     '.join(summary(k, m) for k, m in zip('AB', (a, b)) if m)
                         or 'Your portable library is empty.')
        self.message('Select Search to browse. An empty query lists all matching paths.')

    def swap(self):
        if self.b.current() > 0:
            a = self.a.get()
            self.a.set(self.b.get())
            self.b.set(a)
            self.changed()

    def remove(self):
        if self.items and messagebox.askyesno('Remove local copy?', self.a.get()+
                '\n\nRemove this imported cache? Keep the original .rjuice file to import again. '
                'Saved comparisons will stay intact.', parent=self.root):
            item = self.items[self.a.get()]
            def task():
                self.reset_reader()
                snap.remove(self.data, item['digest'])
            self.start(task, lambda _: self.refresh())

    def clear(self, event=None):
        self.rows = []
        self.detail_page = 0
        self.table.delete(*self.table.get_children())
        self.page.config(text='0 results')
        self.render(('PORTABLE LIBRARY', ['Import a file, choose A and optionally B, then select Search.\n\n'
                    'Definitions    Name, category, UID or relative path\n'
                    'Loot & rewards    Includes structured reward fields\n'
                    'Files    Relative path, type or hash\n'
                    'Indexed text    Exact phrase within each indexed section\n\n'
                    'Comparison uses relative paths and file hashes. Renamed files can appear on one side only. '
                    'Compare builds with matching export coverage.'], False))

    def reset_reader(self):
        if self.reader:
            self.reader.close()
            self.reader = None

    def find(self):
        if self.busy or not self.items:
            return
        a, b = self.items[self.a.get()], self.items.get(self.b.get())
        args = self.scope.get(), self.query.get(), self.state.get()
        self.clear()
        self.offset = 0
        self.mode.set({'Indexed text': 'Source', 'Loot & rewards': 'Loot & rewards'}.get(args[0], 'Overview'))
        def task():
            self.reset_reader()
            self.reader = search.Search(self.data, a, b, self.stop)
            return self.reader.find(*args, self.progress)
        self.start(task, self.results)

    def results(self, result):
        self.total, self.rows = result
        self.table.delete(*self.table.get_children())
        for i, record in enumerate(self.rows):
            category = record['category']
            if self.scope.get() == 'Files' or not record['name']:
                category = catalog.KINDS.get(category, category)
            self.table.insert('', 'end', iid=str(i), values=(record['state'], category,
                              record['name'] or record['path'].rsplit('/', 1)[-1]))
        self.page.config(text=f'{self.offset+bool(self.total):,}–{self.offset+len(self.rows):,} of {self.total:,}')
        self.message('Select a result to inspect it.' if self.rows else 'No matching paths.')
        if self.rows:
            self.table.selection_set('0')

    def turn(self, direction):
        if self.rows and 0 <= self.offset+direction*search.PAGE < self.total:
            self.offset += direction*search.PAGE
            self.start(lambda: self.reader.page(self.offset), self.results)

    def select(self, event=None):
        if self.busy:
            return
        put(self.section, '')
        self.detail(0)

    def jump(self, event=None):
        if not self.busy:
            if 'Source' in self.mode['values']:
                self.mode.set('Source')
            self.detail(0)

    def detail(self, direction):
        if self.busy or not self.rows or not selected(self.table):
            return
        if direction == 1 and not self.more:
            return
        current = self.detail_page + direction if direction else 0
        if current < 0:
            return
        path = self.rows[int(selected(self.table))]['path']
        mode = self.mode.get()
        number = self.section.get().strip() if mode == 'Source' else ''
        if number and not re.fullmatch('[1-9][0-9]{0,7}', number):
            self.message('Enter a section number starting at 1.', True)
            return
        section = int(number)-1 if number else None
        self.detail_page = current
        self.start(lambda: self.reader.detail(path, mode, section, current), self.render)

    def render(self, result):
        intro, blocks, self.more = result
        self.chunk.config(text=str(getattr(self, 'detail_page', 0)+1))
        text = self.content
        text.config(state='normal')
        text.delete('1.0', 'end')
        text.insert('end', intro+'\n', 'accent')
        for block in blocks:
            head, _, body = block.partition('\n')
            text.insert('end', '\n'+head+'\n', 'side')
            text.insert('end', body+'\n')
        if self.mode.get() == 'Source' and self.reader and self.reader.term:
            term = self.reader.term
            hit = text.search(term, '2.0', nocase=True, stopindex='end')
            if hit:
                text.tag_add('hit', hit, f'{hit}+{len(term)}c')
                text.see(hit)
        text.config(state='disabled')
        if self.rows:
            if self.scope.get() == 'Loot & rewards' and self.mode.get() != 'Source':
                self.message('Loot status compares resolved reward data. Use Definitions to check the file itself.')
                return
            self.message('Section selects a source block. Use ‹ and › to page within longer results.'
                         if self.mode.get() == 'Source' else
                         'Configuration values only. PP = percentage points. Changes are based on file content.')

    def message(self, text, error=False):
        self.status.config(text=text, fg=WARN if error else MINT)

    def progress(self, text):
        self.events.put(('progress', text))

    def enable(self, enabled):
        for widget in self.controls:
            state = 'readonly' if isinstance(widget, ttk.Combobox) else 'normal'
            widget.config(state=state if enabled else 'disabled')
        self.table.state(['!disabled'] if enabled else ['disabled'])
        self.cancel.config(state='normal' if not enabled else 'disabled')

    def start(self, task, callback):
        if self.busy:
            return
        self.busy = True
        self.stop.clear()
        self.message('Working locally…')
        self.enable(False)
        def run():
            try:
                self.events.put(('done', (callback, task())))
            except Exception as exc:
                self.events.put(('error', engine.error_text(exc)))
        self.pool.submit(run)

    def poll(self):
        while not self.events.empty():
            kind, value = self.events.get()
            if kind == 'progress':
                self.message(value)
                continue
            self.busy = False
            self.enable(True)
            if kind == 'error':
                self.message('Canceled.' if self.stop.is_set() else value, True)
            else:
                callback, result = value
                callback(result)
        self.timer = self.root.after(55, self.poll)

    def close(self):
        if self.closed:
            return
        self.closed = True
        self.root.after_cancel(self.timer)
        self.stop.set()
        self.pool.submit(self.reset_reader)
        self.pool.shutdown(wait=False)
        self.root.destroy()
