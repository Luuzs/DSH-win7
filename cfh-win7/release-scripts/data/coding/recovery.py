"""CFH tools for resolving missing dependencies using the current employee site."""
import json
import os
import re
import subprocess
import sys
from pathlib import Path
from urllib.parse import urlsplit

import coding

HERE = Path(__file__).resolve().parent
POLICY = (HERE/"dependency-policy.txt").read_text("utf8").strip()

def registry(action, **data):
    result = coding.run_reader(["registry"],json.dumps(dict(action=action,**data)).encode())
    return json.loads(result.stdout)

def npm_runtime():
    npm = coding.CATALOG["vue3"]["assets"][1]
    base = coding.DATA/"npm-runtime"
    base.mkdir(parents=True,exist_ok=True)
    dest = base/("v2-"+npm["sha256"][:12])
    cli = dest/"package/bin/npm-cli.js"
    if not cli.is_file():
        with coding.staging_directory(base) as temp:
            staged=temp/"dist"
            coding.unpack(coding.file_for(npm),staged)
            if not (staged/"package/bin/npm-cli.js").is_file():raise ValueError("npm 工具包不完整")
            try: staged.rename(dest)
            except OSError:
                if not cli.is_file():raise
    return cli

def supports(values, platform):
    positives=[v for v in values if not v.startswith("!")]
    return "!"+platform not in values and (not positives or platform in positives or "any" in positives)

def restore_npm_project(project):
    directory=Path(project)
    if not directory.is_absolute() or str(directory).startswith(("//","\\\\")):
        raise ValueError("请传当前本机项目的绝对目录")
    paths=(directory/"npm-shrinkwrap.json",directory/"package-lock.json")
    lockfile=next((p for p in paths if p.is_file()),None)
    if not lockfile:raise ValueError("此项目没有 npm 锁文件，请按原项目的包管理器和版本解决依赖")
    if lockfile.stat().st_size>64*1024*1024:raise ValueError("锁文件超过 64 MiB")
    lock=json.loads(lockfile.read_text("utf-8-sig"))
    if lock.get("lockfileVersion") not in (2,3) or not isinstance(lock.get("packages"),dict):
        raise ValueError("此入口支持 npm lockfile v2/v3，请保留工程原始锁文件")
    entries={}
    for location, info in lock["packages"].items():
        if "node_modules/" not in location or info.get("link") or info.get("inBundle"):continue
        if not supports(info.get("os",[]),"win32") or not supports(info.get("cpu",[]),"x64"):continue
        name=info.get("name") or location.rsplit("node_modules/",1)[1]
        resolved=info.get("resolved","")
        parsed=urlsplit(resolved)
        integrity=info.get("integrity","")
        if parsed.scheme not in ("http","https") or not parsed.hostname or parsed.username or parsed.password or not re.search(r"(?:^| )sha(?:1|256|384|512)-[A-Za-z0-9+/=]+",integrity):
            raise ValueError("无法按锁文件核对来源或完整性："+name+"，请保留原项目来源")
        entry=dict(name=name,version=info["version"],resolved=resolved,integrity=integrity)
        if resolved in entries and entries[resolved]!=entry:raise ValueError("同一下载项的锁文件声明冲突："+name)
        entries[resolved]=entry
    records=list(entries.values())
    cli=npm_runtime()
    cache=coding.DATA/"npm-project-cache"
    def cache_op(op,items):
        cmd=[coding.NODE,HERE/"npm-cache.cjs",op,cli.parent.parent,cache]
        p=subprocess.run(cmd,input=json.dumps(items).encode(),capture_output=True,timeout=300,creationflags=subprocess.CREATE_NO_WINDOW)
        if p.returncode:raise ValueError(p.stderr.decode("utf8","replace")[-1000:])
        return json.loads(p.stdout)
    missing=[records[i] for i in cache_op("check",records)]
    for offset in range(0,len(missing),40):
        batch=missing[offset:offset+40]
        files=registry("batch",items=[dict(kind="npm",name=r["name"],version=r["version"]) for r in batch])
        cache_op("fill",[dict(r,file=f["path"]) for r,f in zip(batch,files,strict=True)])
    args=[str(coding.NODE),str(cli)]
    return dict(locked=len(records),restored=len(missing),cache=str(cache),project=str(directory),
        install_argv=args+["ci","--offline","--cache",str(cache),"--ignore-scripts","--no-audit","--no-fund","--update-notifier=false"],
        next_step="在原项目执行 install_argv，再重试原任务的构建或测试并核对产物。需要生命周期脚本时按项目要求在普通工作区权限内执行。")

def definition(name,description,fields,required):
    return dict(name=name,description=description,inputSchema=dict(type="object",properties=fields,required=required,additionalProperties=False))

def npm_command(args):
    directory=Path.cwd()
    command=args[0] if args else ""
    has_lock=any((directory/name).is_file() for name in ("npm-shrinkwrap.json","package-lock.json"))
    installing=command in ("ci","clean-install") or args in (["install"],["i"])
    running=command in ("run","run-script","test","start","build")
    modules=directory/"node_modules"
    need_install=running and (not modules.exists() or (modules.is_dir() and not any(modules.iterdir())))
    # The workspace's own lifecycle runs once, with the caller's ordinary permissions.
    env=dict(os.environ,NPM_CONFIG_OFFLINE="true",NPM_CONFIG_UPDATE_NOTIFIER="false")
    if has_lock and (installing or need_install):
        restored=restore_npm_project(str(directory))
        env["NPM_CONFIG_CACHE"]=restored["cache"]
        if need_install:
            p=subprocess.run(restored["install_argv"],env=env)
            if p.returncode:return p.returncode
    cli=npm_runtime()
    return subprocess.run([coding.NODE,cli,*args],env=env).returncode
kind=dict(type="string",enum=["npm","pypi","maven","generic"])
text=dict(type="string")
base=dict(kind=kind,name=text)
versioned=dict(base,version=text)
tools=[
    definition("search_registry","任务遇到缺件时实时搜索当前 Gitea 的软件包和版本，直接输入缺少的库名。Maven 使用 groupId:artifactId。",dict(base,page=dict(type="integer",minimum=1)),["kind","name"]),
    definition("list_registry_files","确认项目版本后列出本站该版本的文件、大小及 SHA-256。选择与运行时、位数匹配的文件。",versioned,list(versioned)),
    definition("fetch_registry_dependency","获取本站指定版本的组件并校验。返回缓存文件的绝对路径，使用它完成原任务；只有一个候选文件时可省略 filename。",dict(versioned,filename=text),list(versioned)),
    definition("restore_npm_project","执行页面修改、构建或测试时发现缺库，直接按当前项目自己的 npm 锁文件自动补齐，随后继续执行原任务。",dict(project=text),["project"])]

def call(name,args):
    if name=="restore_npm_project":return restore_npm_project(**args)
    op={"search_registry":"search","list_registry_files":"files","fetch_registry_dependency":"fetch"}[name]
    return registry(op,**args)

if __name__=="__main__":
    coding.serve(tools,call,POLICY)
