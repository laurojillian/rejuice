"""Verify the Tk update flow without contacting GitHub or launching anything."""
from pathlib import Path
import tempfile
import time
import tkinter as tk
from unittest.mock import patch

import desktop
import updates
from test_updates import release


def run():
    with tempfile.TemporaryDirectory() as tmp, patch.object(updates,'find') as find, \
            patch.object(updates,'download') as download:
        base = Path(tmp)
        opened = []
        root = tk.Tk()
        errors = []
        root.report_callback_exception = lambda t,e,b:errors.append(str(e))
        app = desktop.Window(root,base/'Data',opener=opened.append)
        ui = app.updates

        def wait():
            end = time.monotonic()+8
            while ui.busy:
                root.update()
                assert not errors, errors
                assert time.monotonic()<end,ui.status
                time.sleep(.02)
            root.update()
            assert not errors,errors

        def descendants(parent):
            for widget in parent.winfo_children():
                yield widget
                yield from descendants(widget)

        def click(text):
            btn = next(w for w in descendants(ui.window) if isinstance(w,(tk.Button,tk.Checkbutton))
                       and w['text']==text)
            assert str(btn['state'])!='disabled', text
            btn.invoke()
            wait()

        try:
            ui.tick()
            wait()
            assert ui.first and ui.window
            click('Keep offline')
            assert not ui.first and ui.window is None and not updates.load(ui.path)[0]['enabled']
            find.assert_not_called()
            ui.badge.invoke()
            find.return_value = release()
            click('Check for updates now')
            assert ui.row and not ui.prefs['enabled']
            click('View on GitHub ↗')
            assert opened == [updates.WEB+'/releases/tag/v0.10.0']
            click('Skip this version')
            ui.show()
            click('Automatically check GitHub for updates')
            click('Automatically download to Downloads')
            click('Close')
            ui.check(manual=False)
            wait()
            assert not ui.row and not ui.window
            download.assert_not_called()
            ui.show()
            click('Check for updates now')
            assert ui.row
            download.assert_not_called()
            click('Remind me later')
            assert not updates.due(ui.prefs, time.time()+60)
            find.return_value = release('v1.0.0',False)
            download.return_value = base/'example.zip'
            ui.check(manual=False)
            wait()
            assert ui.window and ui.file == download.return_value
            download.assert_called_once()
            assert len(opened)==1
            click('Open Downloads')
            assert opened[-1] == str(base)
            click('Include Community Beta releases')
            assert not ui.row and not ui.prefs['beta']
            click('Automatically check GitHub for updates')
            assert not ui.prefs['download']
            find.side_effect = OSError('synthetic offline test')
            click('Check for updates now')
            assert not ui.busy and 'connection' in ui.status
            click('Close')
            ui.first = True
            ui.show()
            find.side_effect = None
            find.return_value = None
            click('Enable checks')
            assert ui.prefs['enabled'] and 'Up to date' in ui.status
            assert not errors,errors
            print('Offline consent, notifications, opt-in downloads, skip, remind, channels and recovery passed')
        finally:
            app.close()


if __name__ == '__main__':
    run()
