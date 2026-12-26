"""Pure offline replay. All checks are literal expressions, never executable input."""
import re,unicodedata,statistics
from inventory import digest
def fresh(current,previous):
    return bool(current and previous and current==previous)
def norm(s):
    return ' '.join(unicodedata.normalize('NFKC',s).replace('’',"'").replace('‘',"'").replace('“','"').replace('”','"').casefold().split())
def contains(s,word):
    w=norm(word)
    if not w:raise ValueError('空评分词')
    pat=re.escape(w)
    if w[-1].isdigit():pat+=r'(?!\d)'
    if w[0].isdigit():pat=r'(?<!\d)'+pat
    return bool(re.search(pat,s))
def grade(answer,case):
    if not isinstance(answer,str) or not answer.strip():return dict(ok=False,missing=['缺少答案'],bad=[])
    s=norm(answer)
    if any(not isinstance(group,list) or not group or any(not isinstance(v,str) for v in group) for group in case.get('must',[])):
        raise ValueError('must 应为二维词组')
    missing=[g[0] for g in case.get('must',[]) if not any(contains(s,x) for x in g)]
    bad=[w for w in case.get('avoid',[]) if contains(s,w)]
    return dict(ok=not (missing or bad),missing=missing,bad=bad)
def validate(cases):
    if not cases or len({c['id'] for c in cases})!=len(cases):raise ValueError('用例为空或编号重复')
    if any(not c['prompt'].strip() for c in cases):raise ValueError('题干缺失')
def selection(questions,answers):
    validate(questions)
    if len(questions)!=len(answers) or not all(isinstance(x,str) and x.strip() for x in answers):raise ValueError('请逐项提供一个技能名或 -')
    tp=tn=fp=fn=0; cases=[]
    for item,y in zip(questions,answers):
        if not item['want'] or ('-' in item['want'] and item['want']!=['-']):raise ValueError('题目标签错误')
        ok=y in item['want']
        if y!='-':
            if ok:tp+=1
            else:fp+=1
        elif ok:tn+=1
        if '-' not in item['want'] and not ok:fn+=1
        cases.append(dict(**item,answer=y,ok=ok))
    return dict(hit=tp+tn,n=len(cases),tp=tp,tn=tn,fp=fp,fn=fn,
        precision=tp/(tp+fp) if tp+fp else None,recall=tp/(tp+fn) if tp+fn else None,cases=cases)
def paired(suite,run):
    tasks=suite['cases'];validate(tasks)
    if run.get('suiteHash') and run['suiteHash']!=digest(suite):raise ValueError('题库摘要不一致，禁止混用')
    for k in ('A','B'):
        if len(run[k])!=len(tasks):raise ValueError('缺少成对输出')
    result={k:0 for k in ('rawA','rawB','A','B','better','worse','tied')}
    result.update(title=suite['title'],skill=suite['skill'],n=len(tasks),source=run.get('source','手工导入'),date=run.get('date',''),cases=[],suiteHash=digest(suite))
    for i,c in enumerate(tasks):
        if not c.get('must') and not c.get('avoid'):raise ValueError('未设判据')
        review=run.get('review',{}).get(c['id'],{})
        row=dict(id=c['id'],prompt=c['prompt'],note=review.get('note',''),must=c.get('must',[]),avoid=c.get('avoid',[]))
        flags=[]
        for k in ('A','B'):
            answer=run[k][i]
            score=grade(answer,c);ok=score['ok']
            if k in review:
                if type(review[k])!=bool or not row['note'].strip() or not answer.strip():raise ValueError('复核需要答案、布尔结论与复核理由')
                ok=review[k]
            flags.append(ok)
            row[k]=dict(text=answer,**score,final=ok)
            result['raw'+k]+=score['ok'];result[k]+=ok
        result['cases'].append(row)
        result['tied' if flags[0]==flags[1] else 'better' if flags[1] else 'worse']+=1
    result['delta']=round(100*(result['B']-result['A'])/result['n'],2)
    result['cost']={}
    for metric in ['ms','tokens','corrections']:
        v=run.get(metric)
        if v is not None:
            if any(len(v[k])!=len(tasks) or any(type(x)!=int or x<0 for x in v[k]) for k in 'AB'):raise ValueError('耗时 / Token / 返工次数应逐题为非负整数')
            result['cost'][metric]={k:statistics.median(v[k]) for k in 'AB'}
    return result
