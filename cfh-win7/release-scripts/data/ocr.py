"""Read only a DSH attachment identified by the current request."""
import hashlib
import os
from pathlib import Path
import re
import subprocess
import tempfile
import zipfile

NAME = 'ocr-win7-x64-4.0.4-r1.zip'
DIGEST = '035fbe1146052995b13136e96c50b9398707edba9d2267455c723198fcad996e'

def recognize(kit, attachment):
    match=re.fullmatch(r'(?:sha256:)?([0-9a-f]{64})',attachment)
    store=Path(os.environ.get('DSH_HOME',Path.home()/'.dsh-intranet-win7'))/'attachments/v1'
    if match:
        key=match[1]
        image=store/'objects'/key[:2]/key
    else:
        image=Path(attachment).resolve(strict=True)
        if not any(image.is_relative_to((store/d).resolve()) for d in ('objects','files')):
            raise ValueError('请使用本条消息所附图片的附件 ID 或 DSH 附件路径。')
    if not image.is_file():raise ValueError('本条消息的图片附件不可读，请重新附图。')
    local=Path(os.environ['LOCALAPPDATA'])
    root=Path(os.environ['CFH_PORTABLE_DATA'])/'programs/DSH-OCR'
    home=root/DIGEST[:16]
    if not home.is_dir():
        fetch=subprocess.run([str(kit/'DSH-Gitea.exe'),'fetch',NAME],capture_output=True,timeout=270)
        if fetch.returncode:raise RuntimeError(fetch.stderr.decode('utf8','replace')[-500:])
        archive=Path(os.environ['CFH_PORTABLE_DATA'])/'wheels'/NAME
        root.mkdir(parents=True,exist_ok=True)
        with archive.open('rb') as f,tempfile.TemporaryDirectory(dir=root) as tmp:
            if hashlib.file_digest(f,'sha256').hexdigest()!=DIGEST:raise ValueError('OCR 包校验失败')
            f.seek(0);stage=Path(tmp)/'engine'
            with zipfile.ZipFile(f) as z:z.extractall(stage)
            try:stage.rename(home)
            except OSError:
                if not home.is_dir():raise
    result=subprocess.run([str(home/'node.exe'),str(home/'ocr-run.js'),str(image)],capture_output=True,timeout=120)
    if result.returncode:raise RuntimeError('本地 OCR 失败：'+result.stderr.decode('utf8','replace')[-450:])
    return result.stdout.decode('utf8').strip() or '未识别到文字。'
