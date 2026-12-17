"""Windows UI for the private Reborn loopback experiment (v0.25 alpha)."""
import ctypes
import os
from pathlib import Path
import queue
import re
import subprocess
import sys
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
import probe

VERSION = '0.25-alpha'
ROOT = Path(__file__).resolve().parent
STEAM_URI = 'steam://rungameid/50650'


def vdf_field(text, field):
    m = re.search(r'"'+re.escape(field)+r'"\s+"([^"\r\n]+)"', text, re.I)
    return m.group(1) if m else None


def read_text(path):
    try:
        return path.read_text(encoding='utf-8-sig', errors='replace')
    except OSError:
        return ''


def game_candidates(roots):
    seen = set()
    for root in map(Path, roots):
        data = read_text(root/'steamapps/libraryfolders.vdf')
        libraries = [root] + [Path(x.replace('\\\\','\\')) for x in re.findall(r'"path"\s+"([^"\r\n]+)"', data, re.I)]
        for lib in libraries:
            manifest = read_text(lib/'steamapps/appmanifest_50650.acf')
            folder = vdf_field(manifest, 'installdir')
            if vdf_field(manifest, 'appid') != '50650' or not folder or folder in ('.','..') or re.search(r'[/\\:]',folder):
                continue
            p = lib/'steamapps'/'common'/folder/'Darksiders2.exe'
            k = os.path.normcase(str(p))
            if k not in seen:
                seen.add(k)
                if p.is_file() or probe.backup_path(p).is_file() or probe.journal_path(p).is_file():
                    yield p


def discover():
    import winreg
    roots=[]
    for hive, key, value in [(winreg.HKEY_CURRENT_USER,r'Software\Valve\Steam','SteamPath'),(winreg.HKEY_LOCAL_MACHINE,r'SOFTWARE\WOW6432Node\Valve\Steam','InstallPath'),(winreg.HKEY_LOCAL_MACHINE,r'SOFTWARE\Valve\Steam','InstallPath')]:
        try:
            with winreg.OpenKey(hive,key) as handle:
                roots.append(winreg.QueryValueEx(handle,value)[0])
        except OSError:
            pass
    roots.extend([Path(os.environ.get('ProgramFiles(x86)',r'C:\Program Files (x86)'))/'Steam'])
    return next(game_candidates(roots),None)


def valid_ids(active, other):
    return active != other and all(re.fullmatch(r'[0-9]{17}',x) for x in (active,other))


def verify_clean(path):
    hosts=Path(os.environ['SystemRoot'])/'System32/drivers/etc/hosts'
    return (path.is_file() and probe.digest_file(path)==probe.EXPECTED and not probe.backup_path(path).exists()
            and not probe.journal_path(path).exists() and probe.MARKER not in hosts.read_bytes())


