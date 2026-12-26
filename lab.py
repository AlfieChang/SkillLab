"""SkillLab: offline, read-only with respect to skill hosts. Stdlib Python 3.12+."""
import argparse,contextlib,sys,os,json,re,time,tempfile,shutil
from datetime import datetime
from pathlib import Path
from inventory import D,read,digest,diff,inspect
import assess,policy,experiments

DATA=D/'local'; STATE=DATA/'state'; OUT=D/'outputs'; EX=D/'examples'
LATEST=STATE/'latest.json'; BASE=STATE/'baseline.json'; REV=STATE/'reviews.json'
def now():return datetime.now().astimezone().isoformat(timespec='seconds')
def stamp():return datetime.now().strftime('%Y%m%d-%H%M%S-%f')
def atomic(path,text):
    path.parent.mkdir(exist_ok=True,parents=True)
    fd,tmp=tempfile.mkstemp(dir=path.parent,suffix='.tmp')
    try:
        with os.fdopen(fd,'w',encoding='utf8',newline='\n') as f:f.write(text)
        os.replace(tmp,path)
    finally:
        if os.path.isfile(tmp):os.unlink(tmp)
def save(p,doc):atomic(p,json.dumps(doc,ensure_ascii=False,sort_keys=True,indent=1))
def key(rows):return digest(sorted([[a['id'],a['name'],a['sha'],a['state'],a['version'],a['warnings']] for a in rows]))
def snapshot(rows,info,host):
    return dict(schema=1,date=now(),key=key(rows),host=host,info=info,rows=rows)
def validate_host(host):
    names=host['names']
    if not isinstance(names,list) or not names or any(not isinstance(n,str) or not n.strip() or len(n)>150 or re.search(r'[\\/\r\n<>]',n) for n in names) or len(set(names))!=len(names):
        raise ValueError('会话名称清单无效')
    dt=datetime.fromisoformat(host['observed'])
    if dt.tzinfo is None or dt.timestamp()>time.time()+300:raise ValueError('会话采集时间必须带时区且不能在未来')
    if host['source']!='Codex skills.list':raise ValueError('需要 Codex skills.list 分页采集')
    return dict(names=sorted(names),source=host['source'],observed=host['observed'])
def scan(host=None):
    host=host or read(DATA/'host.json')
    host=validate_host(host) if host else dict(names=[],observed='',source='disk only')
    rows,info=inspect(Path.home(),host)
    if not any(r.get('sha') for r in rows) and LATEST.exists() and any(r.get('sha') for r in read(LATEST)['rows']):
        raise ValueError('本次未找到可读文件，保留前次快照')
    return snapshot(rows,info,host)
def check(s):
    if not s or s['schema']!=1 or key(s['rows'])!=s['key']:raise ValueError('无快照或索引不符，先恢复快照或执行 scan')
    return s
def pin(s,confirmation):
    check(s)
    if not s['rows'] or s['info']['notices'] or any(not r['sha'] for r in s['rows']):raise ValueError('缺少有效指纹或扫描不完整，不接受新基线')
    if confirmation!=s['key']:raise ValueError('请先检查版本变化，使用快照完整编号确认')
    if BASE.exists():save(STATE/'baselines'/(stamp()+'.json'),check(read(BASE)))
    save(BASE,s)
def tests(s,sel=None):
    from probes import run
    by={r['name']:r for r in s['rows'] if r['agent']=='Codex' and r['state']=='可见'}
    results=run(sel)
    for t in results:
        if t['id'] not in by and t['status']=='pass':t.update(status='skip',detail='缺少可见性确认，验证结果未绑定')
    if not results:raise ValueError('没有匹配的已审查测试')
    for result in results:
        result['sha']=by.get(result['id'],{}).get('sha','')
    return dict(date=now(),key=s['key'],results=results)
