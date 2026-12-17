"""Verify the bundled .rejuice artwork without a local comparison."""
import ctypes
import os
import sys
import tkinter as tk
import tempfile
import unittest
from pathlib import Path
from PIL import Image,ImageGrab
import branding,desktop


class Branding(unittest.TestCase):
    def test_artwork(self):
        sizes=[16,20,24,28,32,36,40,48,64,96,128,256,512]
        for n in sizes:
            with Image.open(branding.ASSETS/f'PNG/Rejuice-{n}.png') as image:
                self.assertEqual(image.size,(n,n))
                image.verify()
        with Image.open(branding.ICO) as icon:
            self.assertEqual(icon.ico.sizes(),{(n,n) for n in sizes[:-1]})
            for size in icon.ico.sizes():
                icon.ico.getimage(size).load()

    def test_offline(self):
        page=branding.report_html('<title>.rejuice</title><style></style><header><!--REJUICE-MARK-->.rejuice</header>')
        self.assertIn(branding.uri('Rejuice-Tray.svg'),page)
        self.assertIn(branding.uri('Rejuice.svg'),page)
        self.assertIn(branding.uri('PNG/Rejuice-32.png'),page)
        self.assertNotIn('<!--REJUICE-MARK-->',page)
        self.assertNotIn('https:',page)

    @unittest.skipUnless(os.name=='nt','Windows desktop check')
    def test_windows(self):
        branding.app_id()
        with tempfile.TemporaryDirectory() as tmp:
            root=tk.Tk()
            app=desktop.Window(root,data=Path(tmp))
            try:
                self.assertEqual([v.get() for v in app.paths],['',''])
                self.assertEqual([v.get() for v in app.labels],['Before','After'])
                for i,label in enumerate(('Before','After')):
                    app.paths[i].set('D:\\Exports\\'+label+'\\raw_files')
                root.update()
                if shots:
                    root.after(350,root.quit)
                    root.mainloop()
                    ImageGrab.grab(window=root.winfo_id()).save('screenshots/Dashboard.png')
                child=tk.Toplevel(root)
                branding.window_icon(child)
                root.update()
                for window in (root,child):
                    handle=int(window.wm_frame(),16)
                    for size in (0,1):
                        self.assertTrue(ctypes.windll.user32.SendMessageW(handle,127,size,0))
            finally:app.close()


shots=__name__=='__main__' and '--shots' in sys.argv
if __name__=='__main__':
    if shots:sys.argv.remove('--shots')
    unittest.main()
