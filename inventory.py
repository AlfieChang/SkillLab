"""No external dependencies. Treat every inspected document as untrusted data."""
import hashlib, json, os, re, stat
from pathlib import Path
from collections import Counter,defaultdict

D=Path(__file__).resolve().parent
def read(p,default=None):
    return json.loads(Path(p).read_text(encoding='utf-8-sig')) if Path(p).is_file() else default
def digest(o):
    return hashlib.sha256(json.dumps(o,sort_keys=True,ensure_ascii=False,separators=(',',':')).encode()).hexdigest()
def linked(p):
    s=p.lstat()
    return stat.S_ISLNK(s.st_mode) or bool(getattr(s,'st_file_attributes',0)&0x400)
def plain_file(p):
    try:return not linked(p) and p.is_file()
    except FileNotFoundError:return False

def explicit_policy(path):
    # Read only the supported block mapping. Never execute YAML or follow a link.
    agents=path/'agents'
    config=agents/'openai.yaml'
    try:
        if linked(agents) or not agents.is_dir() or not plain_file(config):return False
        with config.open('rb') as fp:raw=fp.read(65537)
        if len(raw)>65536:return False
        lines=raw.decode('utf-8-sig').splitlines()
    except (OSError,UnicodeError):return False
    policy=False
    depth=None
    for line in lines:
        if not line.strip() or line.lstrip().startswith('#'):continue
        if not line[0].isspace():
            policy=bool(re.fullmatch(r'policy *: *(?:#.*)?',line))
            depth=None
        elif policy:
            indent=len(line)-len(line.lstrip(' '))
            if depth is None:depth=indent
            if indent==depth and re.fullmatch(r' +allow_implicit_invocation *: +(?:false|False|FALSE)(?: +#.*)? *',line):
                return True
    return False

def explicit_only(path,metadata):
    return (metadata.get('disable-model-invocation','').lower()=='true'
            or bool(path and explicit_policy(path)))
def clean(s):
    s=' '.join(str(s or '').split())
    if re.search(r'(?i)[A-Z]:[\\/]|[/\\](users|home|mnt|private)[/\\]|\\\\|(?:api.?key|passw(?:or)?d|secret|cookie|token)\s*[:=]|sk-[\w-]{12,}|@[\w.-]+\.[a-z]{2,}|https?://\S+\?',s): return '含本地或敏感字段，已隐藏'
    return s[:195]
def meta(text):
    # Read a limited set of plain front matter fields, never deserialize YAML tags.
    seg=re.split(r'(?m)^---[ \t]*\r?$',text.lstrip('\ufeff'),maxsplit=2)
    if len(seg)!=3 or seg[0].strip():return {}
    lines=seg[1].splitlines()
    obj={}
    for i,line in enumerate(lines):
        m=re.match(r'^(name|description|description_zh|version|homepage|license|allowed-tools|disable-model-invocation)\s*:\s*(.*)$',line)
        if not m: continue
        k,s=m.groups()
        if k in ['description','description_zh'] or s in {'|','>-','>','|-'}:
            s='' if s.startswith(('>','|')) else s
            for extra in lines[i+1:]:
                if extra and not extra[0].isspace():break
                s+=' '+extra.strip()
        obj[k]=s.strip().strip('"\u0027')
    if 'version' not in obj:
        v=re.search(r'(?m)^ +version:\s*["\x27]?([0-9][\w.-]{0,30})',seg[1])
        if v:obj['version']=v[1]
    return obj

# An allowlist for versioning and signals; secrets, binaries, caches and links never enter the report.
TXT={'.md','.py','.ts','.tsx','.js','.jsx','.mjs','.cjs','.sh','.bat','.cmd','.ps1','.toml','.yml','.yaml','.html','.css','.json','.pyw','.psm1','.rb','.go','.txt','.svg','.rst','.rs','.dot','.vue','.mts'}
OMIT={'__pycache__','node_modules','venv','env','build','cache','temp','logs','__tests_cache__'}
SENSITIVE=re.compile(r'(?i)(?:^|[_.-])(?:secrets?|tokens?|cookies?|credentials?|passwords?|sessions?|id_rsa|private[-_]?key|auth[-_]?state)(?:$|[_.-])')
SIG={
 '联网':r'(?i)\b(?:requests|httpx|axios|aiohttp)\.(?:session|get|post|put|delete|request|client)|\bfetch\s*\(|urlopen\(|invoke-webrequest|\bcurl\s+https?://|\bWebSocket\(',
 '凭据':r'(?i)(?:getenv|environ|process\.env).{0,40}(?:api[_-]?key|token|secret|password)|cookies_from_browser|--cookies-from-browser|browser_cookie3',
 '进程':r'(?i)\bsubprocess\.|child_process|os\.system\s*\(|Start-Process|execFile\(',
 '写入':r'(?i)\.write_(?:text|bytes)\(|writeFile(?:Sync)?\(|shutil\.(?:copy|move)|Set-Content\b|open\([^\n]{0,120}[,\s]["\x27][wax][bt]?["\x27]',
 '删除':r'(?i)\.unlink\(|os\.(remove|rmdir)\(|shutil\.rmtree\(|\brm\s+-[a-z]*r|Remove-Item\b|rmSync\(',
 '持久配置':r'(?i)schtasks|Register-ScheduledTask|crontab\b|launchctl\b|\.codex[/\\]config\.toml|\.claude[/\\]settings\.json',
 '外发':r'(?i)sendMessage\(|send_mail\(|gmail\.users\(\)|\bgit push\b|\bnpm publish\b|channels?[/._-]publish',
 '界面':r'(?i)pyautogui|SetForegroundWindow|SendKeys|webbrowser\.open|keyboard\.send\('}
