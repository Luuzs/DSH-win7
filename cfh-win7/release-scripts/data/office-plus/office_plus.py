"""Per-user CFH add-on. All network reads use the existing site-scoped reader."""
from pathlib import Path
import hashlib,json,os,re,shutil,subprocess,sys,tempfile,uuid,zipfile
from xml.etree import ElementTree as ET
src=Path(__file__).resolve().parent
data=Path(os.environ.get("LOCALAPPDATA",Path.home()))/"CFH-Portable"
workspace=Path(os.environ.get("CFH_OFFICE",Path.home()/"Documents/CFH-Office"))
def register(home,python):
    profile=Path(home)/"cordis.patch.yml"
    rows=json.loads(profile.read_text(encoding="utf-8-sig"))
    config={"serverName":"office-plus","transport":"stdio","command":str(python),"args":[str(src/"office_plus.py"),"serve"],"toolCallTimeoutMs":1200000}
    existing=next((n for r in rows for n in r.get("insert",[]) if n.get("config",{}).get("serverName")=="office-plus"),None)
    if existing and existing["config"]==config:return
    if existing:existing["config"]=config
    else:rows.append({"insert":[{"name":"@deepseek-ai/dsh-mcp-client","config":config}]})
    with tempfile.NamedTemporaryFile("w",dir=profile.parent,encoding="utf8",delete=False) as f:json.dump(rows,f,ensure_ascii=False,indent=2)
    os.replace(f.name,profile)
def runtime():
    inherited=os.environ.get("CFH_DESKTOP")
    candidates=([Path(inherited)] if inherited else [])+sorted(data.glob("desktop*"),key=lambda p:p.stat().st_mtime,reverse=True)
    for c in candidates:
        if (c/"resources/runtime/primary-runtime/dependencies/python/python.exe").is_file():return c
    raise RuntimeError("请先用当前账号打开一次 CFH 便携版")
def lock():return json.loads((src/"catalog.json").read_text("utf8"))
def ensure(key):
    item=lock()[key];dest=data/"office-components"/item["sha256"]
    if (dest/".ready").is_file():return dest
    name=item["name"]
    command=[str(src/"data/DSH-Gitea.exe"),"fetch",name]
    p=subprocess.run(command,capture_output=True,timeout=600,creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
    if p.returncode:raise RuntimeError(p.stderr.decode("utf8","replace")[-600:] or "本站补件下载失败")
    file=Path(p.stdout.decode("utf8").strip())
    dest.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=dest.parent) as temp,file.open("rb") as stream:
        if hashlib.file_digest(stream,"sha256").hexdigest()!=item["sha256"]:raise ValueError("离线包校验失败")
        stream.seek(0);stage=Path(temp)/"content";stage.mkdir()
        with zipfile.ZipFile(stream) as z:
            for info in z.infolist():
                if not (stage/info.filename).resolve().is_relative_to(stage.resolve()):raise ValueError("包内路径无效")
            z.extractall(stage)
        (stage/".ready").write_text(item["sha256"],"ascii")
        try:stage.rename(dest)
        except FileExistsError:
            if not (dest/".ready").is_file():raise
    return dest
def incoming(value):
    home=Path(os.environ.get("DSH_HOME",data/"profile"))
    key=re.fullmatch(r"(?:sha256:)?([0-9a-f]{64})",value)
    if key:
        h=key[1];return (home/"attachments/v1/objects"/h[:2]/h).resolve(strict=True)
    p=Path(value);p=(p if p.is_absolute() else workspace/p).resolve(strict=True)
    if not any(p.is_relative_to(r.resolve()) for r in (workspace,home/"attachments/v1",data/"office-components")):
        raise ValueError("请附上文件或选用 CFH 工作区内的文件")
    return p
def scan(p):
    kit=ensure("scan");workspace.mkdir(parents=True,exist_ok=True)
    dest=workspace/"OCR结果";dest.mkdir(exist_ok=True)
    env=dict(os.environ);env.pop("JAVA_TOOL_OPTIONS",None)
    proc=subprocess.run([kit/"jre/bin/java.exe","-Dpdfbox.fontcache="+str(dest),"-Xmx768m","-cp",str(kit/"scan.jar")+";"+str(kit/"lib/*"),"ScanOffice","--scan",p,dest],cwd=dest,env=env,capture_output=True,timeout=1170)
    if proc.returncode:raise RuntimeError(proc.stderr.decode("mbcs","replace")[-640:])
    result=Path(proc.stdout.decode("utf8").strip())
    return result,(result/"text.txt").read_text("utf8")
