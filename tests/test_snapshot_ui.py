"""End-to-end desktop test with a fresh receiver and no network."""
from pathlib import Path
import tempfile
import time
import tkinter as tk
import traceback
from unittest.mock import patch

import desktop
import engine
from versions_ui import put


def run(capture=lambda window, name: None):
    with tempfile.TemporaryDirectory() as temp:
        base = Path(temp)
        roots = [base/name/'raw_files' for name in ('Before', 'After')]
        for i, folder in enumerate(roots):
            folder.mkdir(parents=True)
            (folder/'sample.mtalent').write_text('Talent Demo <uid='+'A'*32+'>\n{\n'
                f'myDamage {20+i*10}\nmyMaxStacks {30-i*10}\n}}')
            (folder/'extra.txt').write_text('A separate searchable text')
        data = base/'Data'
        engine.run(roots, ['Alpha', 'Beta'], 'Game Files', data=data)
        root = tk.Tk()
        errors = []
        root.report_callback_exception = lambda *e: errors.append(''.join(traceback.format_exception(*e)))
        app = desktop.Window(root, data, opener=lambda _: None)

        def wait():
            until = time.monotonic()+25
            while True:
                root.update()
                assert not errors, errors
                if not ui.busy:
                    return
                assert time.monotonic() < until, ui.status['text']
                time.sleep(.025)
        paths = []
        try:
            root.update()
            app.snapshots_button.invoke()
            ui = app.snapshots
            wait()
            assert ui.form.winfo_ismapped()
            capture(ui.root, 'Export')
            ui.edition.set('Full Text')
            for i, name in enumerate(('Alpha', 'Beta')):
                ui.side.current(i)
                ui.rename()
                path = base/(name+'.rjuice')
                with patch('snapshot_ui.filedialog.asksaveasfilename', return_value=str(path)):
                    ui.save()
                    wait()
                assert path.exists(), ui.status['text']
                paths.append(path)
            ui.close()
            app.data = base/'Fresh'
            app.records = {}
            app.snapshots_button.invoke()
            ui = app.snapshots
            wait()
            assert ui.library.winfo_ismapped() and not ui.items
            for path in paths:
                with patch('snapshot_ui.filedialog.askopenfilename', return_value=str(path)), \
                     patch('snapshot_ui.messagebox.askyesno', return_value=True):
                    ui.choose()
                    wait()
            assert len(ui.items) == 2 and ui.b.current() > 0, ui.status['text']
            ui.state.set('Changed')
            put(ui.query, 'demo')
            ui.find()
            wait()
            assert len(ui.rows) == 1, (ui.status['text'], ui.rows)
            assert '+10' in ui.content.get('1.0', 'end'), ui.content.get('1.0', 'end')
            capture(ui.root, 'Compare')
            ui.scope.set('Indexed text')
            ui.state.set('All')
            put(ui.query, 'separate searchable')
            ui.find()
            wait()
            assert 'separate searchable' in ui.content.get('1.0', 'end'), ui.status['text']
            ui.swap()
            ui.close()
            app.snapshots_button.invoke()
            ui = app.snapshots
            wait()
            assert len(ui.items) == 2
            with patch('snapshot_ui.messagebox.askyesno', return_value=True):
                ui.remove()
                wait()
            assert len(ui.items) == 1 and all(p.exists() for p in paths)
            assert not errors, errors
        finally:
            app.close()
    print('Portable snapshots desktop workflow passed.')


if __name__ == '__main__':
    run()
