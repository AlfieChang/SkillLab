import unittest, tempfile, json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import inventory as inv
import assess

class Registry(unittest.TestCase):
 def test_rename_mismatch(self):
  old=[dict(id='a',sha='v1',state='可见',name='A'),dict(id='z',sha='1',state='在盘',name='Z')]
  new=[dict(id='a',sha='v2',state='在盘',name='A'),dict(id='b',sha='1',state='在盘',name='B')]
  self.assertEqual({x['id'] for x in inv.diff(old,new)}, {'a','z','b'})
  self.assertFalse(inv.diff(old,old))
 def test_scope_and_hidden(self):
  with tempfile.TemporaryDirectory(dir=inv.D) as t:
   p=Path(t)/'alpha';p.mkdir()
   f=p/'SKILL.md';f.write_text('---\nname: alpha\ndescription: |\n  Helpful\n  tool\n---\nHome',encoding='utf-8-sig')
   (p/'.env').write_text('IGNORED')
   self.assertEqual(inv.meta(f.read_text(encoding='utf-8-sig'))['description'],'Helpful tool')
   one=inv.fingerprint(p)
   (p/'.env').write_text('CHANGED')
   self.assertEqual(one['sha'],inv.fingerprint(p)['sha'])
   (p/'do.py').write_text("import subprocess\nsubprocess.run(['dummy'])")
   self.assertNotEqual(one['sha'],inv.fingerprint(p)['sha'])
   self.assertIn('进程',inv.fingerprint(p)['signals'])
 def test_sensitive(self):
  self.assertNotIn('dummysecret',inv.clean('API_KEY=dummysecret'))
  self.assertNotIn('private',inv.clean('C:' + '/Users' + '/private/example'))
 def test_bad_or_absent(self):
  self.assertFalse(inv.meta('this is a sample'))
  self.assertFalse(inv.meta('---\nname: hi\n'))
 def test_answers(self):
  self.assertTrue(assess.grade("They didn’t refund $20.",{'must':[["didn't refund"],['$20']],'avoid':['wrong']})['ok'])
  self.assertFalse(assess.grade("20 days",{'must':[['2']]})['ok'])
  self.assertFalse(assess.grade("",{'must':[['foo']]})['ok'])
 def test_trigger(self):
  q=[dict(id=str(i),prompt='p',want=[e]) for i,e in enumerate(['A','B','-','-'])]
  out=assess.selection(q,['A','A','B','-'])
  self.assertEqual((out['hit'],out['tp'],out['fp'],out['fn'],out['tn']),(2,1,2,1,1))
  with self.assertRaises(ValueError):assess.selection(q,[])
 def test_version(self):
  self.assertFalse(assess.fresh(None,None))
  self.assertTrue(assess.fresh('same','same'))
  self.assertFalse(assess.fresh('same','other'))
if __name__=='__main__':unittest.main()
