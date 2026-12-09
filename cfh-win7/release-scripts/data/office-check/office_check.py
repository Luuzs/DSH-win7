"""First-launch test using the same render API as the CFH right-hand pane."""
import ctypes
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path


def check():
    desktop=Path(os.environ["CFH_DESKTOP"])
    kit=Path(__file__).resolve().parent
    node=desktop/"resources/runtime/primary-runtime/dependencies/node/bin/node.exe"
    # This test process and its children should return loader failures directly.
    ctypes.windll.kernel32.SetErrorMode(3)
    attempts=[]
    mode="unavailable"
    for preference,timeout in [("auto",65),("wasm",100)]:
        with tempfile.TemporaryDirectory(prefix="CFH-office-check-") as tmp:
            output=Path(tmp)/"sample.pdf"
            command=[node,kit/"office-check.mjs",desktop,kit/"sample.docx",output]
            env={**os.environ,"CFH_PDF_ENGINE":preference}
            with subprocess.Popen(command,env=env,stdout=subprocess.PIPE,stderr=subprocess.PIPE,
                                  creationflags=subprocess.CREATE_NO_WINDOW) as proc:
                try:
                    stdout,stderr=proc.communicate(timeout=timeout)
                except subprocess.TimeoutExpired:
                    subprocess.run([str(Path(os.environ["SystemRoot"])/"System32/taskkill.exe"),
                                    "/PID",str(proc.pid),"/T","/F"],capture_output=True)
                    proc.kill()
                    proc.communicate()
                    attempts.append(preference+" 超时")
                    continue
            try:
                result=json.loads(stdout)
                if proc.returncode or result["backend"] not in ("native","wasm") or result["bytes"]!=output.stat().st_size:
                    raise ValueError()
            except (ValueError,KeyError,OSError):
                attempts.append(preference+" 退出码 "+str(proc.returncode)+" "+stderr.decode("utf8","replace")[-1400:])
                continue
            mode=result["backend"]
            attempts.append(f"{mode} 转换通过，{result['pages']} 页，{result['bytes']} 字节")
            break
    report=Path(os.environ["CFH_PORTABLE_DATA"])/"office-check.txt"
    report.write_text("\n".join(attempts)+"\n","utf-8-sig")
    if mode!="unavailable":
        marker=desktop/".pdf-engine"
        tmp=marker.with_suffix(".tmp")
        tmp.write_bytes(mode.encode("ascii"))
        os.replace(tmp,marker)
    return int(mode=="unavailable")


if __name__=="__main__":
    sys.exit(check())
