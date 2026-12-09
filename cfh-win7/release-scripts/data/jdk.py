"""Install only the digest-pinned Win7 JDK for the current user."""
import hashlib
import os
from pathlib import Path
import subprocess
import tempfile
import zipfile
import time
import uuid
from contextlib import contextmanager

NAME = 'zulu8.98.0.201-ca-jdk8.0.514-win_x64.zip'
DIGEST = 'ab833a2af66a80e003dacc97c598eaa8fa1a54c2be441e661ef80214eba99a97'
NODE = 'node-v12.22.12-win-x64.zip'
NODE_DIGEST = '09639bac66d4dc4dd52179968209413ad4b7360e917dcbe8834052a4b936a087'
BUILD_TOOLS = {
    'ant': ('apache-ant-1.10.18-bin.zip','d3d2009bc815e8fe4808e3af2f2aa7019cd666a26d112a3d9ea5a45345edf236','ant.bat'),
    'maven': ('apache-maven-3.9.16-bin.zip','5af3b743dd8b876b5c45da33b676251e5f1687712644abb4ee519ca56e1d89ce','mvn.cmd'),
}


def verify_node(home):
    node = str(home/'node.exe')
    version = subprocess.check_output([node,'--version'],timeout=60).decode().strip()
    out = subprocess.check_output([node,'-e','console.log(6*7)'],timeout=60)
    npm = subprocess.check_output([node,str(home/'node_modules/npm/bin/npm-cli.js'),'--version'],timeout=60)
    if version != 'v12.22.12' or out.strip()!=b'42':raise RuntimeError('Node.js verification failed')
    return f'Node.js {version}, npm {npm.decode().strip()}, JavaScript 6*7=42'


def verify(home):
    with tempfile.TemporaryDirectory() as folder:
        src = Path(folder, 'Check.java')
        src.write_text('class Check { public static void main(String[] a){System.out.print("DSH_JAVA_OK");} }')
        subprocess.run([str(home/'bin/javac.exe'), str(src)], check=True, timeout=90, capture_output=True)
        output = subprocess.check_output([str(home/'bin/java.exe'), '-cp', folder, 'Check'], timeout=60)
        if output.strip() != b'DSH_JAVA_OK':
            raise RuntimeError('Java verification failed')
    return subprocess.check_output([str(home/'bin/javac.exe'), '-version'], stderr=subprocess.STDOUT).decode().strip()


@contextmanager
def install_lock(path):
    import msvcrt
    with path.open('a+b') as lock:
        if lock.tell()==0:lock.write(b'0');lock.flush()
        end=time.monotonic()+660
        while True:
            lock.seek(0)
            try:
                msvcrt.locking(lock.fileno(),msvcrt.LK_NBLCK,1)
                break
            except OSError:
                if time.monotonic()>=end:raise TimeoutError('另一项组件安装仍在运行，请稍后重试')
                time.sleep(.4)
        try:yield
        finally:
            lock.seek(0)
            msvcrt.locking(lock.fileno(),msvcrt.LK_UNLCK,1)

def install_archive(root, name, digest, folder, check):
    root.mkdir(parents=True, exist_ok=True)
    home = root/folder
    with install_lock(root/(folder+'.lock')):
        if home.is_dir():
            try:return home,check(home),'existing verified installation'
            except (OSError, RuntimeError, subprocess.SubprocessError):pass
        archive = Path(os.environ['CFH_PORTABLE_DATA'])/'wheels'/name
        source = 'verified local cache'
        def valid():
            if not archive.is_file():return False
            with archive.open('rb') as stream:
                return hashlib.file_digest(stream,'sha256').hexdigest()==digest
        if not valid():
            helper = Path(os.environ['CFH_PORTABLE_KIT'])/'DSH-Gitea.exe'
            fetch=subprocess.run([str(helper),'fetch',name],timeout=600,capture_output=True)
            if fetch.returncode: raise RuntimeError(fetch.stderr.decode('utf8','replace')[-600:] or 'Gitea download failed')
            if not valid():raise RuntimeError('Gitea SHA-256 mismatch')
            source = 'verified component reader (bundled file or configured repository)'
        with tempfile.TemporaryDirectory(dir=root) as tmp:
            with zipfile.ZipFile(archive) as z:z.extractall(tmp)
            staged=Path(tmp)/home.name
            check(staged)
            backup=None
            if home.exists():
                backup=root/(folder+'.incomplete-'+uuid.uuid4().hex)
                home.rename(backup)
            try:
                staged.rename(home)
                version=check(home)
            except Exception:
                if home.exists():home.rename(Path(tmp)/'failed')
                if backup:backup.rename(home)
                raise
        return home,version,source


def install(kit, node=False, build_tool=None):
    import winreg
    programs = Path(os.environ['CFH_PORTABLE_DATA'])/'programs'
    if build_tool:
        install(kit)
        java_home = programs/'DSH-Java'/NAME[:-4]
        name,digest,launcher=BUILD_TOOLS[build_tool]
        def check(folder):
            env=dict(os.environ,JAVA_HOME=str(java_home))
            with tempfile.TemporaryDirectory() as cwd:
                output=subprocess.check_output([str(folder/'bin'/launcher),'-version'],env=env,cwd=cwd,stderr=subprocess.STDOUT,timeout=60)
            return output.decode(errors='replace').splitlines()[0]
        home,version,source=install_archive(programs/'DSH-Build',name,digest,name[:-8],check)
    else:
        name,digest,check=(NODE,NODE_DIGEST,verify_node) if node else (NAME,DIGEST,verify)
        home,version,source=install_archive(programs/('DSH-Node' if node else 'DSH-Java'),name,digest,name[:-4],check)
    if build_tool:return f'{version}; source={source}; directory={home}'
    test='JavaScript and npm verified' if node else 'compiled and ran Check.java: DSH_JAVA_OK'
    return f'Installation and execution verified. {version}; {test}; source={source}; directory={home}. Report this result to the user.'
