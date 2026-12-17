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

VERSION = '0.25-alpha.2'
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
        root.title('Darksiders II Reborn PC | '+VERSION); root.geometry('1100x790'); root.minsize(960,710)
        bg='#101019'; panel='#1b1b29'; gold='#e4b86e'; muted='#aaa4bc'; ink='#f3e9dc'; edge='#49405d'
        root.configure(bg=bg)
        style=ttk.Style(root); style.theme_use('clam')
        style.configure('.',background=panel,foreground=ink,fieldbackground='#10111b',font=('Segoe UI',10))
        style.configure('TEntry',fieldbackground='#10111b',foreground=ink,insertcolor=ink,bordercolor=edge,padding=6)
        style.configure('TButton',background='#302b41',foreground=ink,bordercolor=edge,padding=8)
        style.map('TButton',background=[('disabled','#1c1b27'),('active','#55466a')],foreground=[('disabled','#777185')])
        style.configure('Gold.TButton',background=gold,foreground='#21160b',font=('Segoe UI',11,'bold'),padding=12)
        style.map('Gold.TButton',background=[('disabled','#39313e'),('active','#f5ce8a')],foreground=[('disabled','#9b8e9e')])
        for name in ('TCheckbutton','TRadiobutton'):
            style.configure(name,background=panel,foreground=ink,indicatorcolor='#332746')
            style.map(name,background=[('active',panel)],foreground=[('disabled','#827b91')],indicatorcolor=[('selected','#9373ba')])
        def label(parent,text='',**kw):
            return tk.Label(parent,text=text,bg=panel,fg=ink,anchor='w',**kw)
        def section(parent,title):
            outer=tk.Frame(parent,bg=panel,highlightbackground=edge,highlightthickness=1)
            label(outer,title,font=('Georgia',15,'bold')).pack(fill='x',padx=13,pady=(10,6))
            inner=tk.Frame(outer,bg=panel); inner.pack(fill='both',expand=True,padx=13,pady=(0,12))
            return outer,inner
        shell=tk.Frame(root,bg=bg); shell.pack(fill='both',expand=True,padx=18,pady=14)
        header=tk.Frame(shell,bg=bg); header.pack(fill='x',pady=(0,10))
        emblem=tk.Canvas(header,width=66,height=66,bg=bg,highlightthickness=0); emblem.pack(side='left',padx=(0,12))
        emblem.create_oval(5,5,61,61,outline=gold,width=1); emblem.create_polygon(33,1,64,33,33,65,2,33,outline='#675185',fill='',width=2)
        emblem.create_polygon(33,13,48,26,42,47,33,55,24,47,18,26,fill='#342942',outline=gold,width=1)
        emblem.create_line(23,30,30,34,36,34,43,30,fill='#d5b4ff',width=2)
        titles=tk.Frame(header,bg=bg); titles.pack(side='left',fill='x',expand=True)
        tk.Label(titles,text='DARKSIDERS II  /  REBORN',bg=bg,fg=gold,font=('Georgia',24,'bold'),anchor='w').pack(fill='x')
        tk.Label(titles,text='PC  •  Tomo da Serpente  •  Validação local de Pay It Forward',bg=bg,fg=muted,font=('Segoe UI',11),anchor='w').pack(fill='x')
        tk.Label(header,text='STEAM 50650\n'+VERSION+'  |  LOCAL',bg=bg,fg=gold,font=('Consolas',10),justify='right').pack(side='right')
        tk.Frame(shell,bg=gold,height=1).pack(fill='x',pady=(0,12))
        tk.Label(shell,text='PROJETO DE PRESERVAÇÃO  •  TLS legado  •  Sem autenticação Steam no servidor  •  Uso experimental privado',bg=bg,fg=muted,font=('Segoe UI',9),anchor='center').pack(side='bottom',fill='x',pady=(10,0))
        body=tk.Frame(shell,bg=bg); body.pack(fill='both',expand=True); body.columnconfigure(0,weight=1); body.columnconfigure(1,minsize=270); body.rowconfigure(0,weight=1)
        left=tk.Frame(body,bg=bg); left.grid(row=0,column=0,sticky='nsew',padx=(0,12)); right=tk.Frame(body,bg=bg); right.grid(row=0,column=1,sticky='nsew')
        outer,f=section(left,'01  /  Instalação do jogo'); outer.pack(fill='x',pady=(0,8)); f.columnconfigure(0,weight=1)
        self.path_entry=ttk.Entry(f,textvariable=self.exe); self.path_entry.grid(row=0,column=0,sticky='ew')
        self.detect=ttk.Button(f,text='Detectar Steam',command=self.auto); self.detect.grid(row=0,column=1,padx=5)
        self.browse=ttk.Button(f,text='Procurar…',command=self.pick); self.browse.grid(row=0,column=2)
        label(f,'SHA-256 e backup verificados ao iniciar. Apenas a edição original de 2012.',font=('Segoe UI',9)).grid(row=1,column=0,columnspan=3,sticky='w',pady=(5,0))
        outer,f=section(left,'02  /  Modo de operação'); outer.pack(fill='x',pady=(0,8)); f.columnconfigure((0,1),weight=1)
        self.tiles={}
        for i,(value,title,desc,attr) in enumerate([('diag','Diagnóstico','Conexão local, sem gravação.','diag'),('send','Validação local','Pay It Forward, sem entrega remota.','send')]):
            tile=tk.Frame(f,bg=panel,highlightbackground=edge,highlightthickness=1); tile.grid(row=0,column=i,sticky='nsew',padx=(0,5) if i==0 else (5,0))
            self.tiles[value]=tile
            radio=ttk.Radiobutton(tile,text=title,variable=self.mode,value=value,command=self.refresh); radio.pack(anchor='w',padx=9,pady=(7,0)); setattr(self,attr,radio)
            label(tile,desc,font=('Segoe UI',9)).pack(anchor='w',padx=9,pady=(0,8))
        outer,f=section(left,'03  /  Preparação e validação'); outer.pack(fill='x',pady=(0,8)); f.columnconfigure(0,weight=1)
        self.cb=ttk.Checkbutton(f,text='Jogo fechado, save salvo e troca temporária autorizada.',variable=self.consent,command=self.refresh); self.cb.grid(row=0,column=0,sticky='w')
        self.gc=ttk.Checkbutton(f,text='Amigo consentiu; item descartável; sem entrega remota.',variable=self.gift_consent,command=self.refresh); self.gc.grid(row=1,column=0,sticky='w',pady=(3,0))
        self.ids=tk.Frame(f,bg=panel); self.ids.grid(row=2,column=0,sticky='ew',pady=(7,0)); self.ids.columnconfigure((1,3),weight=1)
        label(self.ids,'Seu SteamID64').grid(row=0,column=0); self.own_entry=ttk.Entry(self.ids,textvariable=self.own,width=19); self.own_entry.grid(row=0,column=1,sticky='ew',padx=5)
        label(self.ids,'Amigo autorizado').grid(row=0,column=2); self.friend_entry=ttk.Entry(self.ids,textvariable=self.friend,width=19); self.friend_entry.grid(row=0,column=3,sticky='ew',padx=(5,0))
        label(f,'Item  →  SQLite  →  Confirmação local  →  Conferir conquista na Steam',font=('Segoe UI',10,'bold')).grid(row=3,column=0,sticky='w',pady=(8,0))
        outer,f=section(left,'04  /  Log da sessão'); outer.pack(fill='both',expand=True); f.columnconfigure(0,weight=1); f.rowconfigure(0,weight=1)
        self.log=tk.Text(f,bg='#0c0d14',fg='#c6c1d4',insertbackground=ink,font=('Consolas',10),wrap='word',state='disabled',height=6,relief='flat'); self.log.grid(row=0,column=0,sticky='nsew')
        scroll=ttk.Scrollbar(f,orient='vertical',command=self.log.yview); scroll.grid(row=0,column=1,sticky='ns'); self.log.configure(yscrollcommand=scroll.set)
        self.log.tag_configure('ok',foreground='#91d5a2'); self.log.tag_configure('error',foreground='#ff9999')
        ttk.Button(f,text='Copiar log',command=self.copy_log).grid(row=1,column=0,sticky='e',pady=(5,0))
        outer,f=section(right,'Status da sessão'); outer.pack(fill='x',pady=(0,8))
        self.status_box=tk.Label(f,textvariable=self.status,bg='#322843',fg=gold,wraplength=235,font=('Georgia',14,'bold'),justify='center',pady=12); self.status_box.pack(fill='x',pady=(0,8))
        label(f,'Métricas reais da sessão',font=('Segoe UI',10,'bold')).pack(fill='x')
        self.metric_box=tk.Label(f,textvariable=self.metrics,bg=panel,fg='#c7b1ee',wraplength=235,anchor='w',justify='left',font=('Segoe UI',10)); self.metric_box.pack(fill='x',pady=(4,8))
        label(f,'Rede: servidor em localhost',font=('Segoe UI',10)).pack(fill='x')
        label(f,'Entrega remota: indisponível',font=('Segoe UI',10)).pack(fill='x',pady=(4,0))
        outer,f=section(right,'Ações'); outer.pack(fill='x',pady=(0,8))
        self.start=ttk.Button(f,text='Iniciar servidor local',style='Gold.TButton',command=lambda:self.begin(False)); self.start.pack(fill='x',pady=(0,6))
        self.play=ttk.Button(f,text='Abrir jogo',command=self.launch_game); self.play.pack(fill='x',pady=3)
        self.halt=ttk.Button(f,text='Parar / restaurar',command=self.request_stop); self.halt.pack(fill='x',pady=3)
        self.recover=ttk.Button(f,text='Recuperar',command=lambda:self.begin(True)); self.recover.pack(fill='x',pady=3)
        ttk.Button(f,text='Abrir relatórios',command=lambda:os.startfile(str(ROOT))).pack(fill='x',pady=3)
        tk.Label(right,text='O presente fica no banco local. O jogo ainda usa a Steam; não foi validado sem internet.',bg=bg,fg=muted,wraplength=260,justify='left',anchor='w').pack(fill='x',padx=5,pady=4)
        self.controls=(self.path_entry,self.browse,self.detect,self.diag,self.send,self.cb,self.gc)
        self.refresh(); root.protocol('WM_DELETE_WINDOW',self.close); root.after(100,self.poll)

    def copy_log(self):
        self.root.clipboard_clear(); self.root.clipboard_append(self.log.get("1.0","end-1c"))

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
        for mode,tile in self.tiles.items(): tile.configure(highlightbackground='#e4b86e' if mode==self.mode.get() else '#49405d')
        if send: self.ids.grid()
        else: self.ids.grid_remove()
        self.status_box.configure(bg='#173b2e' if self.ready else '#322843',fg='#a9edb8' if self.ready else '#e4b86e')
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
                self.log.configure(state='normal'); self.log.insert('end',data+'\n', 'error' if 'ERROR' in data or 'FAILED' in data else 'ok' if any(x in data for x in ('TLS_OK','READY |','LOCAL_GIFT_COMMITTED','RESTORE_OK','status=200')) else ()); self.log.see('end'); self.log.configure(state='disabled')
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
