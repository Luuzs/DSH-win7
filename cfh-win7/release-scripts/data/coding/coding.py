"""Offline CFH coding component server. Tool calls accept only catalog identifiers."""
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time
import zipfile
import uuid
from contextlib import contextmanager
from pathlib import Path

HERE = Path(__file__).resolve().parent
DATA = Path(os.environ.get("CFH_PORTABLE_DATA") or Path(os.environ["LOCALAPPDATA"]) / "CFH-Portable")
CATALOG = json.loads((HERE / "coding-catalog.json").read_bytes())
NODE = Path(sys.executable).resolve().parent.parent / "node/bin/node.exe"

@contextmanager
def staging_directory(parent):
    # Keep the employee directory's inheritable access rules when renaming
    # a completed runtime. mkdtemp's Windows OWNER RIGHTS ACL survives rename.
    stage=parent/("stage-"+uuid.uuid4().hex)
    stage.mkdir()
    try:
        yield stage
    finally:
        shutil.rmtree(stage)

def write_changed(path, content):
    if path.exists() and path.read_bytes()==content:return
    path.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.NamedTemporaryFile("wb",dir=path.parent,delete=False) as f:
        f.write(content)
    os.replace(f.name,path)

def configure_npm(python):
    bin_dir=Path(python).resolve().parent.parent/"node/bin"
    if not (bin_dir/"node.exe").is_file():return
    wrapper=bin_dir/"npm.cmd"
    header=b"@rem CFH portable npm entry"
    if wrapper.exists() and not wrapper.read_bytes().startswith(header):return
    scripts=DATA/"bin"
    write_changed(scripts/"npm-tool.json",json.dumps(str(HERE)).encode("utf8"))
    write_changed(scripts/"npm-entry.py",(HERE/"npm-entry.py").read_bytes())
    content=header+b'\r\n@"%~dp0..\\..\\python\\python.exe" "%LOCALAPPDATA%\\CFH-Portable\\bin\\npm-entry.py" %*\r\n@exit /b %errorlevel%\r\n'
    write_changed(wrapper,content)

def register(home, python):
    install_office_fix(python)
    profile = Path(home) / "cordis.patch.yml"
    rows = json.loads(profile.read_text("utf-8-sig"))
    entries={e.get("config",{}).get("serverName"):e for row in rows for e in row.get("insert",[])}
    changed=False
    for name,script in (("coding","coding.py"),("dependencies","recovery.py")):
        config=dict(serverName=name,transport="stdio",command=str(python),args=[str(HERE/script),"serve"],toolCallTimeoutMs=1200000)
        entry=entries.get(name)
        if entry is None:
            rows.append({"insert":[{"name":"@deepseek-ai/dsh-mcp-client","config":config}]})
            changed=True
        elif entry["config"]!=config:
            entry["config"]=config
            changed=True
    guide_file=Path(home)/"AGENTS.md"
    previous=guide_file.read_text("utf-8-sig") if guide_file.exists() else "默认使用简体中文回复用户。\n"
    instruction=(HERE/"dependency-policy.txt").read_text("utf8").strip()
    if instruction not in previous:
        with tempfile.NamedTemporaryFile("w",encoding="utf8",dir=guide_file.parent,delete=False) as f:
            f.write(previous.rstrip()+"\n\n"+instruction+"\n")
        os.replace(f.name,guide_file)
    configure_npm(python)
    if not changed:return
    with tempfile.NamedTemporaryFile("w",encoding="utf8",dir=profile.parent,delete=False) as f:
        json.dump(rows,f,ensure_ascii=False,indent=2)
    os.replace(f.name,profile)

def file_for(row):
    included=HERE/"data"/row["file"]
    if included.is_file() and included.stat().st_size==row["bytes"]:
        with included.open("rb") as f:
            if hashlib.file_digest(f,"sha256").hexdigest()==row["sha256"]:return included
    p=run_reader(["fetch",row["file"]])
    path = Path(p.stdout.decode("utf8").strip())
    with path.open("rb") as f:
        if path.stat().st_size!=row["bytes"] or hashlib.file_digest(f,"sha256").hexdigest()!=row["sha256"]:
            raise ValueError("包与本站锁定清单不符")
    return path

def run_reader(args, payload=None):
    for attempt in range(3):
        p=subprocess.run([str(HERE/"data/DSH-Gitea.exe"),*args],input=payload,capture_output=True,
                         timeout=1200,creationflags=subprocess.CREATE_NO_WINDOW)
        if p.returncode==0:return p
        message=p.stderr.decode("utf8","replace")[-1200:]
        transient=any(term in message.lower() for term in ("i/o timeout","connection reset","unexpected eof","http 502","http 503","http 504","forcibly closed","连接超时"))
        if not transient or attempt==2:raise RuntimeError(message or "本站下载失败，请检查个人站点配置。")
        time.sleep(1<<attempt)

def unpack(path, folder):
    folder.mkdir(parents=True,exist_ok=True)
    if path.suffix.lower() in {".jar",".pom",".vsix"}:
        shutil.copyfile(path,folder/path.name)
        return
    # Archives come from the pinned local catalog. Also reject paths outside this extraction.
    if path.suffix==".tgz":
        with tarfile.open(path) as t:
            t.extractall(folder,filter="data")
    else:
        with zipfile.ZipFile(path) as z:
            for member in z.namelist():
                if not (folder/member).resolve().is_relative_to(folder.resolve()):
                    raise ValueError("压缩包路径无效")
            z.extractall(folder)