SIG={k:re.compile(v) for k,v in SIG.items()}
def files(path,issues,exclusions):
    try:
        with os.scandir(path) as it:children=sorted(it,key=lambda x:x.name)
    except OSError:issues.add('目录不可读');return
    for entry in children:
        p=Path(entry.path)
        try:
            info=entry.stat(follow_symlinks=False)
            if stat.S_ISLNK(info.st_mode) or getattr(info,'st_file_attributes',0)&0x400:exclusions['链接']+=1;continue
            if p.name.startswith('.') or p.name.lower() in OMIT or SENSITIVE.search(p.name):exclusions['隐藏、缓存或敏感项']+=1;continue
            if stat.S_ISDIR(info.st_mode):
                if plain_file(p/'SKILL.md') and p.name!='references':exclusions['嵌套技能']+=1;continue
                yield from files(p,issues,exclusions)
            elif stat.S_ISREG(info.st_mode) and (p.suffix.lower() in TXT or p.name in {'LICENSE','NOTICE'}):
                if info.st_size>4*1024*1024:exclusions['大文件']+=1;continue
                yield p
            else:exclusions['其他格式']+=1
        except OSError:issues.add('文件不可读')
def fingerprint(path):
    issues=set(); marks=defaultdict(set); hashes={}; excluded=Counter();size=0
    for p in files(path,issues,excluded):
        try: b=p.read_bytes()
        except OSError:issues.add('文件不可读');continue
        size+=len(b); rel=p.relative_to(path).as_posix()
        hashes[rel]=hashlib.sha256(b).hexdigest()
        suf=p.suffix.lower()
        if suf in {'.json','.svg','.css','.txt','.rst','.dot'} or p.name in {'LICENSE','NOTICE'}:continue
        # Do not infer permissions from claims. Only store labels and file class.
        text=b[:98304].decode('utf-8','ignore')
        if len(b)>98304:excluded['信号扫描截断']+=1
        for label,pattern in SIG.items():
            if pattern.search(text):marks[label].add('说明' if suf in {'.md','.yaml','.yml','.toml'} else '代码')
    return dict(sha=digest(hashes) if hashes and not issues else '',count=len(hashes),size=size,
                signals={k:sorted(v) for k,v in marks.items()},warnings=sorted(issues),exclusions=dict(excluded))
def unsafe_chain(p):
    for part in (*reversed(p.parents),p):
        try:
            if linked(part):return True
        except FileNotFoundError:break
    return False

def directories(d):
    if unsafe_chain(d) or not d.is_dir():return []
    return sorted((x for x in d.iterdir() if not linked(x) and x.is_dir()),key=lambda p:p.name)
def entries(path):
    for sub in directories(path):
        f=sub/'SKILL.md'
        if plain_file(f):yield sub
SAMPLES={'example','examples','sample','samples','test','tests','fixture','fixtures'}
def children(path,skip=()):
    # Plugin caches may include nested skills, but never index an arbitrary repository.
    for d in directories(path):
        if d.name.startswith('.') or d.name.lower() in OMIT:continue
        f=d/'SKILL.md'
        if plain_file(f):yield d
        if d.name.lower() not in skip:yield from children(d,skip)
def nested_entries(parent,pending):
    # Only search deeper for a host name that has no top-level entry.
    if pending:
        paths=children(parent,SAMPLES)
    else:
        paths=(p for base in (parent,parent/'skills',parent/'aliases') for p in entries(base))
    for p in paths:
        if p.name.startswith('.') or p.name.lower() in OMIT:continue
        if p.parent==parent and p.name.lower() in SAMPLES:continue
        m=front(p)
        name=m.get('name','')
        if not name:continue
        direct=p.parent==parent or (p.parent.parent==parent and p.parent.name in {'skills','aliases'})
        if name.casefold() in pending or (direct and explicit_only(p,m)):
            yield p,m
def cache_rows(home,agent):
    for market in directories(home/agent/'plugins/cache'):
        for provider in directories(market):
            for version in directories(provider):
                if plain_file(version/'SKILL.md'):yield provider.name,version.name,version
                for d in children(version):yield provider.name,version.name,d
def front(p):
    f=p/'SKILL.md'
    try:
        if linked(f):return {}
        with f.open('rb') as fp:return meta(fp.read(32768).decode('utf-8-sig','replace'))
    except OSError:return {}