def convert(path):
    fonts=ensure("fonts");desk=runtime();workspace.mkdir(parents=True,exist_ok=True)
    result=Path(tempfile.mkdtemp(prefix="PDF-",dir=workspace))/"preview.pdf"
    node=desk/"resources/runtime/primary-runtime/dependencies/node/bin/node.exe"
    cli=desk/"resources/app.asar.unpacked/dsh/node_modules/@deepseek-ai/libreoffice-kit/lib/cli.js"
    cmd=[node,cli,"convert","--input",path,"--output",result,"--font-directory",fonts,"--font-directory",Path(os.environ["WINDIR"])/"Fonts"]
    env=dict(os.environ,CFH_DESKTOP=str(desk));engine=desk/".pdf-engine"
    if engine.is_file():env["CFH_PDF_ENGINE"]=engine.read_text("utf8").strip()
    p=subprocess.run(cmd,capture_output=True,env=env,timeout=250)
    if p.returncode or not result.is_file():raise RuntimeError("Office 转换失败 "+p.stderr.decode("utf8","replace")[-450:])
    with result.open("rb") as f:
        if f.read(5)!=b"%PDF-":raise ValueError("未生成有效 PDF")
    return result
def selfcheck():
    workspace.mkdir(parents=True,exist_ok=True);lines=[]
    def check(label,op):
        try:res=op();lines.append("通过　"+label+"　"+str(res));return res
        except Exception as e:lines.append("失败　"+label+"　"+str(e));return None
    samples=check("本站样张下载或缓存校验",lambda:ensure("samples"))
    check("便携桌面运行时",runtime)
    if samples:
        def validate():
            folder,text=scan(samples/"mixed.pdf")
            for phrase in ("设备巡检记录","会议材料归档","4826","7351","9147"):
                if phrase not in text:raise ValueError("缺少预期文字 "+phrase)
            return folder
        check("混合扫描 PDF 三页识别",validate)
        check("Word 使用中文字体导出 PDF",lambda:convert(samples/"work-record.docx"))
        lines.append("人工核对　请在 CFH 右侧打开 "+str(samples/"lo-work-record.pdf")+" 并检查分页。")
    target=workspace/("CFH自检-"+uuid.uuid4().hex[:10]+".txt")
    target.write_text("\n".join(lines),encoding="utf-8-sig")
    return str(target)+"\n"+"\n".join(lines)
def serve():
    tools={
        "scan_document":("识别本条消息所附的扫描 PDF、多页 TIFF 或图片，自动从当前 Gitea 补件，生成可搜索 PDF 和中文文本。","file"),
        "office_pdf_with_fonts":("用用户目录中文字体将工作区的 Word、Excel 或 PPT 转成 PDF。","file"),
        "office_samples":("从本站获取中文办公验收样张和任务卡。",None),
        "office_selfcheck":("检查普通员工端的扫描识别、字体和 Office PDF 输出并生成中文报告。",None)}
    for line in sys.stdin:
        msg=json.loads(line)
        if "id" not in msg:continue
        reply={"jsonrpc":"2.0","id":msg["id"]};method=msg.get("method")
        if method=="initialize":reply["result"]={"protocolVersion":msg["params"].get("protocolVersion","2024-11-05"),"capabilities":{"tools":{}},"serverInfo":{"name":"cfh-office-plus","version":"1.0"}}
        elif method=="ping":reply["result"]={}
        elif method=="tools/list":
            reply["result"]={"tools":[{"name":k,"description":v[0],"inputSchema":{"type":"object","properties":({"file":{"type":"string"}} if v[1] else {}),"required":([v[1]] if v[1] else []),"additionalProperties":False}} for k,v in tools.items()]}
        elif method=="tools/call":
            try:
                name=msg["params"]["name"];args=msg["params"].get("arguments",{})
                if name=="scan_document":
                    folder,text=scan(incoming(args["file"]));out=str(folder/"searchable.pdf")+"\n"+str(folder/"text.txt")+"\n"+text[:12000]
                elif name=="office_pdf_with_fonts":out=str(convert(incoming(args["file"])))
                elif name=="office_samples":out=str(ensure("samples"))
                elif name=="office_selfcheck":out=selfcheck()
                else:raise ValueError("未知工具")
                failed=False
            except Exception as e:out=str(e);failed=True
            reply["result"]={"isError":failed,"content":[{"type":"text","text":out}]}
        else:reply["error"]={"code":-32601,"message":"Unknown method"}
        print(json.dumps(reply),flush=True)
if __name__=="__main__":
    if sys.argv[1]=="serve":serve()
    elif sys.argv[1]=="setup":register(data/"profile",sys.executable)
    elif sys.argv[1]=="check":print(selfcheck())
