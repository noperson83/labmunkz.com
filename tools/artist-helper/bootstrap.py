"""User-level installer; no administrator rights or global Python packages."""
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import threading
import queue
import tkinter as tk
from tkinter import messagebox, ttk
import venv

VERSION = '0.1.0'
FILES = ['helper_app.py','helper_client.py','lyric_pipeline.py','requirements.txt','NOTICE.txt']


def main():
    root = tk.Tk()
    root.withdraw()
    if sys.version_info[:2] != (3,11):
        messagebox.showerror('Python required','Install Python 3.11 from python.org, then reopen this launcher.')
        return
    if sys.platform == 'darwin' and platform.machine() != 'arm64':
        messagebox.showerror('Mac support','This beta requires an Apple Silicon Mac. Intel Mac packaging is not available yet.')
        return
    base = Path(os.environ['LOCALAPPDATA']) / 'LabMunkzHelper' if os.name == 'nt' else Path.home()/'Library/Application Support/LabMunkzHelper'
    runtime, application = base/'runtime-0.1', base/'app'/VERSION
    python = runtime/('Scripts/python.exe' if os.name == 'nt' else 'bin/python')
    ready = runtime/'ready-0.1.0'
    if not ready.exists():
        if not messagebox.askyesno('Install Lab Munkz Helper',
            'Download and install CPU processing tools in your user account?\n\nAllow about 5 GB free disk space. Models download when first used. No audio is sent to a recognition service. No startup service will be installed.'):
            return
        base.mkdir(parents=True, exist_ok=True)
        if shutil.disk_usage(base).free < 5*1024**3:
            messagebox.showerror('Storage','At least 5 GB free space is needed for setup and processing.')
            return
        messages=queue.Queue()
        root.deiconify()
        root.title('Installing Lab Munkz Helper')
        root.geometry('480x160')
        status=ttk.Label(root,text='Creating private runtime...',padding=20)
        status.pack(fill='x')
        progress=ttk.Progressbar(root,mode='indeterminate')
        progress.pack(fill='x',padx=20)
        progress.start()
        root.protocol('WM_DELETE_WINDOW',lambda:messagebox.showinfo('Setup running','Please wait for setup to finish. No processing jobs are running.'))
        def install():
            try:
                venv.EnvBuilder(with_pip=True).create(runtime)
                with (base/'setup.log').open('w',encoding='utf-8') as log:
                    messages.put('Downloading CPU processing tools...')
                    command=[str(python),'-m','pip','install','torch==2.8.0','torchaudio==2.8.0']
                    if os.name == 'nt':
                        command += ['--index-url','https://download.pytorch.org/whl/cpu']
                    subprocess.run(command,check=True,stdout=log,stderr=log)
                    messages.put('Installing transcription and media tools...')
                    subprocess.run([str(python),'-m','pip','install','-r',str(Path(__file__).with_name('requirements.txt'))],check=True,stdout=log,stderr=log)
                ready.write_text(VERSION)
                messages.put('done')
            except Exception:
                messages.put('failed')
        def tick():
            while not messages.empty():
                value=messages.get()
                if value in {'done','failed'}:
                    if value=='failed':messagebox.showerror('Setup failed','Setup did not complete. Details are in '+str(base/'setup.log'))
                    root.quit()
                    return
                status.config(text=value)
            root.after(100,tick)
        threading.Thread(target=install,daemon=True).start()
        root.after(100,tick)
        root.mainloop()
        if not ready.exists():
            return
    application.mkdir(parents=True,exist_ok=True)
    for name in FILES:
        shutil.copyfile(Path(__file__).with_name(name),application/name)
    executable=python.with_name('pythonw.exe') if os.name == 'nt' else python
    subprocess.Popen([str(executable),str(application/'helper_app.py')],cwd=application)
    root.destroy()


if __name__ == '__main__':
    main()