def report(s, demo=False):
    check(s)
    base=check(read(BASE)) if not demo and BASE.exists() else None
    old=base['rows'] if base else s['rows']
    config={} if demo else read(DATA/'settings.json',{})
    rows=policy.classify([dict(r) for r in s['rows']],config.get('rules',{}))
    by={r['name']:r for r in rows if r['agent']=='Codex' and r['state']=='可见'}
    data={'date':'','results':[]} if demo else read(STATE/'probes.json',{'date':'','results':[]})
    for t in data['results']:
        row=by.get(t['id'])
        t['current']=assess.fresh(t.get('sha'),(row or {}).get('sha'))
        if row:row['test']=t['status'] if t['current'] else 'stale'
    select=ab=None
    if demo:
        select=assess.selection(read(EX/'menu.json'),read(EX/'picks.json')['answers'])
        select.update(source='合成示例，不代表真实路由。',date='',current=True)
        ab=assess.paired(read(EX/'suite.json'),read(EX/'answers.json'))
        ab['current']=True
    elif (DATA/'selection.json').exists():
        test=read(DATA/'selection.json')
        select=assess.selection(test['cases'],test['answers'])
        select.update(source=clean(test['source']),date=clean(test['date']),current=bool(s['host']['names']) and test.get('catalog')==digest(sorted(s['host']['names'])))
    if not demo and (DATA/'comparison.json').exists():
        comp=read(DATA/'comparison.json')
        ab=assess.paired(comp['suite'],comp['run'])
        ab['current']=assess.fresh(comp.get('sha'),by.get(ab['skill'],{}).get('sha'))
    queue=read(EX/'candidates.json') if demo else read(DATA/'candidates.json',[])
    if len({c['id'] for c in queue})!=len(queue):raise ValueError('候选编号不唯一')
    for c in queue:
        if not re.fullmatch(r'[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+',c['repo']):raise ValueError('候选仓库格式为 owner/repo')
        c['sha']=digest(c)
    rev=[] if demo else read(REV,[])
    changes=diff(old,rows)
    allids={r['id']:r['sha'] for r in rows}
    allids.update({'候选/'+c['id']:c['sha'] for c in queue})
    current={}
    for x in rev:
        x['expired']=x['sha']!=allids.get(x['id'])
        if not x['expired']:current[x['id']]=x
    groups=policy.cross(rows)
    return dict(date=s['date'],key=s['key'],baseline=base['date'] if base else '',host=s['host']['observed'],demo=demo,
        items=rows,info=s['info'],changes=changes,cross=groups,probes=data,selection=select,ab=ab,queue=queue,
        reviews=current,history=list(reversed(rev)),gaps=policy.preflight(rows,config.get('dependencies',{})),
        refs=read(D/'sources.json'),experiments=[] if demo else experiments.archive(rows),
        policy=config.get('boundaries',[]),testHistory=[] if demo else [read(p) for p in sorted((STATE/'runs').glob('*.json'),reverse=True)[:12]])

def demo_snapshot():
    with tempfile.TemporaryDirectory(dir=STATE) as tmp:
        root=Path(tmp)
        for agent,name,text in [('.codex','sample-format','统一日期格式'),('.codex','sample-compare','比较两份清单'),('.workbuddy','sample-format','统一日期格式并检查空值')]:
            p=root/agent/'skills'/name
            p.mkdir(parents=True)
            (p/'SKILL.md').write_text('---\nname: '+name+'\ndescription: '+text+'\n---\n',encoding='utf8')
        h=dict(names=['sample-compare','sample-format'],observed=now(),source='synthetic')
        rows,info=inspect(root,h)
        return snapshot(rows,info,h)
def render(s,demo=False):
    payload=report(s,demo)
    filename='demo.html' if demo else 'SkillLab.html'
    template=(D/'dashboard.html').read_text(encoding='utf8')
    assert template.count('/*PAYLOAD*/')==1
    raw=json.dumps(payload,ensure_ascii=False,sort_keys=True,separators=(',',':')).replace('<',r'\u003c').replace('>',r'\u003e').replace('&',r'\u0026').replace('\u2028',r'\u2028').replace('\u2029',r'\u2029')
    atomic(OUT/filename,template.replace('/*PAYLOAD*/',raw))
    print(filename,len(payload['items']),'rows',len(payload['changes']),'changes',s['key'])
def record_results(res):
    save(STATE/'runs'/(stamp()+'.json'),res)
    combined={r['id']:r for r in read(STATE/'probes.json',{'results':[]})['results']}
    combined.update({r['id']:dict(r,date=res['date']) for r in res['results']})
    save(STATE/'probes.json',dict(date=res['date'],results=list(combined.values())))
def update(s):
    check(s);save(STATE/'scans'/(stamp()+'.json'),dict(date=s['date'],key=s['key'],base=read(BASE,{}).get('key'),changes=diff(read(BASE,s)['rows'],s['rows'])))
    if LATEST.exists():
        prev=read(LATEST)
        if prev.get('key')!=s['key']:save(STATE/'snapshots'/(stamp()+'.json'),prev)
    save(LATEST,s)
def resolve_review(obj,s):
    check(s)
    return policy.validate_reviews(obj,s['rows'],read(DATA/'candidates.json',[]))
