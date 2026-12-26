"""Display policy only. Does not modify skill descriptions or influence the host."""
from collections import defaultdict
from inventory import D,read,digest,clean
import re
from pathlib import Path
def classify(rows,policy):
    for row in rows:
        cfg=policy.get(row["id"],{})
        repo=cfg.get("repo","")
        if repo and not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+",repo):
            raise ValueError("仓库应写成 owner/repo")
        row.update(group=clean(cfg.get("group")) or row["scope"],
                   use=clean(cfg.get("use")) or row["summary"] or "描述缺失，需回看入口。",
                   avoid=clean(cfg.get("avoid")) or "核实输入范围和权限后再决定是否使用。",
                   repo=repo,pin=clean(cfg.get("pin")),note=clean(cfg.get("scope")),
                   rule="人工整理" if cfg else "目录推定")
        row.pop("summary",None)
        row["watch"]=bool(set(row["signals"]) & {"凭据","删除","持久配置","外发","界面"})
    return rows

def cross(rows):
    group=defaultdict(list)
    for r in rows:group[r['name'].casefold()].append(r)
    return [dict(name=v[0]['name'],a=v[0]['id'],b=v[1]['id'],same=bool(v[0]['sha'] and v[0]['sha']==v[1]['sha'])) for k,v in sorted(group.items()) if len(v)==2 and len({a['agent'] for a in v})==2]

def preflight(rows,dependencies):
    by={(r['agent'],r['name']):r for r in rows}
    return [dict(name=name,why=clean(why),codex=by.get(('Codex',name),{}).get('state','未列出'),
                 buddy=by.get(('WorkBuddy',name),{}).get('state','未列出')) for name,why in dependencies.items()]

# No skill is automatically installed, approved or retired by these reviews.
DECISIONS={'待评估','先试验','建议保留','限定场景','建议暂缓','建议退役'}
def validate_reviews(obj,rows,queue):
    known={x['id']:x['sha'] for x in rows}
    known.update({'候选/'+c['id']:digest(c) for c in queue})
    if obj.get('schema')!='skill-lab/review-1' or not isinstance(obj.get('items'),list):raise ValueError('需要台账导出的复核单')
    items=obj['items'];seen=set()
    if not 1<=len(items)<=len(known):raise ValueError('无记录或超出记录上限')
    for x in items:
        if set(x)!={'id','sha','decision','reason'} or not all(isinstance(v,str) for v in x.values()):raise ValueError('复核字段不符')
        key=x['id']
        if key in seen or not x['sha'] or known.get(key)!=x['sha']:raise ValueError('条目重复、缺失或版本已变')
        seen.add(key)
        if x['decision'] not in DECISIONS or not x['reason'].strip() or len(x['reason'])>160 or clean(x['reason'])!=x['reason']:raise ValueError('请写明简短、无敏感信息的单行理由')
    return items
