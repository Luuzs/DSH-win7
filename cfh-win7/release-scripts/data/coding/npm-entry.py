"""Entry point used exclusively by the portable CFH npm command."""
import json
import sys
from pathlib import Path

directory=Path(json.loads(Path(__file__).with_name("npm-tool.json").read_text("utf8")))
sys.path.insert(0,str(directory))
from recovery import npm_command

try:
    sys.exit(npm_command(sys.argv[1:]))
except Exception as error:
    print("CFH 无法完成本次 npm 操作："+str(error),file=sys.stderr)
    sys.exit(1)
