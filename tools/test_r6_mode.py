import sys,json,tempfile,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import tekst
class Mode(unittest.TestCase):
    def test_moved_files(self):
        with tempfile.TemporaryDirectory() as td:
            d=Path(td)/"ua"
            d.mkdir()
            for name in ["dani.json","perenapravlennia.json"]:
                f=d/name
                f.write_text(json.dumps({"meta":{"judex_test_only":True}}))
                with self.assertRaises(SystemExit):tekst.pereviryty_rezhym_ua(td,False)
                tekst.pereviryty_rezhym_ua(td,True)
                f.write_text('{"meta":{}}')
                with self.assertRaises(SystemExit):tekst.pereviryty_rezhym_ua(td,False)
    def test_marked_release_blocks_write(self):
        import subprocess,shutil
        base=Path(__file__).resolve().parent
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)/'site'
            shutil.copytree(base/'fikstury'/'sait',root)
            (root/'tools').mkdir()
            shutil.copyfile(base/'tekst.py',root/'tools/tekst.py')
            mark=root/'ua/dani.json'
            doc=json.loads(mark.read_text())
            doc['meta']['judex_test_only']=True
            mark.write_text(json.dumps(doc))
            cmd=[sys.executable,'-I',str(root/'tools/tekst.py'),'--dzherela',str(base/'fikstury/dzherela')]
            for mode in [[],['--test-bez-publikatsii']]:
                r=subprocess.run(cmd+mode,capture_output=True,text=True)
                self.assertEqual(r.returncode,0 if mode else 1,r.stderr)
                if not mode:self.assertIn('тестова збірка',r.stderr)
                self.assertFalse((root/'sitemap.xml').exists())

    def test_pair_origin(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder=Path(tmp)/'ua'
            folder.mkdir()
            origin=dict(mode='production',dubli='1'*64,vypravlennia='2'*64)
            def put(name, **changes):
                (folder/name).write_text(json.dumps(dict(meta=dict(judex_origin={**origin,**changes}))))
            put('dani.json')
            for change in [dict(mode='test'),dict(dubli='3'*64),dict(vypravlennia='')]:
                put('perenapravlennia.json',**change)
                with self.assertRaises(SystemExit):
                    tekst.pereviryty_rezhym_ua(tmp,False)
            put('perenapravlennia.json')
            tekst.pereviryty_rezhym_ua(tmp,False)
            put('dani.json',mode='test')
            put('perenapravlennia.json',mode='test')
            with self.assertRaises(SystemExit):
                tekst.pereviryty_rezhym_ua(tmp,False)
