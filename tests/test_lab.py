import tempfile,json,unittest,sys
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import assess,inventory,lab,policy,experiments

class Flows(unittest.TestCase):
 def setUp(self):
  self.t=tempfile.TemporaryDirectory(dir=lab.D)
  self.base=Path(self.t.name)
  self.rows=[dict(name='skill',sha='abc',state='可见',version='1',id='c/1',agent='Codex',warnings=[])]
  self.suite=dict(id='example-v1',title='演示题',instruction='保持数值',skill='skill',cases=[dict(id='x',prompt='10 米',must=[['10']])])
 def tearDown(self):self.t.cleanup()
 def test_preview_and_history(self):
  row=dict(id='c/1',sha='abc',decision='先试验',reason='做小样')
  def check(items):return policy.validate_reviews({'schema':'skill-lab/review-1','items':items},self.rows,[])
  self.assertEqual(check([row]),[row])
  for items in [[row,row],[dict(row,sha='stale')],[dict(row,decision='执行')],[dict(row,reason='')],[dict(row,id='lost')],[dict(row,cmd='do')]]:
   with self.assertRaises(ValueError):check(items)
 def test_candidate_version(self):
  c=inventory.read(lab.EX/'candidates.json')
  self.assertTrue(c)
  one=c[0]
  obj=dict(schema='skill-lab/review-1',items=[dict(id='候选/'+one['id'],sha=inventory.digest(one),decision='待评估',reason='试验')])
  self.assertTrue(policy.validate_reviews(obj,[],c))
  one['trial']='另测'
  with self.assertRaises(ValueError):policy.validate_reviews(obj,[],c)
 def test_pin_rejects_change(self):
  with patch.object(lab,'STATE',self.base),patch.object(lab,'BASE',self.base/'base.json'):
   s=lab.snapshot(self.rows,{'notices':[]},{})
   with self.assertRaises(ValueError):lab.pin(s,'bad')
   lab.pin(s,s['key']);lab.pin(s,s['key'])
   self.assertEqual(len(list((self.base/'baselines').glob('*.json'))),1)
   self.rows[0]['sha']='v2'
   with self.assertRaises(ValueError):lab.check(s)
 def test_new_experiment(self):
  with patch.object(experiments,'PLACE',self.base):
   d=experiments.plan(self.suite,self.rows,self.base)
   self.assertNotIn('must',(d/'B.txt').read_text(encoding='utf8'))
   with self.assertRaises(ValueError):experiments.record(d,self.rows)
   f=d/'answers.json'
   lab.save(f,dict(inventory.read(f),source='模拟',A=['12 米'],B=['10 米'],ms=dict(A=[50],B=[150])))
   r=experiments.record(d,self.rows)
   self.assertEqual((r['A'],r['B'],r['better'],r['cost']['ms']['B']),(0,1,1,150))
   with self.assertRaises(FileExistsError):experiments.record(d,self.rows)
   self.rows[0]['sha']='v2'
   lab.save(f,{})
   changed=experiments.archive(self.rows)[0]
   self.assertFalse(changed['intact']);self.assertFalse(changed['current'])
 def test_holdout(self):
  d=experiments.plan(self.suite,self.rows,self.base)
  lab.save(d/'suite.json',dict(self.suite,title='新题'))
  with self.assertRaises(ValueError):experiments.record(d,self.rows)
 def test_replay(self):
  b=assess.paired(inventory.read(lab.EX/'suite.json'),inventory.read(lab.EX/'answers.json'))
  self.assertEqual((b['A'],b['B']),(1,2))
  self.assertEqual(b['cost'],{})
 def test_host_and_wb(self):
  for dir in ['.codex/skills/app','.codex/skills/app/sub','.workbuddy/skills/app','.workbuddy/skills-marketplace/skills/test']:
   p=self.base/dir;p.mkdir(parents=True,exist_ok=True)
   (p/'SKILL.md').write_text('---\nname: '+p.name+'\ndescription: plan\n---')
  items,_=inventory.inspect(self.base,{'names':['app','sub']})
  self.assertEqual(len(items),3)
  self.assertEqual(sum(i['state']=='可见' for i in items),2)
  self.assertEqual(len(policy.cross(items)),1)
 def test_host_validation(self):
  for names in [[],['x','x'],['bad\nname'],['d:/file']]:
   with self.assertRaises(ValueError):lab.validate_host(dict(names=names,source='Codex skills.list',observed=lab.now()))
 def test_demo(self):
  with patch.object(lab,'STATE',self.base):
   r=lab.report(lab.demo_snapshot(),True)
   self.assertEqual(len(r['items']),3)
   self.assertTrue(r['demo'])
   self.assertEqual(len(r['cross']),1)
 def test_optional_workbuddy(self):
  p=self.base/'.codex/skills/demo'
  p.mkdir(parents=True)
  (p/'SKILL.md').write_text('---\nname: demo\ndescription: example\n---')
  rows,info=inventory.inspect(self.base,dict(names=[]))
  self.assertFalse(info['notices'])
  self.assertEqual(rows[0]['state'],'仅在盘')
 def test_skip_links(self):
  p=self.base/'.codex/skills'
  p.mkdir(parents=True)
  ext=self.base/'outside'
  ext.mkdir()
  (ext/'SKILL.md').write_text('---\nname: external\ndescription: sample\n---')
  try:(p/'link').symlink_to(ext,target_is_directory=True)
  except OSError:self.skipTest('symlinks unavailable')
  self.assertEqual(inventory.inspect(self.base,dict(names=[]))[0],[])
if __name__=='__main__':unittest.main()