def prepare(key):
    spec=CATALOG[key]
    rows=spec["assets"]
    fingerprint=hashlib.sha256(b"inherited-directory-v1\0"+json.dumps(rows,sort_keys=True).encode()).hexdigest()[:16]
    base=DATA/"coding-tools"
    if os.name=="nt":
        absolute=str(base.absolute())
        if absolute.startswith("\\\\"):
            base=Path("\\\\?\\UNC\\"+absolute[2:])
        else:
            base=Path("\\\\?\\"+absolute)
    base.mkdir(parents=True,exist_ok=True)
    dest=base/(key+"-"+fingerprint)
    if not (dest/".ready").is_file():
        with staging_directory(base) as tmp:
            stage=tmp/"kit"
            for row in rows:
                unpack(file_for(row),stage/row["folder"])
            if key=="delphi-xe7":
                for p in (stage/"sources").glob("*.zip"):
                    unpack(p,stage/"source"/p.stem.split("-")[0])
            if key=="legacy-sass":
                p=next(stage.glob("node-v12*.zip"));unpack(p,stage)
            if key in ("vue2","vue3"):
                # Failing to unpack npm or its offline cache must never mark the kit ready.
                for p in (stage/"cache/_cacache",stage/"package-lock.json",stage/"npm/package/bin/npm-cli.js"):
                    if not p.exists():raise ValueError("缺少 Vue 离线构建工具 "+p.name)
            (stage/".ready").write_text(fingerprint,"ascii")
            try:stage.rename(dest)
            except OSError:
                if not (dest/".ready").is_file():raise
    # Tools such as npm and cmd expect conventional working paths.
    dest=DATA/"coding-tools"/dest.name
    result=dict(component=key,directory=str(dest),usage=spec["usage"])
    for name, pattern in spec.get("paths",{}).items():
        path=next(dest.glob(pattern),None)
        if path is None:
            raise ValueError("组件缺少预期文件 "+pattern)
        result[name]=str(path)
    if key in ("vue2","vue3"):
        npm=[str(NODE),str(dest/"npm/package/bin/npm-cli.js")]
        result.update(node=str(NODE),reference=str(dest),cache=str(dest/"cache"),
                      install_argv=npm+["ci","--offline","--cache",str(dest/"cache"),"--ignore-scripts","--no-audit","--no-fund"],
                      build_argv=npm+["--offline","run","build"])
    return result

guide="使用项目已有的开发环境执行员工交代的任务。需要新建工程或确实缺团队配套工具时，按实际版本使用 prepare_coding_environment。已有工程先运行原项目脚本；npm 锁定依赖缺失时使用按需补件入口，其他缺件可查询当前站点。补齐后继续原任务并检查实际产物。"
tools=[{"name":"list_coding_components","description":"查看本站已配套的 AI 编程组件、版本用途和可选标识。","inputSchema":{"type":"object","properties":{},"additionalProperties":False}},
       {"name":"prepare_coding_environment","description":guide,"inputSchema":{"type":"object","properties":{"component":{"type":"string","enum":list(CATALOG)}},"required":["component"],"additionalProperties":False}}]
def coding_call(name,args):
    if name=="list_coding_components":return {k:v["usage"] for k,v in CATALOG.items()}
    if name=="prepare_coding_environment":return prepare(args["component"])
    raise ValueError("未知编程工具")

def serve(toolset=tools, dispatch=coding_call, instructions=guide):
    for raw in sys.stdin.buffer:
        try:
            msg=json.loads(raw)
            if "id" not in msg:continue
            reply={"jsonrpc":"2.0","id":msg["id"]}
            method=msg.get("method")
            if method=="initialize":result={"protocolVersion":msg.get("params",{}).get("protocolVersion","2025-06-18"),"capabilities":{"tools":{}},"serverInfo":{"name":"cfh-coding","version":"1.0"},"instructions":instructions}
            elif method=="ping":result={}
            elif method=="tools/list":result={"tools":toolset}
            elif method=="tools/call":
                try:
                    params=msg["params"]
                    value=dispatch(params["name"],params.get("arguments",{}))
                    result={"content":[{"type":"text","text":json.dumps(value,ensure_ascii=False)}],"isError":False}
                except Exception as e:result={"content":[{"type":"text","text":str(e)}],"isError":True}
            else:raise KeyError(method)
            reply["result"]=result
        except KeyError:reply["error"]={"code":-32601,"message":"Unknown method"}
        print(json.dumps(reply),flush=True)

def install_office_fix(python):
    packages=Path(python).resolve().parent/"Lib/site-packages"
    if not packages.is_dir():
        raise ValueError("缺少 CFH 随包 Python 库目录")
    write_changed(packages/"cfh_office_author.py",(HERE/"cfh_office_author.py").read_bytes())
    write_changed(packages/"cfh_office_author.pth",b"import cfh_office_author; cfh_office_author.enable()\n")

if __name__=="__main__":
    if sys.argv[1]=="office-fix":
        install_office_fix(sys.executable)
        sys.exit(0)
    if sys.argv[1]=="serve":serve()
    elif sys.argv[1]=="setup":register(DATA/"profile",sys.executable)