def inspect(home,host,extra=None):
    home=Path(home); visible=set(host['names']); seen=set();registry=[]; notices=[]
    wb=home/'.workbuddy/skills';cache=Counter()
    roots=[('用户',home/'.codex/skills','Codex'),('共享目录',home/'.agents/skills','Codex'),('内置',home/'.codex/skills/.system','Codex'),('个人目录',wb,'WorkBuddy')]
    # A folder with its own SKILL.md is one entry, its references are not independent installations.
    for sub in directories(wb):
        if not plain_file(sub/'SKILL.md'):roots.append(('技能组',sub,'WorkBuddy'))
    for key,folder in (extra or {}).items():roots.append((key,Path(folder),'Codex'))
    def add(p,ag,scope,m,plugin='',ver='',override=None,entry_id=None):
        name=clean(m.get('name') or (p.name if p else override))
        alias=(plugin+':' if plugin else '')+name
        if ag=='Codex' and alias not in visible:
            cand=[v for v in visible if v.casefold()==alias.casefold()]
            if len(cand)==1:alias=cand[0]
        shown=ag=='Codex' and alias in visible
        if shown:seen.add(alias)
        # ID is independent of content and dates. Different folders must never collapse.
        origin=(scope+'/'+(plugin+('/'+name if plugin else '') if plugin else (p.parent.name+'/' if scope=='技能组' else '')+(p.name if p else alias)))
        k=entry_id or ag+'/'+origin
        row=dict(id=k,name=alias,agent=ag,scope=scope,state=('可见' if shown else '仅在盘'),version=clean(m.get('version') or ver),
                 summary=clean(m.get('description_zh') or m.get('description')),auto=explicit_only(p,m),
                 license=clean(m.get('license')),sha='',signals={},count=0,size=0,exclusions={},warnings=[])
        if p:
            row.update(fingerprint(p))
            if not m.get('name') or not m.get('description'):row['warnings'].append('名称或描述待核')
        else:row['warnings'].append('仅有会话元数据，未关联唯一文件')
        registry.append(row)
    parents=[]
    host_names={n.casefold() for n in visible}
    for scope,d,ag in roots:
        try:
            if unsafe_chain(d) or (d.exists() and not d.is_dir()):
                notices.append(ag+' / '+scope+' 非普通目录')
                continue
            for p in entries(d):
                if p.name=='.system':continue
                add(p,ag,scope,front(p))
                if ag=='Codex' and scope in {'用户','共享目录'}:parents.append((scope,d,p))
        except OSError:notices.append(ag+' / '+scope+' 读取不完整')
    pending={n.casefold() for n in visible-seen}
    nested=[]
    for scope,d,parent in parents:
        try:
            for child,m in nested_entries(parent,pending):nested.append((scope,d,child,m))
        except OSError:notices.append('Codex / '+scope+' 嵌套入口读取不完整')
    # Preserve unique legacy IDs. Disambiguate equal folder names across parents and roots.
    leaves=Counter(child.name for _,_,child,_ in nested)
    for scope,d,child,m in nested:
        entry_id=None
        if leaves[child.name]>1:
            entry_id='Codex/嵌套入口/'+scope+'/'+child.relative_to(d).as_posix()
        add(child,'Codex','嵌套入口',m,entry_id=entry_id)
    candidates=defaultdict(list)
    try:
        for plug,version,p in cache_rows(home,'.codex'):
            meta1=front(p);n=plug+':'+(meta1.get('name') or p.name)
            if n.casefold() in host_names:candidates[n.casefold()].append((plug,version,p,meta1))
            else:cache['Codex']+=1
    except OSError:notices.append('Codex 插件缓存读取不完整')
    try:cache['WorkBuddy']=sum(1 for _ in cache_rows(home,'.workbuddy'))
    except OSError:notices.append('WorkBuddy 插件缓存读取不完整')
    for n in sorted(visible-seen):
        choices=candidates.get(n.casefold(),[])
        if len(choices)==1:
            plug,ver,p,m=choices[0];add(p,'Codex','插件',m,plug,ver)
        else:
            cache['Codex']+=len(choices)
            add(None,'Codex','会话',{},override=n)
    count=Counter((x['agent'],x['name'].casefold()) for x in registry)
    for x in registry:
        if count[x['agent'],x['name'].casefold()]>1:
            x['state']='同名待核';x['warnings'].append('同宿主重名，无法推定使用哪份')
    if len({x['id'] for x in registry})!=len(registry):raise ValueError('登记编号重复，请复核目录归属')
    return registry,dict(cache=dict(cache),notices=notices)
def diff(old,new):
    a={n['id']:n for n in old}; b={n['id']:n for n in new}
    changes=[]
    for k in sorted(set(a)|set(b)):
        left=a.get(k,{});right=b.get(k,{})
        types=[]
        if not left:types=['新增']
        elif not right:types=['未再发现']
        else:
            for key,title in [('sha','文件变化'),('state','可见性变化'),('version','版本变化'),('name','入口改名'),('warnings','检查变化')]:
                if left.get(key)!=right.get(key):types.append(title)
        if types:changes.append(dict(id=k,name=(right or left)['name'],types=types,before=left.get('sha','')[:10],after=right.get('sha','')[:10]))
    return changes
