"""Install and run independently updateable media tools. No shell invocation."""
from __future__ import annotations
import gzip
import hashlib
import os
from pathlib import Path
import platform
import re
import shutil
import signal
import ssl
import subprocess
import tempfile
import threading
import time
from urllib.parse import urlsplit, parse_qs
from urllib.request import Request, urlopen
import zipfile

try:
    import certifi
    TLS = ssl.create_default_context(cafile=certifi.where())
except ImportError:
    TLS = ssl.create_default_context()

APP = 'MediaDownloader'
UPDATE_INTERVAL = 24 * 3600
YTDLP = 'https://github.com/yt-dlp/yt-dlp/releases/latest/download/'
DENO = 'https://github.com/denoland/deno/releases/latest/download/'
FFMPEG = 'https://github.com/eugeneware/ffmpeg-static/releases/download/b6.1.1/'
# Published SHA-256 values for the compressed release assets.
FF_HASH = {
    'win32-x64': ('8883a3dffbd0a16cf4ef95206ea05283f78908dbfb118f73c83f4951dcc06d77','f309e6223ad89d2fe54bccd420a7709b66fd27540674e92309578ed491a43c8d'),
    'darwin-x64': ('929b375c1182d956c51f7ac25e0b2b0411fb01f6f407aa15c9758efeb4242106','d4da574d6e2e197bd259b47d69cf262df9e312af24ad960444f6d806d3d4c186'),
    'darwin-arm64': ('8923876afa8db5585022d7860ec7e589af192f441c56793971276d450ed3bbfa','d986a8ec7b030899fe66a8a288ed809a3543338705a3ce178cfb85869c5d80be'),
    'linux-x64': ('bfe8a8fc511530457b528c48d77b5737527b504a3797a9bc4866aeca69c2dffa','25d9b6ccb05e3d9de9e04e31e2506d8dd7f9f0418981965ac6df12e8b5b03186668450d'),
    'linux-arm64': ('754a678672298bc68156adff58aa7385a592c2b30b1d0ae8750c45c915c4bac0','2ab6aba60ee84412dff9188720703376cb4e7e0b5e43aa8249f2acae5bf8'),
}

def data_dir():
    if platform.system() == 'Windows':
        return Path(os.environ.get('LOCALAPPDATA', str(Path.home() / 'AppData/Local'))) / APP
    if platform.system() == 'Darwin':
        return Path.home() / 'Library/Application Support' / APP
    return Path(os.environ.get('XDG_DATA_HOME', str(Path.home() / '.local/share'))) / APP

def target(system=None, machine=None):
    system = system or platform.system()
    machine = (machine or platform.machine()).lower()
    arm = machine in ('arm64', 'aarch64')
    if machine not in ('arm64','aarch64','x86_64','amd64'):
        raise RuntimeError('This build requires a 64-bit processor.')
    if system == 'Windows':
        # x64 app and helpers also run under x64 emulation on Windows 11 ARM.
        return 'yt-dlp.exe', 'x86_64-pc-windows-msvc', 'win32-x64', '.exe'
    if system == 'Darwin':
        return 'yt-dlp_macos', ('aarch64' if arm else 'x86_64')+'-apple-darwin', 'darwin-arm64' if arm else 'darwin-x64', ''
    if system == 'Linux':
        return 'yt-dlp_linux_aarch64' if arm else 'yt-dlp_linux', ('aarch64' if arm else 'x86_64')+'-unknown-linux-gnu', 'linux-arm64' if arm else 'linux-x64', ''
    raise RuntimeError('Unsupported operating system: '+system)