class Launcher:
    def __init__(self, root):
        self.root=root; self.events=queue.Queue(); self.stop=threading.Event()
        self.worker=None; self.ready=False; self.closing=False; self.tls=0
        self.exe=tk.StringVar(value=str(discover() or '')); self.mode=tk.StringVar(value='diag')
        self.own=tk.StringVar(); self.friend=tk.StringVar(); self.consent=tk.BooleanVar(); self.gift_consent=tk.BooleanVar()
        self.status=tk.StringVar(value='Aguardando configuração'); self.metrics=tk.StringVar(value='TLS: 0 | Presentes gravados: 0'); self.gifts=0
        root.title('Darksiders II Reborn PC | v'+VERSION); root.geometry('860x700'); root.minsize(760,620)
        style=ttk.Style(root); style.theme_use('clam'); root.configure(bg='#14171d')
        style.configure('.',background='#14171d',foreground='#e5e7eb',fieldbackground='#252a34')
        style.configure('TButton',background='#2f3b4b',padding=7); style.map('TButton',background=[('active','#465d76')])
        style.configure('Title.TLabel',font=('Segoe UI',24,'bold'),foreground='#e0b77a')
        style.configure('Status.TLabel',font=('Segoe UI',12,'bold'),foreground='#e0b77a')
        f=ttk.Frame(root,padding=18); f.pack(fill='both',expand=True); f.columnconfigure(0,weight=1); f.rowconfigure(10,weight=1)
        ttk.Label(f,text='DARKSIDERS II  /  REBORN',style='Title.TLabel').grid(row=0,column=0,columnspan=3,sticky='w')
        ttk.Label(f,text='v0.25 alpha • Steam 50650 • somente localhost • teste privado').grid(row=1,column=0,columnspan=3,sticky='w',pady=(0,14))
        ttk.Label(f,text='Executável original').grid(row=2,column=0,sticky='w')
        self.path_entry=ttk.Entry(f,textvariable=self.exe); self.path_entry.grid(row=3,column=0,sticky='ew')
        self.browse=ttk.Button(f,text='Procurar…',command=self.pick); self.browse.grid(row=3,column=1,padx=5)
        self.detect=ttk.Button(f,text='Detectar Steam',command=self.auto); self.detect.grid(row=3,column=2)
        modes=ttk.Frame(f); modes.grid(row=4,column=0,columnspan=3,sticky='w',pady=10)
        self.diag=ttk.Radiobutton(modes,text='Diagnóstico (somente leitura)',variable=self.mode,value='diag',command=self.refresh); self.diag.pack(side='left')
        self.send=ttk.Radiobutton(modes,text='Envio local experimental',variable=self.mode,value='send',command=self.refresh); self.send.pack(side='left',padx=12)
        ids=ttk.Frame(f); ids.grid(row=5,column=0,columnspan=3,sticky='ew'); ids.columnconfigure((1,3),weight=1)
        ttk.Label(ids,text='Seu SteamID64').grid(row=0,column=0); self.own_entry=ttk.Entry(ids,textvariable=self.own,width=20); self.own_entry.grid(row=0,column=1,sticky='ew',padx=6)
        ttk.Label(ids,text='Amigo autorizado').grid(row=0,column=2); self.friend_entry=ttk.Entry(ids,textvariable=self.friend,width=20); self.friend_entry.grid(row=0,column=3,sticky='ew',padx=6)
        self.cb=ttk.Checkbutton(f,text='Fechei o jogo, fiz backup do save e autorizo a alteração temporária.',variable=self.consent,command=self.refresh); self.cb.grid(row=6,column=0,columnspan=3,sticky='w',pady=(10,0))
        self.gc=ttk.Checkbutton(f,text='Amigo consentiu; item descartável; aceito gravação local SEM entrega remota.',variable=self.gift_consent,command=self.refresh); self.gc.grid(row=7,column=0,columnspan=3,sticky='w')
        actions=ttk.Frame(f); actions.grid(row=8,column=0,columnspan=3,sticky='ew',pady=12)
        self.start=ttk.Button(actions,text='Iniciar servidor',command=lambda:self.begin(False)); self.start.pack(side='left')
        self.play=ttk.Button(actions,text='Abrir jogo',command=self.launch_game); self.play.pack(side='left',padx=5)
        self.halt=ttk.Button(actions,text='Parar / restaurar',command=self.request_stop); self.halt.pack(side='left')
        self.recover=ttk.Button(actions,text='Recuperar',command=lambda:self.begin(True)); self.recover.pack(side='left',padx=5)
        ttk.Button(actions,text='Abrir relatórios',command=lambda:os.startfile(str(ROOT))).pack(side='right')
        st=ttk.Frame(f); st.grid(row=9,column=0,columnspan=3,sticky='ew'); ttk.Label(st,textvariable=self.status,style='Status.TLabel').pack(side='left'); ttk.Label(st,textvariable=self.metrics).pack(side='right')
        self.log=tk.Text(f,bg='#0c1016',fg='#b9c7d8',font=('Consolas',10),wrap='word',state='disabled',height=15); self.log.grid(row=10,column=0,columnspan=3,sticky='nsew',pady=(8,0))
        ttk.Label(f,text='TLS legado • não exponha portas • sem autenticação Steam no servidor').grid(row=11,column=0,columnspan=3,sticky='w',pady=(8,0))
        self.controls=(self.path_entry,self.browse,self.detect,self.diag,self.send,self.cb,self.gc)
        self.refresh(); root.protocol('WM_DELETE_WINDOW',self.close); root.after(100,self.poll)

    def pick(self):
        value=filedialog.askopenfilename(filetypes=[('Darksiders2.exe','Darksiders2.exe'),('Executáveis','*.exe')]);
        if value: self.exe.set(value)

    def auto(self):
        p=discover()
        if p: self.exe.set(str(p))
        else: messagebox.showinfo('Steam','Não localizado. Selecione Darksiders2.exe manualmente.')

    def refresh(self):
        busy=self.worker is not None
        for w in self.controls: w.configure(state='disabled' if busy else 'normal')
        send=self.mode.get()=='send'
        for w in (self.own_entry,self.friend_entry,self.gc): w.configure(state='normal' if send and not busy else 'disabled')
        self.start.configure(state='normal' if not busy and self.consent.get() and (not send or self.gift_consent.get()) else 'disabled')
        self.play.configure(state='normal' if busy and self.ready and not self.stop.is_set() else 'disabled')
        self.halt.configure(state='normal' if busy and not self.stop.is_set() else 'disabled')
        self.recover.configure(state='disabled' if busy else 'normal')

    def begin(self,recovery):
        if self.worker is not None: return
        p=Path(self.exe.get().strip())
        if not p.is_absolute() or p.name.lower()!='darksiders2.exe' or not (p.is_file() or probe.backup_path(p).exists() or probe.journal_path(p).exists()):
            messagebox.showerror('Executável','Selecione a instalação original ou o caminho com backup.'); return
        active,other=self.own.get().strip(),self.friend.get().strip(); send=self.mode.get()=='send'
        if not recovery and (not self.consent.get() or (send and (not self.gift_consent.get() or not valid_ids(active,other)))):
            messagebox.showerror('Configuração','Confirme as autorizações e, no modo envio, dois SteamID64 distintos de 17 dígitos.'); return
        if recovery and not messagebox.askyesno('Recuperação','Feche o jogo. Restaurar somente o backup verificado e remover o bloco Reborn do hosts?'): return
        try:
            if probe.game_running(): messagebox.showwarning('Jogo aberto','Feche o jogo primeiro.'); return
            if not recovery and not verify_clean(p): messagebox.showerror('Verificação','SHA-256 incompatível ou recuperação pendente. Não foi feita alteração.'); return
        except Exception as e: messagebox.showerror('Verificação',str(e)); return
        answers=iter(['SIM','ENVIO' if send else '', 'ACEITO',active,other]); self.stop.clear(); self.ready=False; self.tls=self.gifts=0; self.metrics.set('TLS: 0 | Presentes gravados: 0'); self.status.set('Recuperando…' if recovery else 'Preparando servidor…')
        def run():
            failed=False
            def report(line):
                nonlocal failed
                if any(x in line for x in ('] ERROR ', 'RESTORE_FAILED', 'EXE_RESTORE_FAILED')): failed=True
                self.events.put(('log',line))
            try:
                probe.main(['--restore'] if recovery else [],choose_exe=lambda:p,ask=lambda _:next(answers),should_stop=self.stop.is_set,on_log=report)
            except (Exception,SystemExit) as exc:
                failed=True; self.events.put(('log','ERRO DO LAUNCHER: '+str(exc)))
            try: clean=verify_clean(p)
            except Exception: clean=False
            self.events.put(('done',(clean,failed)))
        self.worker=threading.Thread(target=run,daemon=False); self.refresh(); self.worker.start()

    def launch_game(self):
        if not self.ready or self.stop.is_set(): return
        # Steam URI launches through the existing Steam client.
        try: os.startfile(STEAM_URI)
        except OSError as e: messagebox.showerror('Steam',str(e))

    def request_stop(self):
        self.stop.set(); self.ready=False; self.status.set('Feche o jogo para restaurar'); self.refresh()

    def poll(self):
        while True:
            try: kind,data=self.events.get_nowait()
            except queue.Empty: break
            if kind=='log':
                self.log.configure(state='normal'); self.log.insert('end',data+'\n'); self.log.see('end'); self.log.configure(state='disabled')
                if '] READY |' in data and not self.stop.is_set(): self.ready=True; self.status.set('Servidor pronto • pode abrir o jogo')
                if any(x in data for x in ('] PROBE_COMPLETE', '] WAIT_GAME_EXIT', '] STOP_REQUESTED', '] STOP requested', '] ERROR ', '] END |')):
                    self.ready=False
                    self.status.set('Finalizando / restaurando…')
                if 'TLS_OK version=' in data: self.tls+=1
                if 'LOCAL_GIFT_COMMITTED new=True' in data: self.gifts+=1
                if 'RESTORE_FAILED' in data or 'ERROR ' in data or 'ERRO DO LAUNCHER' in data: self.status.set('Atenção: consulte o relatório')
                self.metrics.set(f'TLS: {self.tls} | Presentes gravados: {self.gifts}'); self.refresh()
            elif kind=='done':
                clean,failed=data; self.worker=None; self.ready=False; self.status.set('Original restaurado / íntegro' if clean and not failed else ('Original íntegro; consulte o erro' if clean else 'Recuperação necessária; consulte o relatório')); self.refresh()
                if self.closing and clean: self.root.destroy(); return
        self.root.after(100,self.poll)

    def close(self):
        if self.worker is not None:
            self.closing=True; self.request_stop(); return
        self.root.destroy()


