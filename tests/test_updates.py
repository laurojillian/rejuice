"""Offline release fixtures. No credentials, real install or GitHub connection."""
import base64
import hashlib
import io
import json
from pathlib import Path
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

import updates as u

PAYLOAD = b'public fixture' * 32
SHA = hashlib.sha256(PAYLOAD).hexdigest()


def release(tag='v0.10.0', beta=True):
    names = ['Rejuice-'+tag[1:]+'-'+s for s in ('Portable-Win64.zip','Setup-Win64.exe')]
    return dict(tag_name=tag, prerelease=beta, draft=False, assets=[
        dict(name=name, digest='sha256:'+SHA, size=len(PAYLOAD), state='uploaded',
             browser_download_url=u.WEB+'/releases/download/'+tag+'/'+name) for name in names])


def records(row, workflow=u.FLOW, tag=None):
    info = dict(repository=u.WEB, path=workflow, ref='refs/tags/'+(tag or row['tag_name']))
    statement = dict(predicateType='https://slsa.dev/provenance/v1',
                     predicate=dict(buildDefinition=dict(externalParameters=dict(workflow=info))),
                     subject=[dict(name=a['name'],digest=dict(sha256=SHA)) for a in row['assets']])
    dsse = dict(payload=base64.b64encode(json.dumps(statement).encode()).decode(), signatures=[{}])
    return dict(attestations=[dict(bundle=dict(dsseEnvelope=dsse))])


class Response(io.BytesIO):
    status = 200
    headers = {}


class Updates(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.stop = threading.Event()
        self.row = release()
        self.enterContext(patch.object(u,'downloads',return_value=self.home))
        self.info = self.enterContext(patch.object(u,'request_json',return_value=records(self.row)))
        self.http = self.enterContext(patch.object(u,'connect',side_effect=lambda url:Response(PAYLOAD)))

    def test_channel_transition_and_order(self):
        stable = release('v1.0.0', False)
        rows = [release('v1.0.1'), release('v0.10.0'), dict(release('v2.0.0'),draft=True),
                release('v1.99.0/extra'), stable, release('1.9.9')]
        self.assertIs(u.latest(rows,False,'0.9.4'), stable)
        self.assertIs(u.latest(rows,True,'0.9.4'), rows[0])
        self.assertIs(u.latest([rows[1],stable],True,'0.9.4'), stable)
        self.assertIsNone(u.latest(rows,False,'1.0.0'))
        self.assertIsNone(u.latest(rows,True,'1.0.1'))
        self.assertEqual(u.latest([self.row],True,'0.9.9'),self.row)
        self.assertIsNone(u.latest([self.row],False,'0.9.4'))
        for bad in ['v0.09.9','v1.2','v10.2.3-beta1','v0.9.4/../x',None]:
            self.assertFalse(u.number(bad))

    def test_stable_after_many_betas(self):
        stable = release('v1.0.0',False)
        self.info.side_effect = [[self.row]*100,stable]
        self.assertEqual(u.find(False,self.stop,'0.9.4'),stable)

    def test_defaults_schedule_and_corruption(self):
        path = self.home/'updates.json'
        prefs, first = u.load(path)
        self.assertTrue(first)
        self.assertFalse(prefs['enabled'] or prefs['download'])
        now = int(time.time())
        self.assertFalse(u.due(prefs,now))
        prefs.update(enabled=True,download=True,last=now,days=7,skip='v0.10.0')
        u.save(path,prefs)
        self.assertEqual(u.load(path),(prefs,False))
        self.assertFalse(u.due(prefs,now+6*u.DAY))
        self.assertTrue(u.due(prefs,now+7*u.DAY))
        prefs.update(days=1,attempt=now+u.DAY)
        self.assertFalse(u.due(prefs,now+u.DAY+30))
        prefs.update(attempt=0,later=now+2*u.DAY)
        self.assertFalse(u.due(prefs,now+u.DAY))
        for bad in ['{', 'null', '{"enabled":"yes"}', json.dumps(dict(prefs,enabled=1))]:
            path.write_text(bad)
            self.assertTrue(u.load(path)[1])
            self.assertFalse(u.load(path)[0]['enabled'])

    def test_reject_redirects_and_bad_assets(self):
        for url in ['http://github.com/x','https://github.com.example.com/a','file:///c:/foo',
                    'https://x@github.com','https://example.com','https://github.com:443/x']:
            with self.assertRaises(u.UpdateError):
                u.Redirect().redirect_request(None,None,302,'',{},url)
        self.assertTrue(u.allowed('https://release-assets.githubusercontent.com/abc?query=ok'))
        for key,value in [('browser_download_url','https://example.com/a'),('digest',None),
                          ('size',-1),('size',513*u.MIB),('name','../setup.exe'),('state','new')]:
            row = release()
            row['assets'][1][key] = value
            with self.assertRaises(u.UpdateError):
                u.package(row,True)
        self.row['assets'].append(self.row['assets'][0])
        with self.assertRaises(u.UpdateError):
            u.package(self.row,False)
        self.http.assert_not_called()

    def download(self, installed=False, callback=lambda *a:None):
        return u.download(self.row,installed,self.stop,callback)

    def test_both_editions_no_overwrite(self):
        for installed in (True,False):
            updates = []
            path = self.download(installed,lambda n,total:updates.append(n))
            self.assertEqual(path.suffix,'.exe' if installed else '.zip')
            self.assertEqual(updates[-1],len(PAYLOAD))
            self.assertEqual(self.download(installed),path)
            path.write_bytes(b'keep this')
            with self.assertRaises(u.UpdateError):
                self.download(installed)
            self.assertEqual(path.read_bytes(),b'keep this')
        self.assertEqual(self.http.call_count,2)

    def test_reject_wrong_workflow_tag_or_missing_record(self):
        for record in [records(self.row,'another.yml'),records(self.row,tag='v0.9.1'),{'attestations':[]}]:
            self.info.return_value = record
            with self.assertRaises(u.UpdateError):
                self.download()
        self.http.assert_not_called()

    def test_cancel_corrupt_or_truncated(self):
        for content in [PAYLOAD[:-1],PAYLOAD+b'!',b'x'*len(PAYLOAD)]:
            self.http.side_effect = lambda url:Response(content)
            with self.assertRaises(u.UpdateError):
                self.download()
            self.assertEqual(list(self.home.iterdir()),[])
        self.http.side_effect = lambda url:Response(PAYLOAD)
        with self.assertRaises(u.UpdateError):
            self.download(callback=lambda *a:self.stop.set())
        self.assertEqual(list(self.home.iterdir()),[])

    def test_install_requires_verified_unchanged_file(self):
        if u.os.name != 'nt':
            self.skipTest('Windows launch')
        with patch.object(u.engine,'INSTALLED',True), patch.object(u.os,'startfile') as start:
            path = self.download(True)
            with self.assertRaises(u.UpdateError):
                u.launch(self.row,path,'0'*64)
            path.write_bytes(b'x'*len(PAYLOAD))
            with self.assertRaises(u.UpdateError):
                u.launch(self.row,path,SHA)
            start.assert_not_called()
            path.write_bytes(PAYLOAD)
            u.launch(self.row,path,SHA)
            start.assert_called_once()
            self.assertEqual(start.call_args.kwargs['arguments'], '--from-install "' + str(u.engine.HOME) + '"')

    def test_version_matches_package(self):
        self.assertEqual(u.VERSION,json.loads((Path(__file__).parents[1]/'package.json').read_text())['version'])