def validate_url(value):
    value = value.strip()
    if any(c.isspace() for c in value):
        raise ValueError('Enter one YouTube video URL, without spaces.')
    try:
        u = urlsplit(value)
        host = (u.hostname or '').lower()
        if u.scheme not in ('https','http') or u.username or u.password or u.port is not None:
            raise ValueError
        if host in ('youtube.com','www.youtube.com','m.youtube.com','music.youtube.com'):
            if u.path == '/watch' and parse_qs(u.query).get('v', [''])[0]: return value
            if re.fullmatch(r'/(shorts|live|embed)/[A-Za-z0-9_-]+/?', u.path): return value
        if host in ('youtu.be','www.youtu.be') and re.fullmatch(r'/[A-Za-z0-9_-]+/?', u.path): return value
    except (ValueError, UnicodeError):
        pass
    raise ValueError('Paste a YouTube video link (watch, Shorts, live or youtu.be).')

def get_text(url):
    with urlopen(Request(url, headers={'User-Agent': APP+'/1.0'}), timeout=45, context=TLS) as response:
        raw = response.read(2_000_000)
        if raw.startswith((b'\xff\xfe', b'\xfe\xff')):
            return raw.decode('utf-16')
        return raw.decode('utf-8-sig')

def sha_from(text, filename=None):
    # PowerShell 5 may write UTF-16; tolerate BOMs and normalise whitespace.
    text = text.lstrip('\ufeff')
    if '\x00' in text:
        text = text.replace('\x00', '').lstrip('\ufeff')
    for line in text.splitlines():
        parts = line.split()
        if parts and re.fullmatch(r'[0-9a-fA-F]{64}', parts[0]):
            if filename is None or (len(parts)>1 and parts[-1].lstrip('*') == filename):
                return parts[0].lower()
    # Deno's per-asset Windows checksum uses Get-FileHash | Format-List.
    if filename is None:
        algorithm = re.search(r'^\s*Algorithm\s*:\s*SHA256\s*$', text, re.I | re.M)
        hashes = re.findall(r'^\s*Hash\s*:\s*([0-9a-fA-F]{64})\s*$', text, re.I | re.M)
        if algorithm and len(hashes) == 1:
            return hashes[0].lower()
    raise RuntimeError('Could not find published checksum for '+str(filename or 'download'))

def fetch(url, dest, expected, log, cancel):
    h = hashlib.sha256()
    with urlopen(Request(url, headers={'User-Agent': APP+'/1.0'}), timeout=45, context=TLS) as response, dest.open('wb') as out:
        total = int(response.headers.get('Content-Length') or 0)
        count = 0; last = 0
        while True:
            if cancel.is_set(): raise Cancelled()
            chunk = response.read(256*1024)
            if not chunk: break
            out.write(chunk); h.update(chunk); count += len(chunk)
            if time.monotonic()-last > 1:
                log('Setup: '+(f'{count/total:.0%}' if total else f'{count/1048576:.1f} MB'))
                last = time.monotonic()
    if h.hexdigest() != expected.lower():
        raise RuntimeError('Checksum mismatch. Nothing was installed; retry setup.')

def install_file(source, destination):
    source.chmod(0o755)
    os.replace(source, destination)

class Cancelled(Exception): pass

