from pathlib import Path
import tempfile
import unittest
import sys
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import lab
from tools.check_repo import check_file

class Portable(unittest.TestCase):
    def test_publication_boundary(self):
        for f in ("local/host.json","data/host.json","state/latest.json","outputs/SkillLab.html","logs/run.txt"):
            self.assertTrue(check_file(f,"100644",b'{}'))
        self.assertTrue(check_file("README.md","120000",b'local/host.json'))
        self.assertTrue(check_file("README.md","100644",b'ghp_'+b'x'*36))
        self.assertFalse(check_file("README.md","100644",b'Synthetic.'))

    def test_empty_boot_and_demo(self):
        with tempfile.TemporaryDirectory(dir=lab.D) as tmp:
            root=Path(tmp)
            data=root/'local'
            state=data/'state'
            out=root/'outputs'
            with patch.multiple(lab, DATA=data, STATE=state, OUT=out, REV=state/'reviews.json',
                                LATEST=state/'latest.json', BASE=state/'baseline.json'), patch.object(Path,'home',return_value=root):
                with lab.lock():
                    self.assertEqual(lab.main(['scan']),0)
                    before=(out/'SkillLab.html').read_bytes()
                    self.assertFalse(lab.read(lab.LATEST)['rows'])
                    self.assertEqual(lab.main(['demo']),0)
                    self.assertEqual((out/'SkillLab.html').read_bytes(),before)
                    self.assertIn('sample-format',(out/'demo.html').read_text(encoding='utf8'))
                    self.assertFalse(lab.read(lab.LATEST)['rows'])
                    self.assertFalse((data/'host.json').exists())

    def test_embedded_payload_is_escaped(self):
        fake='</script><script>throw 404</script>'
        with tempfile.TemporaryDirectory(dir=lab.D) as tmp:
            with patch.object(lab,'OUT',Path(tmp)),patch.object(lab,'report',return_value={'items':[fake],'changes':[]}):
                lab.render({'key':'sample'})
            page=(Path(tmp)/'SkillLab.html').read_text(encoding='utf8')
            self.assertNotIn(fake,page)
            self.assertIn(r'\u003c/script\u003e',page)

    def test_untrusted_config_is_not_a_command(self):
        with self.assertRaises(ValueError):
            lab.validate_host({'names':['../../skill'],'source':'Codex skills.list','observed':lab.now()})
if __name__=='__main__':
    unittest.main()
