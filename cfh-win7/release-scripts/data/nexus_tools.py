"""DSH MCP interface to the machine-configured Nexus reader."""
import json
import subprocess


def tool(name, description, fields, required=()):
    return {"name": name, "description": description, "inputSchema": {
        "type": "object", "properties": {
            key: {"type": "string", "description": value} for key, value in fields.items()
        }, "required": list(required), "additionalProperties": False}}


TOOLS = [
    tool("nexus_list", "列出本机已设置的 Nexus 组件仓库入口。", {}),
    tool("nexus_settings", "用户明确要求添加、修改或删除 Nexus 地址时，打开中文站点设置窗口，由用户在窗口提交。", {}),
    tool("nexus_search", "从所有已配置的内网 Nexus 3 搜索组件或依赖。按用户要求选择版本和兼容架构。翻页时使用返回的 site 和 next。", {
        "query": "组件名称或关键词", "site": "可选，搜索结果中返回的完整站点", "token": "可选，该站点上页返回的 next"
    }, ("query",)),
    tool("nexus_download", "从搜索结果所属的内网 Nexus 下载指定依赖，校验后返回本机文件路径。需要下载时直接调用。", {
        "site": "搜索结果的 site", "id": "选定资产的 id"
    }, ("site", "id")),
]


def invoke(kit, name, arguments):
    payload = dict(arguments, action=name.removeprefix("nexus_"))
    p = subprocess.run([str(kit / "DSH-Gitea.exe"), "nexus"], input=json.dumps(payload).encode(),
                       stdout=subprocess.PIPE, stderr=subprocess.PIPE, creationflags=subprocess.CREATE_NO_WINDOW)
    if p.returncode:
        raise RuntimeError(p.stderr.decode("utf-8", errors="replace").strip() or "仓库操作失败")
    return p.stdout.decode("utf-8").strip() or "站点设置窗口已关闭"
