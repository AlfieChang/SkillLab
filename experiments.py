"""Blind prompts and version-specific comparison receipts, never runs the evaluated skill."""
from inventory import digest,read,D,clean
from assess import validate,paired,selection
from pathlib import Path
from datetime import datetime
import json,re
PLACE=D/'local/experiments'
def unique_write(path,obj):
    with path.open('x',encoding='utf8') as f:json.dump(obj,f,ensure_ascii=False,indent=2)
def plan(suite,rows,where=PLACE):
    name=suite.get('id','')
    if not re.fullmatch('[a-z][a-z0-9_-]{1,45}',name):raise ValueError('使用新的英文实验编号')
    tasks=suite['cases'];validate(tasks)
    if not 1<=len(tasks)<=200:raise ValueError('需要 1 至 200 题')
    target=suite['skill']
    matched=[r for r in rows if r['name']==target and r['agent']=='Codex' and r['state']=='可见']
    if len(matched)!=1 or not matched[0]['sha']:raise ValueError('需要唯一且有指纹的 Codex 会话入口')
    for c in tasks:
        if not c.get('must') and not c.get('avoid'):raise ValueError('需要事先约定判据')
    root=where/name
    root.mkdir(exist_ok=False,parents=True)
    sign=digest(suite)
    unique_write(root/'suite.json',suite)
    unique_write(root/'protocol.json',dict(sha=matched[0]['sha'],suiteHash=sign,created=datetime.now().astimezone().isoformat()))
    for side in ('A','B'):
        rule='本组不加载被测技能，按通常方式作答。' if side=='A' else '本组在授权范围内使用 '+target+' 作答。'
        (root/(side+'.txt')).write_text(rule+'\n'+suite['instruction']+'\n\n'+'\n\n'.join(str(i+1)+'. '+c['prompt'] for i,c in enumerate(tasks)),encoding='utf8')
    empty=['']*len(tasks)
    unique_write(root/'answers.json',dict(source='',suiteHash=sign,A=empty,B=empty,review={}))
    return root
def record(root,rows):
    suite=read(root/'suite.json');run=read(root/'answers.json');p=read(root/'protocol.json')
    if digest(suite)!=p['suiteHash'] or p['suiteHash']!=run['suiteHash']:raise ValueError('题干或判据已变化，另起实验')
    if not any(x['name']==suite['skill'] and x['agent']=='Codex' and x['sha']==p['sha'] and x['state']=='可见' for x in rows):raise ValueError('技能版本有变化，不能合并结果')
    if not run['source'].strip() or any(not isinstance(v,str) or not v.strip() for k in 'AB' for v in run[k]):raise ValueError('先补齐两组独立答案与实验条件')
    if clean(run['source'])!=run['source'] or clean(suite['title'])!=suite['title']:raise ValueError('条件与标题需为不含敏感字段的短句')
    b=paired(suite,run)
    out={k:b[k] for k in ['title','source','skill','n','A','B','rawA','rawB','better','worse','tied','delta','cost','suiteHash']}
    out.update(id=suite['id'],sha=p['sha'],answers=digest(run),date=datetime.now().astimezone().isoformat(timespec='seconds'))
    unique_write(root/'result.json',dict(summary=out,checks=b['cases']))
    return out
def archive(rows):
    ret=[]
    for path in sorted(PLACE.glob('*/result.json')):
        b=read(path)['summary']
        fresh=any(r['name']==b['skill'] and r['agent']=='Codex' and r['state']=='可见' and r['sha']==b['sha'] for r in rows)
        intact=(digest(read(path.parent/'suite.json'))==b['suiteHash'] and digest(read(path.parent/'answers.json'))==b['answers'])
        ret.append(dict(b,current=fresh,intact=intact))
    return ret
