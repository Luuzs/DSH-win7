"""Fixed-catalog Gitea wheel restoration for this Windows Python runtime."""
import importlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import zipfile

kit = Path(sys.argv[-1])
catalog = {
    'segno': ('segno','segno-1.6.1-py3-none-any.whl'),
    'png': ('png','pypng-0.20220715.0-py3-none-any.whl'),
    'chardet': ('chardet','chardet-5.2.0-py3-none-any.whl'),
    'pypdf': ('pypdf', 'pypdf-7.1.0-py3-none-any.whl'),
    'openpyxl': ('openpyxl', 'openpyxl-3.1.5-py2.py3-none-any.whl'),
    'et_xmlfile': ('et_xmlfile', 'et_xmlfile-2.0.0-py3-none-any.whl'),
    'docx': ('docx', 'python_docx-1.2.0-py3-none-any.whl'),
    'pptx': ('pptx', 'python_pptx-1.0.2-py3-none-any.whl'),
}

lock=kit/'win-native-lock.json'
if lock.is_file():
    catalog.update({mod:(mod,entry['file']) for mod,entry in json.loads(lock.read_text()).items()})
dependencies={'bs4':['soupsieve','typing_extensions'],'markdown_it':['mdurl'],'mammoth':['cobble'],
    'pandas':['numpy','dateutil','pytz','tzdata'],'dateutil':['six'],'openpyxl':['et_xmlfile'],
    'docx':['lxml','typing_extensions'],'pptx':['lxml','PIL','xlsxwriter','typing_extensions']}