class Engine:
    def __init__(self, root=None, emit=lambda kind, value: None):
        self.root = Path(root) if root else data_dir()
        self.bin = self.root/'tools'
        self.bin.mkdir(parents=True, exist_ok=True)
        asset, deno, ff, ext = target()
        self.asset, self.deno_target, self.ff_target = asset, deno, ff
        self.ytdlp = self.bin/('yt-dlp'+ext)
        self.deno = self.bin/('deno'+ext)
        self.ffmpeg = self.bin/('ffmpeg'+ext)
        self.ffprobe = self.bin/('ffprobe'+ext)
        self.emit = emit
        self.cancel_event = threading.Event()
        self.proc = None
        self.lock = threading.Lock()
        self.checked = 0.0
        self.last_attempt = 0.0

    def reset(self): self.cancel_event.clear()
    def log(self, msg): self.emit('log', msg)
    def status(self, msg): self.emit('status', msg); self.log(msg)
    def check_cancel(self):
        if self.cancel_event.is_set(): raise Cancelled()

    def run(self, args, on_line=None):
        self.check_cancel()
        args = [str(x) for x in args]
        kwargs = {'creationflags': subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP} if os.name == 'nt' else {'start_new_session': True}
        env = os.environ.copy(); env['PYTHONIOENCODING']='utf-8'; env['PYTHONUTF8']='1'
        # PyInstaller on Linux may alter the library search path for its own bundled libraries.
        if 'LD_LIBRARY_PATH_ORIG' in env: env['LD_LIBRARY_PATH'] = env['LD_LIBRARY_PATH_ORIG']
        elif getattr(__import__('sys'), 'frozen', False) and os.name != 'nt': env.pop('LD_LIBRARY_PATH', None)
        with self.lock:
            self.check_cancel()
            if os.name == 'nt' and getattr(__import__('sys'), 'frozen', False):
                import ctypes
                ctypes.windll.kernel32.SetDllDirectoryW(None)
            self.proc = p = subprocess.Popen(args, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding='utf-8', errors='replace', bufsize=1, env=env, **kwargs)
        lines = []
        try:
            with p.stdout:
                for line in p.stdout:
                    line = line.rstrip('\r\n')
                    lines.append(line)
                    if len(lines)>150: lines.pop(0)
                    if on_line: on_line(line)
            rc = p.wait()
            self.check_cancel()
            return rc, lines
        finally:
            with self.lock: self.proc = None

    def cancel(self):
        self.cancel_event.set()
        with self.lock: p = self.proc
        if p and p.poll() is None:
            try:
                if os.name == 'nt':
                    subprocess.run(['taskkill','/F','/T','/PID',str(p.pid)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=subprocess.CREATE_NO_WINDOW, timeout=10)
                    if p.poll() is None: p.kill()
                else: os.killpg(p.pid, signal.SIGKILL)
            except (OSError, subprocess.TimeoutExpired):
                try: p.kill()
                except OSError: pass

    def ensure(self):
        if not self.ytdlp.is_file():
            self.status('Installing YouTube engine…')
            with tempfile.TemporaryDirectory(dir=self.bin) as d:
                tmp = Path(d)/self.ytdlp.name
                checksum = sha_from(get_text(YTDLP+'SHA2-256SUMS'), self.asset)
                fetch(YTDLP+self.asset, tmp, checksum, self.log, self.cancel_event)
                self.check_cancel(); install_file(tmp,self.ytdlp)
        if not self.deno.is_file():
            self.status('Installing JavaScript runtime…')
            asset = 'deno-'+self.deno_target+'.zip'
            with tempfile.TemporaryDirectory(dir=self.bin) as d:
                tmp = Path(d)/asset
                try:
                    checksum = sha_from(get_text(DENO+asset+'.sha256sum'))
                except (RuntimeError, UnicodeError) as exc:
                    raise RuntimeError('Could not read published SHA-256 checksum for '+asset) from exc
                fetch(DENO+asset,tmp,checksum,self.log,self.cancel_event)
                exe = Path(d)/self.deno.name
                with zipfile.ZipFile(tmp) as z, z.open(self.deno.name) as src, exe.open('wb') as dst: shutil.copyfileobj(src,dst)
                self.check_cancel(); install_file(exe,self.deno)
        for tool, digest in zip((self.ffmpeg,self.ffprobe),FF_HASH[self.ff_target]):
            if tool.is_file(): continue
            name = tool.stem+'-'+self.ff_target+'.gz'
            self.status('Installing '+tool.stem+'…')
            with tempfile.TemporaryDirectory(dir=self.bin) as d:
                tmp = Path(d)/name
                fetch(FFMPEG+name,tmp,digest,self.log,self.cancel_event)
                exe = Path(d)/tool.name
                with gzip.open(tmp,'rb') as src, exe.open('wb') as dst: shutil.copyfileobj(src,dst)
                self.check_cancel(); install_file(exe,tool)
        self.check_cancel()

    def version(self):
        rc, lines = self.run([self.ytdlp,'--ignore-config','--version'])
        if rc or not lines: raise RuntimeError('Could not start yt-dlp: '+ ' '.join(lines[-3:]))
        return lines[-1].strip()

    def update(self, force=False):
        self.ensure()
        if not force and time.monotonic()-self.checked < UPDATE_INTERVAL and self.checked:
            return self.version()
        self.last_attempt = time.monotonic()
        self.status('Checking for YouTube engine updates…')
        try:
            rc, lines = self.run([self.ytdlp,'--ignore-config','--update-to','nightly'], self.log)
            if rc or any('ERROR:' in line for line in lines):
                self.emit('warning','Update check failed; using installed engine. See activity log.')
            else:
                self.checked=time.monotonic()
        except Cancelled: raise
        except Exception as exc: self.emit('warning','Update check failed: '+str(exc))
        # Windows updater may perform the final file swap in a detached process.
        for attempt in range(10):
            self.check_cancel()
            try: return self.version()
            except (OSError, RuntimeError):
                if attempt == 9: raise
                time.sleep(.3)

    def command(self, url, folder, kind, quality):
        url = validate_url(url)
        folder = Path(folder).expanduser().resolve()
        args = [self.ytdlp,'--ignore-config','--no-plugin-dirs','--no-playlist','--no-color','--newline','--no-simulate','--progress','--progress-template','download:MDPROGRESS:%(progress._percent_str)s','--print','after_move:MDOUTPUT:%(filepath)s','--ffmpeg-location',self.bin,'--js-runtimes','deno:'+str(self.deno),'--windows-filenames','--trim-filenames','160','--no-overwrites','-P',str(folder),'-o','%(title)s [%(id)s].%(ext)s']
        if kind == 'MP3':
            if quality not in ('128','192','320'): raise ValueError('Invalid audio quality')
            args += ['-f','bestaudio/best','-x','--audio-format','mp3','--audio-quality',quality+'K','--embed-metadata']
        elif kind == 'MP4':
            if quality not in ('720','1080','2160'): raise ValueError('Invalid video quality')
            # Prioritise resolution, then H.264/AAC; convert other containers to MP4.
            args += ['-f',f'bv*[height<={quality}]+ba/b[height<={quality}]','-S','res,vcodec:h264,acodec:aac','--merge-output-format','mp4','--recode-video','mp4']
        else: raise ValueError('Invalid output format')
        return [str(x) for x in args]+['--',url]

    def download(self, url, folder, kind, quality):
        folder = Path(folder).expanduser().resolve(); folder.mkdir(parents=True,exist_ok=True)
        cmd = self.command(url,folder,kind,quality)
        version = self.update(); self.emit('version',version)
        self.status('Downloading '+kind+'…')
        outputs=[]
        def line(s):
            if s.startswith('MDPROGRESS:'):
                m=re.search(r'([\d.]+)%',s)
                if m: self.emit('progress',min(99,float(m.group(1))))
            elif s.startswith('MDOUTPUT:'):
                outputs.append(Path(s[len('MDOUTPUT:'):].strip())); self.log('Saved: '+str(outputs[-1]))
            else:
                if s.startswith(('[ExtractAudio]','[Merger]','[VideoConvertor]','[Metadata]')): self.emit('status','Converting / finalising…')
                self.log(s)
        rc, lines=self.run(cmd,line)
        if rc: raise RuntimeError(next((s for s in reversed(lines) if 'ERROR:' in s), 'Download failed. See activity log.'))
        if not outputs or not outputs[-1].is_file() or outputs[-1].suffix.lower()!='.'+kind.lower():
            raise RuntimeError('The engine did not report a completed '+kind+' file. Check the activity log.')
        return outputs[-1]
