"""Desktop controls for the account-paired Lab Munkz processing helper."""
import queue
import threading
import tkinter as tk
from tkinter import ttk, messagebox
import webbrowser
import keyring
from helper_client import APIClient, Worker, SITE

SERVICE = 'LabMunkzHelper'


class HelperApp:
    def __init__(self, root):
        self.root, self.messages = root, queue.Queue()
        self.worker, self.thread, self.closing = None, None, False
        self.api = APIClient()
        self.root.title('Lab Munkz Helper')
        self.root.geometry('640x460')
        self.root.minsize(520, 400)
        frame = ttk.Frame(root, padding=20)
        frame.pack(fill='both', expand=True)
        ttk.Label(frame, text='Lab Munkz Helper', font=('Arial', 22, 'bold')).pack(anchor='w')
        self.account = ttk.Label(frame, text='Not paired')
        self.account.pack(anchor='w', pady=(8,16))
        link = ttk.Button(frame, text='Open my processing computers', command=lambda:webbrowser.open(SITE+'/music/helper/'))
        link.pack(anchor='w')
        ttk.Label(frame, text='One-time pairing code').pack(anchor='w', pady=(16,4))
        pairbar = ttk.Frame(frame)
        pairbar.pack(fill='x')
        self.code = ttk.Entry(pairbar, show='*')
        self.code.pack(side='left', fill='x', expand=True)
        self.pair_button = ttk.Button(pairbar, text='Pair', command=self.pair)
        self.pair_button.pack(side='left', padx=(8,0))
        toolbar = ttk.Frame(frame)
        toolbar.pack(fill='x', pady=16)
        self.start_button = ttk.Button(toolbar, text='Start processing', command=self.start)
        self.start_button.pack(side='left')
        self.stop_button = ttk.Button(toolbar, text='Stop after current job', command=self.stop, state='disabled')
        self.stop_button.pack(side='left', padx=8)
        self.cancel_button = ttk.Button(toolbar, text='Cancel current', command=self.cancel, state='disabled')
        self.cancel_button.pack(side='left')
        self.status = ttk.Label(frame, text='Idle / CPU processing', wraplength=580)
        self.status.pack(anchor='w')
        self.log = tk.Text(frame, height=7, wrap='word', state='disabled')
        self.log.pack(fill='both', expand=True, pady=(12,8))
        ttk.Button(frame, text='Forget local pairing', command=self.forget).pack(anchor='w')
        try:
            self.api.token = keyring.get_password(SERVICE, SITE) or ''
        except Exception:
            self.messages.put('System credential storage unavailable; pairing will last for this session only.')
        if self.api.token:
            self.account.config(text='Saved pairing / not processing')
        self.start_button.config(state='normal' if self.api.token else 'disabled')
        root.protocol('WM_DELETE_WINDOW', self.close)
        root.after(100, self.pump)

    def pair(self):
        if self.thread and self.thread.is_alive():
            return
        code = self.code.get().strip()
        self.code.delete(0,'end')
        self.pair_button.config(state='disabled')
        def connect():
            try:
                result = self.api.pair(code)
                try:
                    keyring.set_password(SERVICE, SITE, self.api.token)
                except Exception:
                    self.messages.put('Credential storage unavailable. Pair again after closing the helper.')
                self.messages.put(('paired',result['label']))
            except Exception as exc:
                self.messages.put(str(exc))
            finally:
                self.messages.put('__PAIRED_END__')
        threading.Thread(target=connect,daemon=True).start()

    def start(self):
        if not self.api.token or (self.thread and self.thread.is_alive()):
            return
        self.worker = Worker(self.api, self.messages.put)
        self.thread = threading.Thread(target=self.worker.run, daemon=True)
        self.thread.start()
        self.start_button.config(state='disabled')
        self.pair_button.config(state='disabled')
        self.stop_button.config(state='normal')
        self.cancel_button.config(state='normal')

    def stop(self):
        if self.worker:
            self.worker.stop.set()
            self.status.config(text='Stopping after the current job...')

    def cancel(self):
        if self.worker and messagebox.askyesno('Cancel processing', 'Cancel the current job? Saved lyrics and original audio are kept.'):
            self.worker.cancel.set()
            self.worker.stop.set()

    def forget(self):
        if self.thread and self.thread.is_alive():
            messagebox.showinfo('Processing', 'Stop processing before removing the local pairing.')
            return
        try:
            keyring.delete_password(SERVICE, SITE)
        except Exception:
            pass
        self.api.token = ''
        self.account.config(text='Not paired')
        self.start_button.config(state='disabled')

    def close(self):
        if self.thread and self.thread.is_alive():
            if not messagebox.askyesno('Close helper', 'Cancel processing and close the helper?'):
                return
            self.closing = True
            self.worker.stop.set()
            self.worker.cancel.set()
            self.status.config(text='Closing safely...')
        else:
            self.root.destroy()

    def pump(self):
        while not self.messages.empty():
            value = self.messages.get()
            if isinstance(value, tuple):
                self.account.config(text='Paired: '+value[1])
                self.start_button.config(state='normal')
            elif value == '__PAIRED_END__':
                self.pair_button.config(state='normal')
            elif value == '__STOPPED__':
                self.start_button.config(state='normal' if self.api.token else 'disabled')
                self.stop_button.config(state='disabled')
                self.cancel_button.config(state='disabled')
                self.pair_button.config(state='normal')
                if self.closing:
                    self.root.destroy()
                    return
            else:
                self.status.config(text=value[:160])
                self.log.config(state='normal')
                self.log.insert('end',value+'\n')
                self.log.see('end')
                self.log.config(state='disabled')
        self.root.after(100,self.pump)


if __name__ == '__main__':
    root = tk.Tk()
    HelperApp(root)
    root.mainloop()
