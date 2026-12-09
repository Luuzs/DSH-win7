import json
import os
from pathlib import Path
import sys
import tempfile
from urllib.parse import urlsplit, urlunsplit

home = Path(os.environ["DSH_HOME"])
kit = Path(os.environ["CFH_PORTABLE_KIT"])
office = Path(os.environ["CFH_OFFICE"])
home.mkdir(parents=True, exist_ok=True)
office.mkdir(parents=True, exist_ok=True)
profile = home / "cordis.patch.yml"
if profile.exists():
    rows = json.loads(profile.read_text(encoding="utf-8-sig"))
else:
    rows = json.loads((kit / "defaults.json").read_text(encoding="utf-8-sig"))
for row in rows:
    if row.get("id") == "llm-pi-ai":
        for provider in row.get("config", {}).get("providers", {}).values():
            value = provider.get("baseURL") if isinstance(provider, dict) else None
            if not isinstance(value, str):
                continue
            host_map = {"192.0.2."+str(last): dest for last, dest in ((162,"192.0.2.10"), (164,"192.0.2.20"), (167,"192.0.2.20"))}
            address = urlsplit(value)
            if address.scheme in ("http","https") and address.hostname in host_map and address.username is None:
                target = host_map[address.hostname]
                if address.port is not None:
                    target += ":" + str(address.port)
                provider["baseURL"] = urlunsplit(("http", target, address.path, address.query, address.fragment))
    for node in row.get("insert", []):
        config = node.get("config", {})
        if config.get("serverName") == "office":
            config.update(command=sys.executable,args=[str(kit / "office-tool.py"), str(office)])
            config.pop("env",None)
        elif config.get("serverName") == "gitea-components":
            config.update(command=sys.executable,args=[str(kit / "extras.py"),"serve",str(kit)])
with tempfile.NamedTemporaryFile("w", encoding="utf-8",dir=home,delete=False) as f:
    json.dump(rows,f,ensure_ascii=False,indent=2)
os.replace(f.name,profile)
guide=office/"AGENTS.md"
if not guide.exists():
    guide.write_text("默认使用中文。生成办公文件请调用 office 的 create_documents；JDK、Node、OCR、Nexus 使用配置的组件工具。\n",encoding="utf-8")

import sys as _sys
_sys.path.insert(0,str(kit / "office-plus"))
from office_plus import register as _register_office_plus
_register_office_plus(home, _sys.executable)

import runpy
runpy.run_path(str(kit/'coding'/'coding.py'))['register'](home, sys.executable)