def main():
    if os.name!='nt': raise SystemExit('Launcher Windows only')
    if not ctypes.windll.shell32.IsUserAnAdmin():
        args=subprocess.list2cmdline([str(Path(__file__).resolve())])
        execute=ctypes.windll.shell32.ShellExecuteW
        execute.argtypes=[ctypes.c_void_p,ctypes.c_wchar_p,ctypes.c_wchar_p,ctypes.c_wchar_p,ctypes.c_wchar_p,ctypes.c_int]
        execute.restype=ctypes.c_void_p
        result=execute(None,'runas',sys.executable,args,str(ROOT),1)
        if not result or result<=32: raise SystemExit('Elevação cancelada ou indisponível')
        return
    k=ctypes.WinDLL('kernel32',use_last_error=True); k.CreateMutexW.argtypes=[ctypes.c_void_p,ctypes.c_int,ctypes.c_wchar_p]; k.CreateMutexW.restype=ctypes.c_void_p; k.CloseHandle.argtypes=[ctypes.c_void_p]
    handle=k.CreateMutexW(None,False,r'Local\DS2-Reborn-Launcher'); error=ctypes.get_last_error()
    if not handle: raise SystemExit('Mutex indisponível')
    try:
        if error==183: raise SystemExit('Launcher já aberto')
        root=tk.Tk(); Launcher(root); root.mainloop()
    finally: k.CloseHandle(handle)


if __name__=='__main__': main()
