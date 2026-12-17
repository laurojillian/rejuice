"""Desktop acceptance test for 0.9 controls with an isolated workspace."""
from pathlib import Path
import tempfile,tkinter as tk,traceback,time,sys,json
from unittest.mock import patch
import desktop,engine,library,performance,insights
from PIL import ImageGrab

def run():
    with tempfile.TemporaryDirectory() as tmp:
        base=Path(tmp)
        folders=[base/x/'raw_files' for x in ('Alpha build','Beta build')]
        for i,p in enumerate(folders):
            p.mkdir(parents=True)
            (p/'sample.mtalent').write_text(f'Talent Example <uid={1:032X}>\n{{\nmyDamage {i+1}\n}}')
        errors=[]
        root=tk.Tk()
        root.report_callback_exception=lambda *e:errors.append(''.join(traceback.format_exception(*e)))
        ui=desktop.Window(root,data=base/'Data',opener=lambda x:None)
        def until(condition):
            end=time.monotonic()+18
            while not condition():
                root.update()
                assert not errors,errors
                time.sleep(.025)
                assert time.monotonic()<end,ui.status.get()
            root.update()
        def find(parent,label):
            for child in parent.winfo_children():
                if isinstance(child,tk.Button) and child['text']==label:return child
                found=find(child,label)
                if found:return found
        def invoke(label):
            root.update()
            button=find(root.grab_current() or root,label)
            assert button,label
            button.invoke()
            root.update()
        try:
            root.update()
            assert ui.drop
            with patch('dashboard.filedialog.askdirectory',return_value=str(base)):invoke('Detect exports')
            assert {Path(v.get()) for v in ui.paths}==set(folders)
            assert ui.drop_paths(folders,0)=='copy'
            with patch('dashboard.simpledialog.askstring',return_value='Test preset'):
                invoke('Profiles');invoke('Save current')
            ui.swap();invoke('Profiles');invoke('Apply')
            assert ui.paths[0].get()==str(folders[0])
            invoke('Estimate size')
            until(lambda:not ui.active)
            assert '2 files' in ui.space_hint['text'],ui.status.get()
            ui.start();ui.toggle_pause()
            assert not ui.stop.running.is_set()
            ui.toggle_pause()
            until(lambda:not ui.active)
            assert len(ui.records)==1,ui.status.get()
            ui.favorite()
            assert len(ui.stars)==1
            ui.query.set('unknown filter')
            assert not ui.tree.get_children()
            ui.query.set('Alpha')
            assert len(ui.tree.get_children())==1
            stop=performance.Control()
            try:engine.run(folders,['First','Later'],'Game Files',stop,lambda n,s:stop.set() if 'Matching' in s else None,ui.data)
            except engine.Cancelled:pass
            ui.recover();invoke('Resume scan')
            until(lambda:not ui.active)
            assert len(ui.records)==2 and not list(performance.jobs(ui.data))
            ui.open_report()
            search=ui.inspector
            until(lambda:not search.busy)
            search.term.set('sample')
            with patch('dashboard.simpledialog.askstring',return_value='Filter'):
                invoke('Saved');invoke('Save current')
            search.term.set('')
            invoke('Saved');invoke('Apply')
            until(lambda:not search.busy)
            assert search.query.text=='sample' and search.total==1
            search.close();search.worker.join(3)
            ui.open_analysis()
            analysis=ui.analysis
            find(analysis.root,'Pause').invoke();find(analysis.root,'Resume').invoke()
            until(lambda:analysis.ready)
            analysis.close()
            with patch('dashboard.filedialog.asksaveasfilename',return_value=str(base/'test.zip')):
                ui.workspace();invoke('Back up workspace')
                until(lambda:not ui.active)
            assert (base/'test.zip').is_file(),ui.status.get()
            with patch('dashboard.filedialog.askopenfilename',return_value=str(base/'test.zip')),patch('dashboard.filedialog.askdirectory',return_value=str(base)),patch('desktop.messagebox.askyesno',return_value=True),patch.object(library,'PREF',base/'local.json'):
                ui.workspace();invoke('Restore trusted backup to a new folder')
                until(lambda:not ui.active)
                assert ui.data!=base/'Data' and len(ui.records)==2
            assert not errors,errors
            print('Dashboard, DnD targets, profile, estimate, pause, recovery, favorite, filter, saved search, analysis and workspace restore passed.')
        finally:ui.close()
if __name__=='__main__':run()
