"""Validate an exact staged Git tree. Does not read the working copy for file contents."""
import argparse
import json
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ALLOWED = frozenset("""
.gitignore .gitattributes AGENTS.md CHANGELOG.md README.md CONTRIBUTING.md SECURITY.md
.github/pull_request_template.md .github/ISSUE_TEMPLATE/bug_report.md .github/ISSUE_TEMPLATE/feature_request.md
inventory.py policy.py assess.py experiments.py probes.py lab.py dashboard.html sources.json
tests/test_core.py tests/test_lab.py tests/test_probes.py tests/test_portable.py
examples/answers.json examples/candidates.json examples/menu.json examples/picks.json examples/suite.json
tools/check_repo.py docs/agent-workflow.md docs/preview.png
""".split())
IGNORED = ['local/host.json','local/settings.json','local/state/latest.json','work/probe.txt',
           'outputs/demo.html','outputs/SkillLab.html','state/reviews.json','data/host.json',
           'experiments/new/answers.json','.env','cases/sample.json','private/notes.md','backup.zip']
RULES = {
    "local path": r'(?i)(?:[a-z]:[\\/]+(?:users|documents and settings|workbuddy|codex)[\\/]|/(?:users|home)/[\w.-]+/)',
    "key material": r'-----BEGIN (?:[A-Z0-9]+ )?PRIVATE KEY-----|(?:github_pat_|gh[pousr]_|sk-)[a-zA-Z0-9_-]{16,}',
    "credential URL": r'(?i)https?://[^/\s:@]+:[^/\s@]+@',
    "embedded secret": r'(?i)(?:token|api[_-]?key|secret|password)\s*[:=]\s*["\x27]?[a-z0-9_\-]{20,}',
    "private network": r'(?<!\d)(?:192\.168|10\.\d{1,3}|172\.(?:1[6-9]|2\d|3[01]))\.\d{1,3}\.\d{1,3}(?!\d)'
}

def git(*args):
    return subprocess.check_output(["git",*args],cwd=ROOT,stderr=subprocess.DEVNULL)

def check_file(name,mode,data):
    if name not in ALLOWED or mode!='100644':
        return ['unexpected path, link or mode']
    if len(data)>650_000:return ['too large']
    if name=='docs/preview.png':
        return [] if data.startswith(bytes.fromhex("89504e470d0a1a0a")) and data.endswith(bytes.fromhex("49454e44ae426082")) else ['invalid preview']
    try:
        text=data.decode('utf8')
        if name.endswith('.json'):json.loads(text)
        if name.endswith('.py'):compile(text,name,'exec')
    except (ValueError,SyntaxError,UnicodeError):return ['invalid source']
    errors=[k for k,v in RULES.items() if re.search(v,text)]
    if '\0' in text:errors.append('binary')
    return errors

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--head',action='store_true',help='check HEAD instead of index')
    head=parser.parse_args().head
    tree='HEAD' if head else git('write-tree').decode().strip()
    errors=[];seen=set()
    for line in git('ls-tree','-rz',tree).split(b'\0'):
        if not line:continue
        meta,raw=line.split(b'\t',1)
        name=raw.decode('utf8')
        mode,kind,oid=meta.decode().split()
        if kind!='blob' or name not in ALLOWED:
            errors.append('file outside release set');continue
        seen.add(name)
        problems=check_file(name,mode,git('cat-file','blob',oid))
        errors.extend(name+' / '+x for x in problems)
    if seen!=ALLOWED:errors.append('incomplete tree: '+', '.join(sorted(ALLOWED-seen)))
    for test in IGNORED:
        result=subprocess.run(['git','check-ignore','--no-index','-q','--',test],cwd=ROOT)
        if result.returncode!=0:errors.append('missing ignore rule: '+test)
    if errors:raise SystemExit('\n'.join(errors))
    print('PASS',len(seen),'files',git('rev-parse',tree+'^{tree}').decode().strip())
if __name__=='__main__':main()
