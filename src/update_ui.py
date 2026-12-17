"""Non-blocking update checks and user-controlled downloads for the desktop."""
from datetime import datetime
import queue
import threading
import time
import tkinter as tk
from tkinter import ttk, messagebox

import branding
import engine
import updates as api


class UpdateManager:
    def __init__(self, root, head, opener, state):
        from desktop import button
        self.root, self.opener = root, opener
        self.path = state / 'updates.json'
        self.prefs, self.first = api.load(self.path)
        self.badge = button(head, 'Updates', self.show)
        self.badge.configure(padx=10, pady=5)
        self.badge.pack(side='right', padx=3)
        self.window = self.row = self.file = None
        self.timer = self.poller = None
        self.busy = ''
        self.closed = False
        self.status = 'Ready to check GitHub. Your files stay local.'
        self.progress = 0
        self.events = queue.Queue()
        self.stop = threading.Event()

    def start(self):
        self.timer = self.root.after(700, self.tick)

    def tick(self):
        self.timer = self.root.after(60000, self.tick)
        if self.first:
            if not self.window and not self.root.grab_current():
                self.show()
        elif not self.busy and api.due(self.prefs, time.time()):
            self.check(manual=False)

    def shutdown(self):
        self.closed = True
        self.stop.set()
        for handle in (self.timer, self.poller):
            if handle:
                self.root.after_cancel(handle)
        self.timer = self.poller = None

    def save(self):
        try:
            api.save(self.path, self.prefs)
            return True
        except OSError:
            self.prefs['enabled'] = self.prefs['download'] = False
            self.status = 'Cannot save settings. Automatic checks are off for this session.'
            return False

    def consent(self, allow):
        self.first = False
        self.prefs['enabled'] = allow
        if not self.save():
            self.show()
        elif allow:
            self.check()
        else:
            self.dismiss()

    def dismiss(self):
        if self.first:
            self.consent(False)
            return
        if self.window:
            self.window.destroy()
            self.window = None

    def change(self, key, value):
        self.prefs[key] = value
        if key == 'enabled' and not value:
            self.prefs['download'] = False
        if key == 'beta':
            self.row = self.file = None
            self.prefs.update(last=0, attempt=0, later=0, skip='')
            self.status = 'Channel changed. Check again to refresh.'
        self.save()
        self.render()

    def defer(self, skip):
        if skip:
            self.prefs['skip'] = self.row['tag_name']
        else:
            self.prefs['later'] = int(time.time()) + api.DAY
            self.prefs['last'] = self.prefs['attempt'] = 0
        self.row = self.file = None
        self.status = 'Version skipped.' if skip else 'Reminder postponed for one day.'
        self.render()
        if self.save():
            self.dismiss()
        else:
            self.render()

    def check(self, manual=True):
        if self.busy or self.closed:
            return
        self.manual = manual
        self.row = self.file = None
        beta = self.prefs['beta']
        self.prefs['attempt'] = int(time.time())
        if not self.save() and not manual:
            self.render()
            return
        self.run('check', 'Checking GitHub for updates…', lambda stop: api.find(beta, stop))

    def download(self):
        row = self.row
        def progress(n, total):
            self.events.put(('progress', (n, total)))
        self.run('download', 'Checking the GitHub build record…',
                 lambda stop: api.download(row, engine.INSTALLED, stop, progress))

    def run(self, kind, status, action):
        if self.busy or self.closed:
            return
        self.busy, self.status, self.progress = kind, status, 0
        self.stop = threading.Event()
        self.render()

        def work():
            try:
                self.events.put(('done', action(self.stop)))
            except api.UpdateError as error:
                self.events.put(('error', str(error)))
            except Exception:
                self.events.put(('error', 'Check your connection and try again. Local analysis is available.'
                                 if kind == 'check' else 'Could not verify or save the file. Try again or visit GitHub.'))
        threading.Thread(target=work, name='Rejuice updates', daemon=False).start()
        self.poller = self.root.after(90, self.poll)

    def poll(self):
        self.poller = None
        while not self.events.empty():
            kind, value = self.events.get_nowait()
            if kind == 'progress':
                n, total = value
                self.progress = 100 * n / total
                self.status = f'Downloading  ·  {n/api.MIB:.1f} / {total/api.MIB:.1f} MiB   ({self.progress:.0f}%)'
                if self.window:
                    self.bar.configure(value=self.progress)
                    self.line.configure(text=self.status)
                continue
            operation, self.busy = self.busy, ''
            if kind == 'error':
                self.status = value
            elif operation == 'check':
                self.prefs['last'] = int(time.time())
                self.prefs['later'] = 0
                self.save()
                if not value:
                    self.status = 'Up to date for the selected channel.'
                elif not self.manual and self.prefs['skip'] == value['tag_name']:
                    self.status = 'Skipped ' + self.prefs['skip'] + '. Check manually to see it again.'
                else:
                    self.row = value
                    self.status = 'A new version is available.'
                    self.show()
                    if not self.manual and self.prefs['enabled'] and self.prefs['download']:
                        self.download()
                        return
            elif operation == 'download':
                self.file = value
                self.status = 'Saved to Downloads. SHA-256 and GitHub build record match.'
            elif operation == 'verify':
                self.status = 'GitHub CLI verified the signature, repository, tag and release workflow.'
                if engine.INSTALLED and self.window and messagebox.askyesno(
                        'Start Setup?', 'Open the verified installer now? Close .rejuice before clicking Update. '
                        'Back up your workspace before updating.', parent=self.window, default='no'):
                    try:
                        api.launch(self.row, self.file, value)
                    except (OSError, api.UpdateError):
                        self.status = 'Setup could not start. Check the file or use GitHub.'
            self.render()
            return
        self.poller = self.root.after(90, self.poll)

    def verify(self):
        if messagebox.askokcancel('Verify using GitHub CLI',
                'Run the installed GitHub CLI to check the cryptographic signature? '
                'This uses its own GitHub login and network connection.', parent=self.window):
            self.run('verify', 'Verifying the signature with GitHub CLI…',
                     lambda stop: api.verify_cli(self.row, self.file, stop))

    def open(self, target):
        try:
            self.opener(str(target))
        except OSError:
            self.status = 'Could not open the requested location.'
            self.render()

    def show(self):
        from desktop import BG
        if self.closed:
            return
        if not self.window:
            w = self.window = tk.Toplevel(self.root, bg=BG)
            branding.window_icon(w)
            w.title('.rejuice   /   Updates')
            w.transient(self.root)
            w.protocol('WM_DELETE_WINDOW', self.dismiss)
            w.bind('<Escape>', lambda e: self.dismiss())
            w.resizable(True, True)
            self.render()
        else:
            self.render()
            self.window.lift()

    def place(self):
        w = self.window
        w.update_idletasks()
        left = self.root.winfo_rootx() + (self.root.winfo_width()-w.winfo_reqwidth())//2
        top = self.root.winfo_rooty() + (self.root.winfo_height()-w.winfo_reqheight())//2
        x = max(0, min(left, w.winfo_screenwidth()-w.winfo_reqwidth()-24))
        y = max(0, min(top, w.winfo_screenheight()-w.winfo_reqheight()-90))
        w.geometry(f'+{x}+{y}')

    def render(self):
        from desktop import button, heading, panel, BG, PANEL, FIELD, TEXT, DIM, MINT, WARN
        labels = {'check':'Checking…', 'download':'Downloading…', 'verify':'Verifying…'}
        label = labels.get(self.busy, 'Update available' if self.row else 'Updates')
        self.badge.configure(text=label, fg=MINT if self.row else TEXT)
        w = self.window
        if not w:
            return
        for child in w.winfo_children():
            child.destroy()
        width = min(int(530*w.winfo_fpixels('1i')/96), w.winfo_screenwidth()-120)
        outer = panel(w, BG, padx=20, pady=15)
        outer.pack(fill='both', expand=True)
        head = panel(outer, BG)
        head.pack(fill='x', pady=(0,12))
        branding.logo(head)
        title = 'Check for updates?' if self.first else 'Update available' if self.row else 'Updates'
        heading(head, title, 15, TEXT, True).pack(side='left')
        edition = 'Setup' if engine.INSTALLED else 'Portable'
        heading(head, edition+'   /   v'+api.VERSION, 10, MINT, True).pack(side='right', padx=(20,0))

        w.minsize(width+68,1)

        def line(parent, text, color=DIM, size=10, bold=False):
            label = heading(parent, text, size, color, bold, justify='left', wraplength=width)
            label.pack(fill='x', pady=2)
            return label

        def row():
            area = panel(outer, BG)
            area.pack(fill='x', pady=(10,0))
            return area

        if self.first:
            line(outer, 'Allow .rejuice to check GitHub once a day while the app is open? '
                 'You will see a notification when a newer version is available.', TEXT, 11)
            line(outer, 'GitHub receives a standard web request including your IP address. '
                 'Your files, paths and comparisons stay local. Automatic downloads are off.')
            line(outer, 'You can change this anytime under Updates.', MINT)
            choices = row()
            button(choices,'Keep offline',lambda:self.consent(False)).pack(side='left')
            button(choices,'Enable checks',lambda:self.consent(True),True).pack(side='right')
            self.place()
            return

        card = panel(outer, PANEL, padx=14, pady=9)
        card.pack(fill='x')
        if self.row:
            channel = 'Community Beta' if self.row['prerelease'] else 'Release'
            line(card, 'v'+api.VERSION+'   →   '+self.row['tag_name']+'     /     '+channel, MINT, 13, True)
            text = api.notes(self.row)
            if text:
                line(card, text[:205]+('…' if len(text)>205 else ''), TEXT)
        self.line = line(card, self.status, MINT if self.busy or self.file else TEXT, 10, True)
        if self.busy:
            self.bar = ttk.Progressbar(card, maximum=100, value=self.progress, style='E.Horizontal.TProgressbar')
            self.bar.pack(fill='x', pady=6)
        if self.file:
            line(card, self.file.name, DIM)
            line(card, 'Back up your workspace. '+('Close .rejuice and run Setup to update in place.' if engine.INSTALLED else
                 'Extract into a new folder. Use Workspace to reopen your previous Data folder.'), WARN)
        if self.row:
            actions = row()
            button(actions,'View on GitHub ↗',lambda:self.open(api.page(self.row))).pack(side='left')
            if not self.busy:
                if self.file:
                    if api.cli():
                        button(actions,'Verify signature',self.verify).pack(side='left',padx=6)
                    button(actions,'Open Downloads',lambda:self.open(self.file.parent),True).pack(side='right')
                else:
                    button(actions,'Download '+edition,self.download,True).pack(side='right')
                later = row()
                button(later,'Skip this version',lambda:self.defer(True)).pack(side='left')
                button(later,'Remind me later',lambda:self.defer(False)).pack(side='right')
        prefs = self.prefs
        settings = row()
        def toggle(key, title, enabled=True):
            var = tk.BooleanVar(w, value=prefs[key])
            tk.Checkbutton(settings, text=title, variable=var, command=lambda:self.change(key,var.get()),
                state='normal' if enabled and not self.busy else 'disabled', bg=BG, fg=TEXT,
                activebackground=BG, activeforeground=MINT, disabledforeground=DIM, selectcolor=FIELD,
                cursor='hand2', bd=0, highlightthickness=0, font=('Segoe UI',10)).pack(anchor='w', pady=1)
        if prefs['enabled']:
            frequency = tk.StringVar(w, value='Daily' if prefs['days']==1 else 'Weekly')
            menu = ttk.Menubutton(settings, textvariable=frequency, width=8, style='Limit.TMenubutton')
            options = tk.Menu(menu, tearoff=False, bg=FIELD, fg=TEXT, activebackground=MINT, activeforeground=BG)
            for label, days in (('Daily',1),('Weekly',7)):
                options.add_command(label=label,command=lambda d=days:self.change('days', d))
            menu.configure(menu=options)
            menu.frequency = frequency
            menu.pack(side='right', anchor='n')
            if self.busy:
                menu.configure(state='disabled')
        toggle('enabled', 'Automatically check GitHub for updates')
        toggle('download', 'Automatically download to Downloads', prefs['enabled'])
        toggle('beta', 'Include Community Beta releases')
        last = datetime.fromtimestamp(prefs['last']).strftime('%Y-%m-%d  %H:%M') if prefs['last'] else 'Never'
        line(outer, 'Last checked   /   '+last+'      ·      Installation is always manual.', DIM, 9)
        bottom = row()
        button(bottom,'Close',self.dismiss).pack(side='left')
        if self.busy:
            button(bottom,'Cancel',self.stop.set).pack(side='right')
        else:
            button(bottom,'Check for updates now',self.check,not self.row).pack(side='right')
        self.place()
