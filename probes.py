"""Local, offline smoke probes for reviewed skill snapshots. No plugin discovery.

Only fixed examples and pinned copies run. The audit hook is defence in depth,
not a sandbox for arbitrary scripts. Re-review before changing any pin.
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile
import sys
import time

_HOME = Path.home()
_SKILLS = _HOME / ".codex/skills"
_PY = Path(sys.executable)
_HERE = Path(__file__).resolve().parent / "local"
_TIMEOUT = 12
_FILES = {
    "huashu-nuwa": {
        "scripts/srt_to_transcript.py": "",
    },
    "diagram-design": {
        "scripts/verify_geometry.py": "",
        "assets/example-flowchart.html": "",
    },
    "distilly": {
        "tools/skill_writer.py": "",
        "tools/skill_schema.py": "",
        "tools/skill_presets.py": "",
    },
    "cli-anything": {
        "scripts/skill_generator.py": "",
    },
}


class _Skip(Exception):
    """An unmet prerequisite. No external error strings are reported."""


class _Mismatch(Exception):
    """A concrete output assertion failed."""


def _plain(path):
    return not any(p.is_symlink() or getattr(p, "is_junction", lambda: False)()
                   for p in (path, *path.parents))


def _verified(path, expected):
    if not _plain(path) or not path.is_file():
        raise _Skip("核准文件缺失或改为链接，未运行")
    with path.open("rb") as source:
        data = source.read(16 * 1024 * 1024 + 1)
    if hashlib.sha256(data).hexdigest() != expected:
        raise _Skip("文件指纹变化，需重新审查")
    return data


def _preflight():
    if sys.platform!='win32':
        raise _Skip("这组可选脚本仅适配 Windows")
    pinfile=_HERE/'trusted-pins.json'
    if not pinfile.is_file() or not _plain(pinfile):
        raise _Skip("未登记人工审查过的本机指纹，默认不执行外部代码")
    settings=json.loads(pinfile.read_text(encoding='utf-8-sig'))
    dll=_PY.with_name(f'python{sys.version_info.major}{sys.version_info.minor}.dll')
    for path,key in [(_PY,'python'),(dll,'dll')]:
        if not _plain(path) or not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest()!=settings.get(key):
            raise _Skip("本机运行时未通过版本核验")
    keys=settings.get('skills',{})
    if not isinstance(keys,dict) or not all(isinstance(x,dict) for x in keys.values()):
        raise _Skip("本机配置格式错误")
    return keys


# No inherited profile, site packages, project paths, tokens or proxy settings.
# Only the reviewed files are staged. Local siblings are needed by Distilly.
_BOOT = """
import sys, os, runpy
def offline(event, args):
    if event.startswith(('socket.', 'subprocess.', 'os.spawn', 'os.exec',
                         'os.system', 'os.startfile', 'ctypes.')):
        raise PermissionError('offline')