def configure():
    profile = Path(os.environ['DSH_HOME'])/'cordis.patch.yml'
    desktop_patch = profile.parent/'profiles/desktop/cordis.patch.yml'
    desktop_patch.parent.mkdir(parents=True, exist_ok=True)
    if not desktop_patch.exists():
        desktop_patch.write_text('- id: locale\n  config:\n    preference: zh\n', encoding='utf-8')
    instructions = profile.parent/'AGENTS.md'
    if not instructions.exists():
        instructions.write_text('默认使用简体中文回复用户，包括进度、提问、错误说明和验证结果。用户要求其他语言时遵从其要求。命令、路径和原始错误信息保留原文。\n', encoding='utf-8')
    rows=json.loads(profile.read_text(encoding='utf-8-sig'))
    extra={'name':'@deepseek-ai/dsh-mcp-client','config':{'serverName':'gitea-components','transport':'stdio',
        'command':sys.executable,'args':[str(kit/'extras.py'),'serve',str(kit)],'toolCallTimeoutMs':300000}}
    original=json.dumps(rows,sort_keys=True)
    url=os.environ['CFH_MODEL_URL']
    model=os.environ['CFH_MODEL_ID']
    for row in rows:
        cfg=row.get('config',{})
        if row.get('id')=='llm-pi-ai':
            provider=cfg['providers']['intranet-openai']
            provider['baseURL']=url
            from xml.etree import ElementTree
            site = ElementTree.parse(os.environ['CFH_PORTABLE_SITE']).getroot()
            window = int(site.findtext('ContextWindow') or '150000')
            if not 2048 <= window <= 2147483647:
                raise ValueError('无效的模型上下文窗口')
            provider['models'][0].update(contextWindow=window, maxTokens=min(4096, window // 8))
            usage = site.findtext('StreamUsage')
            if usage in ('true', 'false'):
                provider.setdefault('compat', {})['supportsUsageInStreaming'] = usage == 'true'

            provider['models'][0].update(id=model,name=model)
        if row.get('id')=='agent-default-model' and cfg.get('provider')=='intranet-openai':
            cfg['model']=model
        for node in row.get('insert',[]):
            tool=node.get('config',{})
            if tool.get('serverName')=='gitea-components':
                tool['toolCallTimeoutMs']=1200000
    extra['config']['toolCallTimeoutMs']=1200000
    if not any(node.get('config',{}).get('serverName')=='gitea-components' for row in rows for node in row.get('insert',[])):
        rows.append({'insert':[extra]})
    if json.dumps(rows,sort_keys=True)!=original:
        with tempfile.NamedTemporaryFile('w',encoding='utf8',dir=profile.parent,delete=False) as f:
            json.dump(rows,f,ensure_ascii=False,indent=2)
        os.replace(f.name, profile)

def ensure(name, visited=None):
    if name not in catalog:raise ValueError('请选择已登记的组件')
    root=visited is None
    if root:visited=set()
    if name in visited:return
    visited.add(name)
    module, wheel=catalog[name]
    required=['bs4'] if name=='soupsieve' else dependencies.get(name,[])
    for dep in required:
        if dep in catalog:ensure(dep,visited)
    try:importlib.import_module(module);return '已就绪 '+name
    except ImportError:pass
    p=subprocess.run([str(kit/'DSH-Gitea.exe'),'fetch',wheel],stdout=subprocess.PIPE,timeout=280)
    if p.returncode:raise RuntimeError('Gitea 下载失败，请检查内网连接及只读账号。')
    path=Path(p.stdout.decode('utf-8').strip())
    import site
    target=Path(site.getusersitepackages())
    # Real files are required by the default Word and PowerPoint templates.
    target.mkdir(parents=True,exist_ok=True)
    with zipfile.ZipFile(path) as archive:
        if not any(n==module+'.py' or n.startswith(module+'/') for n in archive.namelist()):raise ValueError('无效组件')
        import hashlib
        directory=target/('dsh-'+hashlib.sha256(wheel.encode()).hexdigest()[:12])
        if not directory.exists():
            import shutil
            staging=Path(tempfile.mkdtemp(dir=target))
            try:
                for entry in archive.infolist():
                    dest=(staging/entry.filename).resolve()
                    if staging.resolve() not in dest.parents:raise ValueError('无效组件路径')
                archive.extractall(staging)
                try:staging.rename(directory)
                except OSError:
                    if not directory.is_dir():raise
            finally:
                if staging.exists():shutil.rmtree(staging)
    pointer=target/('dsh-gitea-'+name+'.pth')
    with tempfile.NamedTemporaryFile('w',dir=target,encoding='mbcs',delete=False) as out:
        out.write(directory.name+'\n')
    os.replace(out.name,pointer)
    site.addsitedir(str(target))
    importlib.invalidate_caches()
    if root:subprocess.run([sys.executable,'-c','import '+module],check=True)
    return '已补齐 '+name

def serve():
    import nexus_tools
    for raw in sys.stdin:
        event=json.loads(raw)
        if 'id' not in event:continue
        reply={'jsonrpc':'2.0','id':event['id']}
        method=event.get('method')
        if method=='initialize':reply['result']={'protocolVersion':'2025-06-18','capabilities':{'tools':{}},'serverInfo':{'name':'gitea-components','version':'1'}}
        elif method=='tools/list':reply['result']={'tools':[{'name':'ensure_python_component','description':'Restore a supported missing offline document Python module from the private Gitea before retrying the document task.','inputSchema':{'type':'object','properties':{'module':{'type':'string','enum':list(catalog)}},'required':['module'],'additionalProperties':False}},
            {'name':'install_jdk','description':'用户请求下载、检查或安装 Java/JDK 时直接调用此工具。Install the approved Windows 7 x64 Java development kit from the internal Gitea catalog or verified offline cache. No external internet or administrator needed. Returns JAVA_HOME and tested Java compiler version.','inputSchema':{'type':'object','properties':{},'additionalProperties':False}}]}
        elif method=='tools/call' and event['params']['name'] in ('install_jdk','install_nodejs','install_maven','install_ant'):
            try:
                from jdk import install
                tool=event['params']['name']
                msg=install(kit,node=tool=='install_nodejs',build_tool={'install_maven':'maven','install_ant':'ant'}.get(tool));failed=False
            except Exception as e:msg=str(e);failed=True
            reply['result']={'content':[{'type':'text','text':msg}],'isError':failed}
        elif method=='tools/call' and event['params']['name']=='recognize_image_text':
            try:
                from ocr import recognize
                msg=recognize(kit,event['params']['arguments']['attachment']);failed=False
            except Exception as e:msg=str(e);failed=True
            reply['result']={'content':[{'type':'text','text':msg}],'isError':failed}
        elif method=='tools/call' and event['params']['name']=='ensure_python_component':
            try: msg=ensure(event['params']['arguments']['module']);failed=False
            except Exception as e:msg=str(e);failed=True
            reply['result']={'content':[{'type':'text','text':msg}],'isError':failed}
        elif method=='tools/call' and event['params']['name'] in {t['name'] for t in nexus_tools.TOOLS}:
            try:msg=nexus_tools.invoke(kit,event['params']['name'],event['params'].get('arguments',{}));failed=False
            except Exception as e:msg=str(e);failed=True
            reply['result']={'content':[{'type':'text','text':msg}],'isError':failed}
        elif method=='ping':reply['result']={}
        else:reply['error']={'code':-32601,'message':'Unknown method'}
        if method=='tools/list':
            items=reply['result']['tools']
            if sys.argv[1]=='java-only':items[:]=[t for t in items if t['name']=='install_jdk']
            items.extend(nexus_tools.TOOLS)
            items.append({'name':'recognize_image_text','description':'用户请求识别图片中的文字、提取文字或 OCR 时直接调用。传入本条消息图片描述里的 sha256 附件 ID 或本地附件路径。优先使用随安装包交付的本地组件，返回本机简体中文及英文识别原文。无需用户提供路径。','inputSchema':{'type':'object','properties':{'attachment':{'type':'string','description':'当前图片的 sha256:... 附件 ID 或 DSH 附件路径'}},'required':['attachment'],'additionalProperties':False}})
            items.append({'name':'install_nodejs','description':'安装或检查适用于 Win7 的 Node.js 和 npm。Use the internal Gitea catalog, run a JS program and verify npm, then report the returned result.','inputSchema':{'type':'object','properties':{},'additionalProperties':False}})
            for tool in ('ant','maven'):
                items.append({'name':'install_'+tool,'description':f'从内网 Gitea 安装或检查 Apache {tool}，自动准备 JDK 8 并运行版本验证。','inputSchema':{'type':'object','properties':{},'additionalProperties':False}})
        print(json.dumps(reply),flush=True)

if __name__=='__main__':
    if sys.argv[1]=='configure':configure()
    elif sys.argv[1] in ('serve','java-only'):serve()
