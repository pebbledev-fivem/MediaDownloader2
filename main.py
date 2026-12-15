"""MediaDownloader desktop interface."""
from __future__ import annotations
import json
import os
from pathlib import Path
import queue
import subprocess
import sys
import threading
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from engine import Engine, Cancelled, data_dir, validate_url

VERSION='1.0.0'
BG='#11151e'; PANEL='#1b2230'; INK='#edf2fa'; MUTED='#aab6c9'; ACCENT='#66d6b2'; BLUE='#91b6ff'; LINE='#344158'

class App:
    def __init__(self, root):
        self.root=root; root.title('MediaDownloader'); root.geometry('760x650'); root.minsize(680,610); root.configure(bg=BG)
        self.events=queue.Queue(); self.engine=Engine(emit=self.emit); self.busy=False; self.closing=False; self.warn=''; self.last_file=None
        self.settings=self.engine.root/'settings.json'
        try: settings=json.loads(self.settings.read_text(encoding='utf-8'))
        except (OSError,ValueError): settings={}
        self.url=tk.StringVar(); self.folder=tk.StringVar(value=settings.get('folder',str(Path.home()/'Downloads')))
        self.audio=tk.StringVar(value=settings.get('audio','320')); self.video=tk.StringVar(value=settings.get('video','1080'))
        if self.audio.get() not in ('128','192','320'): self.audio.set('320')
        if self.video.get() not in ('720','1080','2160'): self.video.set('1080')
        self.status=tk.StringVar(value='Preparing…'); self.version=tk.StringVar(value='Engine: checking…'); self.percent=tk.StringVar(value=''); self.progress=tk.DoubleVar(value=0)
        style=ttk.Style(root); style.theme_use('clam')
        style.configure('.', font=('TkDefaultFont',11),background=BG,foreground=INK)
        style.configure('TButton',padding=(12,9),background=LINE,foreground=INK,borderwidth=0)
        style.map('TButton',background=[('disabled','#252c38'),('active','#43536e')],foreground=[('disabled','#7f8ba1')])
        for name,col in [('Audio',ACCENT),('Video',BLUE)]:
            style.configure(name+'.TButton',font=('TkDefaultFont',13,'bold'),padding=(14,16),background=col,foreground='#11151e',borderwidth=0)
            style.map(name+'.TButton',background=[('disabled','#303a49'),('active','#e3f1ff')],foreground=[('disabled','#a2aec2')])
        style.configure('TEntry',padding=9,fieldbackground=PANEL,foreground=INK,insertcolor=INK,bordercolor=LINE,lightcolor=LINE,darkcolor=LINE)
        style.configure('TCombobox',padding=6,fieldbackground=PANEL,background=LINE,foreground=INK,arrowcolor=INK)
        style.map('TCombobox',fieldbackground=[('readonly',PANEL)],foreground=[('readonly',INK)],selectbackground=[('readonly',PANEL)],selectforeground=[('readonly',INK)])
        style.configure('Horizontal.TProgressbar',troughcolor=PANEL,background=ACCENT,bordercolor=PANEL,lightcolor=ACCENT,darkcolor=ACCENT,thickness=8)
        outer=tk.Frame(root,bg=BG,padx=28,pady=22); outer.pack(fill='both',expand=True)
        def text(parent,value=None,var=None,size=11,color=INK,bold=False):
            return tk.Label(parent,text=value,textvariable=var,bg=parent.cget('bg'),fg=color,font=('TkDefaultFont',size,'bold' if bold else 'normal'),anchor='w',justify='left')
        header=tk.Frame(outer,bg=BG); header.pack(fill='x')
        text(header,'MediaDownloader',size=24,bold=True).pack(side='left'); text(header,'v'+VERSION,color=MUTED).pack(side='right')
        text(outer,'Save authorised YouTube audio and video, directly to your computer.',color=MUTED).pack(fill='x',pady=(3,18))
        text(outer,'YOUTUBE VIDEO URL',size=10,color=MUTED,bold=True).pack(fill='x')
        row=tk.Frame(outer,bg=BG); row.pack(fill='x',pady=(5,14)); self.entry=ttk.Entry(row,textvariable=self.url); self.entry.pack(side='left',fill='x',expand=True); ttk.Button(row,text='Paste',command=self.paste).pack(side='left',padx=(8,0))
        text(outer,'SAVE TO',size=10,color=MUTED,bold=True).pack(fill='x')
        row=tk.Frame(outer,bg=BG); row.pack(fill='x',pady=(5,13)); ttk.Entry(row,textvariable=self.folder).pack(side='left',fill='x',expand=True); ttk.Button(row,text='Browse…',command=self.browse).pack(side='left',padx=(8,0))
        choices=tk.Frame(outer,bg=BG); choices.pack(fill='x',pady=(0,12)); choices.columnconfigure((0,1),weight=1,uniform='format')
        for i,(kind,label,var,values,style_name) in enumerate([('MP3','Audio bitrate (kbps)',self.audio,('128','192','320'),'Audio'),('MP4','Maximum resolution (p)',self.video,('720','1080','2160'),'Video')]):
            panel=tk.Frame(choices,bg=PANEL,padx=12,pady=12); panel.grid(row=0,column=i,sticky='nsew',padx=(0,5) if i==0 else (5,0))
            text(panel,label,color=MUTED).pack(fill='x'); ttk.Combobox(panel,textvariable=var,values=values,state='readonly').pack(fill='x',pady=(4,8)); button=ttk.Button(panel,text='Download '+kind,style=style_name+'.TButton',command=lambda k=kind:self.start_download(k)); button.pack(fill='x'); setattr(self,kind.lower()+'_button',button)
        row=tk.Frame(outer,bg=BG); row.pack(fill='x'); text(row,var=self.status,bold=True).pack(side='left',fill='x',expand=True); text(row,var=self.percent,color=MUTED).pack(side='right')
        self.bar=ttk.Progressbar(outer,variable=self.progress,maximum=100); self.bar.pack(fill='x',pady=(6,10))
        row=tk.Frame(outer,bg=BG); row.pack(fill='x'); self.update_btn=ttk.Button(row,text='Update engine',command=lambda:self.start_setup(True)); self.update_btn.pack(side='left'); self.cancel_btn=ttk.Button(row,text='Cancel',command=self.cancel); self.cancel_btn.pack(side='left',padx=7); ttk.Button(row,text='Open folder',command=self.open_folder).pack(side='right')
        row=tk.Frame(outer,bg=BG); row.pack(fill='x',pady=(9,4)); text(row,var=self.version,color=MUTED,size=10).pack(side='left'); text(row,'Auto-update: on · nightly',color=ACCENT,size=10).pack(side='right')
        logwrap=tk.Frame(outer,bg=PANEL); logwrap.pack(fill='both',expand=True)
        self.log=tk.Text(logwrap,height=5,bg=PANEL,fg=MUTED,insertbackground=INK,relief='flat',borderwidth=0,padx=10,pady=7,wrap='word',font=('TkFixedFont',9),state='disabled'); self.log.pack(side='left',fill='both',expand=True)
        scroll=ttk.Scrollbar(logwrap,command=self.log.yview); scroll.pack(side='right',fill='y'); self.log.configure(yscrollcommand=scroll.set)
        root.protocol('WM_DELETE_WINDOW',self.close); self.entry.focus_set(); self.set_busy(False); root.after(100,self.poll); root.after(250,self.start_setup); root.after(60_000,self.periodic)
    def emit(self,kind,value): self.events.put((kind,value))
    def append(self,msg):
        self.log.configure(state='normal'); self.log.insert('end',str(msg)+'\n'); self.log.see('end')
        if int(self.log.index('end-1c').split('.')[0])>600: self.log.delete('1.0','100.0')
        self.log.configure(state='disabled')
    def paste(self):
        try: self.url.set(self.root.clipboard_get().strip())
        except tk.TclError: self.status.set('Clipboard does not contain text.')
    def browse(self):
        directory=filedialog.askdirectory(initialdir=self.folder.get() if Path(self.folder.get()).is_dir() else str(Path.home()))
        if directory: self.folder.set(directory); self.save()
    def save(self):
        try:
            tmp=self.settings.with_suffix('.tmp'); tmp.write_text(json.dumps({'folder':self.folder.get(),'audio':self.audio.get(),'video':self.video.get()},indent=2),encoding='utf-8'); os.replace(tmp,self.settings)
        except OSError as exc: self.append('Could not save preferences: '+str(exc))
    def open_folder(self):
        try:
            p=Path(self.folder.get()).expanduser().resolve(); p.mkdir(parents=True,exist_ok=True)
            if sys.platform=='win32': os.startfile(str(p))
            else: subprocess.Popen(['open' if sys.platform=='darwin' else 'xdg-open',str(p)])
        except OSError as exc: messagebox.showerror('Open folder',str(exc))
    def set_busy(self,value):
        self.busy=value
        for b in (self.mp3_button,self.mp4_button,self.update_btn): b.configure(state='disabled' if value else 'normal')
        self.cancel_btn.configure(state='normal' if value else 'disabled')
    def launch(self,fn):
        if self.busy or self.closing: return
        self.warn=''; self.engine.reset(); self.progress.set(0); self.percent.set(''); self.set_busy(True)
        def work():
            try: result=fn(); self.emit('done',result)
            except Cancelled: self.emit('cancelled','Cancelled. You can retry.')
            except Exception as exc: self.emit('error',str(exc))
        threading.Thread(target=work,daemon=True).start()
    def start_setup(self,force=False):
        def work():
            import time
            self.engine.last_attempt=time.monotonic()
            version=self.engine.update(force); self.emit('version',version); return None
        self.launch(work)
    def periodic(self):
        if not self.busy and not self.closing:
            import time
            now=time.monotonic()
            if (not self.engine.checked or now-self.engine.checked>=86400) and now-self.engine.last_attempt>=3600: self.start_setup()
        if not self.closing: self.root.after(60_000,self.periodic)
    def start_download(self,kind):
        try:
            url=validate_url(self.url.get()); folder=self.folder.get().strip()
            if not folder: raise ValueError('Choose a destination folder.')
            quality=self.audio.get() if kind=='MP3' else self.video.get()
        except ValueError as exc: messagebox.showwarning('Check input',str(exc)); return
        self.save(); self.launch(lambda:self.engine.download(url,folder,kind,quality))
    def cancel(self):
        self.cancel_btn.configure(state='disabled'); self.status.set('Cancelling…'); threading.Thread(target=self.engine.cancel,daemon=True).start()
    def close(self):
        if self.busy:
            if not messagebox.askyesno('Exit','Cancel the current operation and close?'): return
            self.closing=True; self.cancel(); return
        self.save(); self.root.destroy()
    def poll(self):
        try:
            while True:
                kind,v=self.events.get_nowait()
                if kind=='log': self.append(v)
                elif kind=='status': self.status.set(v)
                elif kind=='version': self.version.set('Engine: '+v)
                elif kind=='warning': self.warn=v; self.append(v)
                elif kind=='progress': self.progress.set(v); self.percent.set(f'{v:.1f}%')
                elif kind in ('done','error','cancelled'):
                    self.set_busy(False)
                    if self.closing: self.save(); self.root.destroy(); return
                    if kind=='done':
                        if v is not None:
                            self.last_file=v; self.progress.set(100); self.percent.set('100%'); self.status.set('Download complete'); self.append(str(v))
                        else: self.status.set('Ready' if not self.warn else 'Ready · update check failed')
                    elif kind=='error': self.status.set('Operation failed'); self.append(v); messagebox.showerror('MediaDownloader',v)
                    else: self.status.set(v); self.progress.set(0); self.percent.set('')
        except queue.Empty: pass
        self.root.after(100,self.poll)

def main():
    root=tk.Tk()
    try: App(root)
    except Exception as exc: messagebox.showerror('Startup error',str(exc)); root.destroy(); return
    root.mainloop()

if __name__=='__main__': main()
