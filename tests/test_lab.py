import tempfile,json,unittest,sys,shutil,subprocess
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
 def skill(self,folder,name,policy=None,header=''):
  p=self.base/folder
  p.mkdir(parents=True)
  (p/'SKILL.md').write_text('---\nname: '+name+'\ndescription: synthetic\n'+header+'---\n',encoding='utf8')
  if policy is not None:
   (p/'agents').mkdir()
   (p/'agents/openai.yaml').write_text(policy,encoding='utf-8-sig')
  return p
 def test_explicit_policy_is_scoped(self):
  skill=self.skill('.codex/skills/root','root','')
  config=skill/'agents/openai.yaml'
  for policy,expected in [
   ('interface:\n  display_name: demo\npolicy:\n  # comment\n  allow_implicit_invocation: false # manual',True),
   ('policy:\n  allow_implicit_invocation: true',False),
   ('policy:\n  allow_implicit_invocation: "false"',False),
   ('policy:\n  other:\n    allow_implicit_invocation: false',False),
   ('policy:\n  # allow_implicit_invocation: false\nother:\n  allow_implicit_invocation: false',False),
   ('description: |\n  policy:\n    allow_implicit_invocation: false',False),
   ('allow_implicit_invocation: false',False)]:
   with self.subTest(policy=policy):
    config.write_text(policy,encoding='utf-8-sig')
    rows,_=inventory.inspect(self.base,dict(names=['root']))
    self.assertIs(rows[0]['auto'],expected)
    self.assertEqual(rows[0]['state'],'可见')
 def test_nested_aliases_without_host(self):
  config='policy:\n  allow_implicit_invocation: false\n'
  self.skill('.codex/skills/main','main')
  alias=self.skill('.codex/skills/main/skills/legacy','legacy',config)
  self.skill('.codex/skills/main/docs/other','other',config)
  self.skill('.codex/skills/main/examples/fake','fake',config)
  self.skill('.codex/skills/main/examples/copied','legacy',config)
  self.skill('.codex/skills/main/tests/duplicate','main')
  self.skill('.codex/skills/main/ordinary','ordinary')
  self.skill('.agents/skills/shared','shared')
  self.skill('.agents/skills/shared/manual','manual',header='disable-model-invocation: true\n')
  for names in [[],['main'],['main','LEGACY']]:
   with self.subTest(names=names):
    rows,_=inventory.inspect(self.base,dict(names=names))
    self.assertEqual(len(rows),4)
    self.assertEqual(sum(r['state']=='可见' for r in rows),len(names))
    self.assertEqual({r['name'].lower() for r in rows if r['auto']},{'manual','legacy'})
    entry=next(r for r in rows if r['name'].lower()=='legacy')
    self.assertEqual(entry['id'],'Codex/嵌套入口/legacy')
    self.assertEqual(entry['sha'],inventory.fingerprint(alias)['sha'])
    self.assertEqual(len(entry['sha']),64)
 def test_same_folder_name_in_different_roots(self):
  for root in ['.codex','.agents']:
   self.skill(root+'/skills/main',root[1:])
   self.skill(root+'/skills/main/old','legacy',header='disable-model-invocation: true\n')
  rows,_=inventory.inspect(self.base,dict(names=['legacy']))
  self.assertEqual(len({r['id'] for r in rows}),4)
  self.assertEqual([r['state'] for r in rows if r['name']=='legacy'],['同名待核']*2)
 def test_policy_and_nested_links(self):
  # Simulate the link guard even on hosts that cannot create symlinks.
  config='policy:\n  allow_implicit_invocation: false'
  root=self.skill('.codex/skills/main','main',config)
  alias=self.skill('.codex/skills/main/old','old',config)
  linked=inventory.linked
  for link in [root/'agents',root/'agents/openai.yaml']:
   with patch.object(inventory,'linked',side_effect=lambda p:p in {link,alias} or linked(p)):
    rows,_=inventory.inspect(self.base,dict(names=[]))
    self.assertEqual([(r['name'],r['auto']) for r in rows],[('main',False)])
 @unittest.skipUnless(shutil.which('node'),'optional Node.js runtime unavailable')
 def test_dashboard_search(self):
  page=(lab.D/'dashboard.html').read_text(encoding='utf8')
  engine=page.split('/* ==== ENGINE START ==== */')[1].split('/* ==== ENGINE END ==== */')[0]
  script=engine+"""
const assert=require('node:assert/strict')
const rows=[{name:'a',avoid:'demo'},{name:'b',repo:'owner/demo'},{name:'c',signals:{demo:['代码']}},
 {name:'demo-extra'},{name:'DEMO',agent:'Codex',auto:true},{name:'demo',agent:'WorkBuddy'}]
 .map(r=>({signals:{},...r}))
const found=matchRows(rows,' dEmO ')
assert.deepEqual(found.map(r=>r.name),['DEMO','demo','demo-extra','a','b','c'])
assert.deepEqual(found.slice(3).map(r=>r.match),['仅匹配边界','仅匹配仓库','仅匹配权限'])
assert.deepEqual(matchRows(rows,'demo','Codex','','explicit').map(r=>r.name),['DEMO'])
assert.deepEqual(matchRows(rows,'','WorkBuddy','','explicit'),[])
assert.deepEqual(matchRows(rows,''),rows)
assert(!rows.some(r=>'match' in r))
"""
  subprocess.run(['node','-'],input=script,encoding='utf8',check=True,timeout=10,
                 creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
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