sys.addaudithook(offline)
sys.argv.pop(0)
sys.path.append(os.getcwd())
runpy.run_path(sys.argv[0], run_name='__main__')
"""


def _execute(folder, script, *args, expected=0):
    env = {name: str(folder) for name in (
        "TEMP", "TMP", "HOME", "USERPROFILE", "LOCALAPPDATA", "APPDATA",
        "XDG_CONFIG_HOME", "XDG_CACHE_HOME",
    )}
    if os.name=='nt':
        windows=os.environ['SystemRoot']
        env.update(SystemRoot=windows,WINDIR=windows,PATH=str(Path(windows)/'System32'))
    result = subprocess.run(
        [str(_PY), "-I", "-S", "-B", "-X", "utf8", "-c", _BOOT, script, *args],
        cwd=folder, env=env, stdin=subprocess.DEVNULL, capture_output=True,
        timeout=_TIMEOUT, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    if result.returncode != expected:
        raise _Mismatch(f"退出码 {result.returncode}，预期 {expected}")
    return result.stdout.decode("utf-8", "replace")


def _nuwa(folder):
    (folder / "sample.vtt").write_text(
        "WEBVTT\n\nNOTE fixture\n\n1\n00:00:00.000 --> 00:00:01.000\n"
        "<i>先测量。</i>\n\n2\n00:00:01.000 --> 00:00:02.000\n先测量。\n\n"
        "3\n00:00:02.000 --> 00:00:03.000\n再复核！\n", encoding="utf-8")
    _execute(folder, "srt_to_transcript.py", "sample.vtt", "result.txt")
    if (folder / "result.txt").read_text(encoding="utf-8") != "先测量。\n\n再复核！":
        raise _Mismatch("字幕正文、分段或去重结果不符")
    return "3 段字幕清洗为 2 段正文，内容及分段相符"


def _diagram(folder):
    example = folder / "example-flowchart.html"
    clean = _execute(folder, "verify_geometry.py", example.name)
    if "1 file(s) checked, 0 finding(s)" not in clean:
        raise _Mismatch("未确认原图通过几何检查")
    altered = example.read_text(encoding="utf-8").replace(
        '<rect x="420" y="120"', '<rect x="420" y="65"', 1)
    (folder / "overlap.html").write_text(altered, encoding="utf-8")
    flagged = _execute(folder, "verify_geometry.py", "overlap.html", expected=1)
    if "overlap" not in flagged.replace("overlap.html", "").lower():
        raise _Mismatch("未准确指出刻意制造的节点重叠")
    return "原图无几何告警，移动节点后成功检出重叠"


def _distilly(folder):
    work, voice = "复核样本编号。", "用一句话记录差异。"
    (folder / "job.txt").write_text(work, encoding="utf-8")
    (folder / "style.txt").write_text(voice, encoding="utf-8")
    log = _execute(folder, "skill_writer.py", "--action", "create", "--name", "虚构质检员",
                   "--slug", "sample", "--base-dir", "profiles", "--work", "job.txt",
                   "--persona", "style.txt", "--no-install-claude-skill")
    base = folder / "profiles/sample"
    doc = json.loads((base / "manifest.json").read_text(encoding="utf-8"))
    entries = {"default": "SKILL.md", "work": "work_skill.md", "persona": "persona_skill.md"}
    if ("Host installs: skipped" not in log or doc["display_name"] != "虚构质检员"
            or doc["entrypoints"] != entries or doc["character"] != "colleague"
            or not all((base / f).read_text(encoding="utf-8").strip() for f in entries.values())
            or work not in (base / "work.md").read_text(encoding="utf-8")
            or voice not in (base / "persona.md").read_text(encoding="utf-8")):
        raise _Mismatch("角色清单、资料、入口或免安装标志不符")
    return "虚构角色的两份资料与 3 个入口已回读，未安装到宿主"


def _cli(folder):
    pkg = folder / "fixture/agent-harness/cli_anything/fixture"
    pkg.mkdir(parents=True)
    (pkg / "__init__.py").touch()
    (pkg / "README.md").write_text("# Fixture\n\nInspect a sample.\n", encoding="utf-8")
    (pkg / "fixture_cli.py").write_text(
        'import click\n@click.group()\ndef cli():\n    """Sample CLI."""\n'
        '@cli.command()\ndef inspect():\n    """Check sample size."""\n', encoding="utf-8")
    _execute(folder, "skill_generator.py", "fixture/agent-harness", "-o", "result.md")
    doc = (folder / "result.md").read_text(encoding="utf-8")
    if (doc != (pkg / "skills/SKILL.md").read_text(encoding="utf-8")
            or 'name: "cli-anything-fixture"' not in doc
            or "| `inspect` | Check sample size. |" not in doc):
        raise _Mismatch("命令说明、名称或兼容副本不匹配")
    return "静态提取 1 条命令，技能说明与兼容副本一致"


_CHECKS = {
    "huashu-nuwa": ("清洗虚构 VTT 字幕，去除标签、时间戳及连续重复行", _nuwa),
    "diagram-design": ("对照检查内置流程图和人为重叠的副本", _diagram),
    "distilly": ("离线生成虚构人物档案并检查工作与表达入口", _distilly),
    "cli-anything": ("从自制命令样例生成两份一致的技能说明", _cli),
}


def _one(name, probe):
    try:
        pins=_preflight()
        root = _SKILLS / name
        if not (root / "SKILL.md").is_file() or not _plain(root / "SKILL.md"):
            raise _Skip("技能入口缺失或改为链接")
        files = {Path(p).name: _verified(root / p, (pins or {}).get(name,{}).get(p, ""))
                 for p in _FILES[name]}
        with tempfile.TemporaryDirectory(prefix=".probe-", dir=_HERE) as temp:
            folder = Path(temp)
            for filename, data in files.items():
                (folder / filename).write_bytes(data)
            return "pass", probe(folder)
    except _Skip as exc:
        return "skip", str(exc)
    except _Mismatch as exc:
        return "fail", str(exc)
    except subprocess.TimeoutExpired:
        return "fail", f"单次运行超时（{_TIMEOUT} 秒），已终止"
    except PermissionError:
        return "fail", "访问受限，请检查只读权限和临时目录权限"
    except OSError:
        return "fail", "文件读写、启动或临时目录清理异常"
    except (ValueError, KeyError, TypeError):
        return "fail", "输出格式不符合预期"
    except Exception:
        return "fail", "探针运行异常，需复核本机环境"


def run(selected=None):
    """Run known ids only. None selects all, empty/unknown selections run none."""
    if isinstance(selected, str):
        selected = (selected,)
    wanted = set(_CHECKS) if selected is None else set(selected)
    results = []
    for name, (check, probe) in _CHECKS.items():
        if name not in wanted:
            continue
        start = time.monotonic()
        status, detail = _one(name, probe)
        results.append(dict(id=name, status=status, check=check, detail=detail,
                            ms=int((time.monotonic() - start) * 1000)))
    return results