def main(args=None):
    p=argparse.ArgumentParser(description='SkillLab 本机管理与评测，默认只读技能目录')
    subs=p.add_subparsers(dest='cmd',required=True)
    subs.add_parser('demo',help='用独立合成数据生成示例页，不扫描本机')
    for k in ['scan','refresh','probe']:
        sc=subs.add_parser(k,help={'scan':'仅盘点','refresh':'盘点后尝试运行已授权的小样；未授权会跳过','probe':'盘点并执行指定小样'}[k])
        if k=='probe':sc.add_argument('ids',nargs='+')
        sc.add_argument('--host',type=Path,help='Codex 分页可见列表 JSON')
    subs.add_parser('render',help='用本机最近一次结果重建 HTML，不重测')
    subs.add_parser('status',help='展示快照与版本变化')
    subs.add_parser('plan',help='冻结判据并生成两份不带评分词的题面').add_argument('file',type=Path)
    subs.add_parser('record',help='核对前后指纹并登记一次 A/B 结果').add_argument('id')
    sc=subs.add_parser('pin',help='显式确认版本基线，留存旧版');sc.add_argument('key')
    sc=subs.add_parser('review',help='只导入建议，不更改宿主');sc.add_argument('file',type=Path);sc.add_argument('--confirm')
    for k in ['pair','menu']:
        sc=subs.add_parser(k,help='重放对照或选技评测');sc.add_argument('suite',type=Path);sc.add_argument('run',type=Path);sc.add_argument('--out',type=Path)
    a=p.parse_args(args)
    if a.cmd=='demo':render(demo_snapshot(),True);return 0
    if a.cmd in ('pair','menu'):
        suite,run=read(a.suite),read(a.run)
        z=assess.paired(suite,run) if a.cmd=='pair' else assess.selection(suite,run['answers'])
        if a.out:
            if a.out.suffix.lower()!='.json' or a.out.exists():raise ValueError('请指定不存在的结果 JSON 文件')
            with a.out.open('x',encoding='utf8') as dest:json.dump(z,dest,ensure_ascii=False,indent=2)
        print(json.dumps({k:v for k,v in z.items() if k!='cases'},ensure_ascii=False));return 0
    if a.cmd in ('scan','refresh','probe'):
        h=validate_host(read(a.host)) if a.host else None
        s=scan(h)
        if h:save(DATA/'host.json',h)
        update(s);code=2 if s['info']['notices'] else 0
        if a.cmd!='scan':
            res=tests(s,getattr(a,'ids',None));record_results(res)
            for t in res['results']:
                print(t['id'],t['status'],t['ms'])
                if t['status']!='pass':code=2
        render(s);return code
    s=check(read(LATEST))
    if a.cmd in ('plan','record'):
        if a.cmd=='record' and not re.fullmatch('[a-z][a-z0-9_-]{1,45}',a.id):raise ValueError('实验编号不合法')
        if scan()['key']!=s['key']:raise ValueError('请先重新盘点，不直接沿用旧指纹')
        if a.cmd=='plan':
            print(experiments.plan(read(a.file),s['rows']));return 0
        print(experiments.record(experiments.PLACE/a.id,s['rows']))
    if a.cmd=='status':
        rr=report(s);print(s['key'],s['date'],len(s['rows']),len(rr['changes']));print(json.dumps(rr['changes'][:30],ensure_ascii=False));return 0
    if a.cmd=='pin':
        if scan()['key']!=s['key']:raise ValueError('磁盘现状已经改变，重新盘点后再核对')
        pin(s,a.key)
    if a.cmd=='review':
        obj=read(a.file);items=resolve_review(obj,s);sig=digest(items)
        if not a.confirm:
            for k in items:print(k['id'],k['decision'],k['reason'])
            print('只预览。导入时加 --confirm',sig);return 0
        if sig!=a.confirm:raise ValueError('复核单已变化')
        if scan()['key']!=s['key']:raise ValueError('安装现场有变化，请重新盘点')
        log=read(REV,[])
        if any(v['batch']==sig for v in log):raise ValueError('此批次已登记')
        save(REV,log+[dict(v,batch=sig,date=now()) for v in items])
    render(s);return 0

@contextlib.contextmanager
def lock():
    STATE.mkdir(exist_ok=True,parents=True)
    target=STATE/'running.lock'
    try:fd=os.open(target,os.O_CREAT|os.O_WRONLY|os.O_EXCL)
    except FileExistsError:raise ValueError('已有任务在运行。若上次异常中止，请先核对 running.lock 内的进程号')
    try:
        os.write(fd,str(os.getpid()).encode());yield
    finally:os.close(fd);target.unlink(missing_ok=True)

if __name__=='__main__':
    try:
        with lock():sys.exit(main())
    except (OSError,KeyError,ValueError,TypeError) as exc:
        print('ERROR',type(exc).__name__,str(exc)[:180],file=sys.stderr);sys.exit(1)
