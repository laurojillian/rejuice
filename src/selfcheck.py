"""Offline release smoke test. Never opens the user's workspace."""
import json,tempfile,time,tkinter as tk,traceback
from pathlib import Path
import engine,library,performance,insights,lookup
from PIL import Image
import zoom


def local_icons(home,dirs):
    import previews
    for i,root in enumerate(dirs):
        item=root/engine.SUB
        item.mkdir(parents=True)
        (item/'prototype_layout_demo.mitem').write_text(
            'PrototypeLayout demo <uid='+'C'*32+'>\n{\n'
            'myUIName "text = \\"Demo\\""\nmyLayoutType Weapon\n'
            f'myIconSprite "mySpriteId = {previews.sprite_id("demo")}, mySpritesheet = F\\"demo.spritesheet\\""\n}}',
            'utf8')
        (root/'demo.spritesheet.decompiled').write_text(
            'myTexture = "demo.dds"\n{ myName = "demo", myX = 0, myY = 0, myW = 1, myH = 1 }','utf8')
        images=root.parent/'images'
        images.mkdir()
        image=Image.new('RGB',(16,16),'black')
        image.paste('red',(0,0,6+i,16))
        image.save(images/'demo.png')
    result=engine.run(dirs,['Alpha','Beta'],'Schematics',data=home/'Icon check')
    html=(result['directory']/'Rejuice.html').read_text('utf8')
    data=json.JSONDecoder().raw_decode(html.split('const data=',1)[1])[0]
    return len(data['icons'])==2 and all(data['rows'][0][k]['art'] in data['icons'] for k in 'ab')


def run(window):
    report={'version':'0.9.6','ok':False,'checks':[]}
    def passed(label,success):
        if not success:raise ValueError(label)
        report['checks'].append(label)
    try:
        with tempfile.TemporaryDirectory() as temp:
            home=Path(temp)
            dirs=[home/name/'raw_files' for name in ('Alpha build','Beta Å')]
            for i,folder in enumerate(dirs):
                folder.mkdir(parents=True)
                (folder/'trial.mtalent').write_text('Talent Demo <uid='+'A'*32+'>\n{\nmyDamage '+str(2+i)+'\n}')
                (folder/'image.raw').write_bytes(b'\0'*1200)
            data=home/'Data'
            root=tk.Tk()
            root.withdraw()
            errors=[]
            root.report_callback_exception=lambda t,e,b:errors.append(str(e))
            app=window(root,data,opener=lambda x:None)
            try:
                import updates
                app.updates.show()
                app.updates.consent(False)
                prefs, first = updates.load(home/'updates.json')
                newer = dict(tag_name='v1.0.0', draft=False, prerelease=False)
                beta = dict(tag_name='v1.0.1', draft=False, prerelease=True)
                passed('Offline update manager', not first and not prefs['enabled'] and not prefs['download']
                       and updates.latest([beta,newer],False,'0.9.6') == newer
                       and updates.latest([beta,newer],True,'0.9.6') == beta
                       and updates.VERSION == report['version'])
                passed('Desktop and drop targets',app.drop and app.drop_paths(dirs,0)=='copy')
                app.labels[0].set('Alpha');app.labels[1].set('Beta')
                app.start()
                def wait(condition):
                    end=time.monotonic()+35
                    while not condition():
                        root.update()
                        if errors:raise ValueError(errors[0])
                        if time.monotonic()>end:raise TimeoutError('Desktop operation timed out')
                        time.sleep(.025)
                    root.update()
                wait(lambda:not app.active)
                passed('Reader and SQLite',len(app.records)==1)
                app.open_analysis()
                ui=app.analysis
                wait(lambda:ui.ready)
                passed('Analysis and history',ui.counts['Balance']==1 and (data/'Version-History.html').is_file())
                ui.studio_button.invoke();wait(lambda:not ui.rendering)
                passed('Studio',(ui.folder/'Export-Studio.html').is_file())
                ui.loot_button.invoke();wait(lambda:not ui.rendering)
                passed('Loot',(ui.folder/'Loot-Explorer.html').is_file())
                ui.close()
                import snapshots, snapshot_search
                package=home/'Alpha.rjuice'
                source=snapshots.export(ui.folder,'a','Full Text',package)
                loaded=snapshots.install(package,home/'Receiver')
                browser=snapshot_search.Search(home/'Receiver',loaded)
                try:
                    passed('Portable snapshots',source==loaded and browser.find('Indexed text','myDamage')[0]==1
                           and browser.find('Files')[0]==2)
                finally:browser.close()
                app.open_report()
                search=app.inspector
                wait(lambda:not search.busy)
                passed('Search',search.total==2)
                search.close();search.worker.join(3)
                view=zoom.show(root,'Demo',Image.new('RGBA',(72,120),'white'))
                root.update()
                view.destroy()
                app.favorite()
                passed('Preferences and image viewer',app.stars and not errors)
                stop=performance.Control()
                archive=library.backup(data,home/'backup.zip',stop,lambda *a:None)
                restored=library.restore(archive,home,stop,lambda *a:None)
                passed('Backup and restore',len(engine.history(restored))==1)
            finally:app.close()
            passed('Local schematic icons',local_icons(home,dirs))
        report['ok']=True
    except Exception:
        report['detail']=traceback.format_exc()
    engine.STATE.mkdir(parents=True,exist_ok=True)
    (engine.STATE/'Rejuice-Self-Test.json').write_text(json.dumps(report,indent=2),'utf8')
    return 0 if report['ok'] else 1
