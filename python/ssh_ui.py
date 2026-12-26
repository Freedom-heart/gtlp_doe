"""Session-only SSH settings. Network calls never run on the Tk event loop."""
from concurrent.futures import ThreadPoolExecutor
import tkinter as tk
from tkinter import ttk,messagebox
from widgets import card,field,label,row,MUTED,TEAL
from remote import Login,parse_ssh,connect,exchange


class RemotePanel:
    def __init__(self,parent):
        self.enabled = tk.BooleanVar()
        self.box = box = card(parent,"计算设备")
        ttk.Checkbutton(box,text="通过 SSH 使用 Linux 云服务器优化（默认本机 CPU）",
                        variable=self.enabled,command=self.toggle).pack(anchor="w")
        self.body = body = tk.Frame(box,bg=box["bg"])
        self.command,self.host,self.user,self.password,self.port,self.python,self.device,self.pin = [
            tk.StringVar(value=v) for v in ("","","","","22","python3","cuda:0","")]
        line = row(body)
        field(line,"SSH 指令",self.command,43)
        ttk.Button(line,text="解析到下方",command=self.parse).pack(side="left")
        line = row(body)
        field(line,"主机",self.host,23)
        field(line,"端口",self.port,5)
        field(line,"用户名",self.user,18)
        line = row(body)
        field(line,"密码",self.password,19).configure(show="●")
        field(line,"Python",self.python,20)
        field(line,"设备",self.device,8)
        line = row(body)
        field(line,"主机指纹",self.pin,47)
        self.inspect = ttk.Button(line,text="获取并核对",command=lambda:self.check(True))
        self.inspect.pack(side="left")
        line = row(body)
        self.probe = ttk.Button(line,text="登录并测试计算",command=lambda:self.check(False))
        self.probe.pack(side="left")
        self.status = label(line,"  先与平台核对指纹。密码仅本次会话使用。",12,TEAL,wraplength=535)
        self.status.pack(side="left")
        label(body,"远端需要 PyTorch、NumPy、SciPy。上传优化所需的脚本和数组，完成后在本机复算。",12,MUTED).pack(anchor="w")
        for var in (self.host,self.port):
            var.trace_add("write",lambda *_:self.pin.set(""))

    def toggle(self):
        if self.enabled.get():
            self.body.pack(fill="x")
        else:
            self.body.pack_forget()
            self.password.set("")

    def parse(self):
        try:
            login = parse_ssh(self.command.get())
            self.host.set(login.host)
            self.port.set(str(login.port))
            self.user.set(login.user)
        except ValueError as exc:
            messagebox.showerror("请检查 SSH 指令",str(exc),parent=self.box)

    def login(self,inspect=False):
        login = Login(self.host.get().strip(),int(self.port.get()),self.user.get().strip(),
                      "" if inspect else self.password.get(),self.pin.get().strip(),
                      self.python.get().strip(),self.device.get().strip())
        if not inspect and (not login.password or not login.fingerprint):
            raise ValueError("请核对 SSH 主机指纹并填写密码。")
        return login

    def check(self,inspect):
        try:
            login = self.login(inspect)
        except ValueError as exc:
            messagebox.showerror("请检查连接设置",str(exc),parent=self.box)
            return
        for btn in (self.inspect,self.probe):
            btn.state(["disabled"])
        self.status.configure(text="  正在连接…")
        pool = ThreadPoolExecutor(max_workers=1)
        task = pool.submit(connect,login,True) if inspect else pool.submit(exchange,login)
        pool.shutdown(wait=False)
        def poll():
            if not task.done():
                self.box.after(100,poll)
                return
            for btn in (self.inspect,self.probe):
                btn.state(["!disabled"])
            try:
                value = task.result()
                if (self.host.get().strip(),self.port.get().strip())!=(login.host,str(login.port)):
                    raise ValueError("连接地址已改变，请重新核对。")
                if inspect:
                    accepted = messagebox.askyesno("请核对 SSH 主机指纹",
                        f"{login.host}  端口 {login.port}\n{value}\n\n是否与平台或管理员提供的指纹一致？无法确认时请选择否。",
                        default="no",parent=self.box)
                    self.pin.set(value if accepted else "")
                    self.status.configure(text="  指纹已确认" if accepted else "  指纹未确认，尚未发送密码")
                else:
                    self.status.configure(text="  FFT 和反向传播通过 · "+value)
            except Exception as exc:
                self.status.configure(text="  连接未完成")
                messagebox.showerror("SSH 检查未完成",str(exc),parent=self.box)
        poll()
