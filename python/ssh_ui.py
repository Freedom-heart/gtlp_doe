"""Session-only SSH settings. Network calls never run on the Tk event loop."""
from concurrent.futures import Future, ThreadPoolExecutor, TimeoutError
from queue import Empty, SimpleQueue
import tkinter as tk
from tkinter import ttk,messagebox,simpledialog
from widgets import card,field,label,row,MUTED,TEAL
from remote import Login,parse_ssh,connect,probe_optimizer


class RemotePanel:
    def __init__(self,parent,busy=lambda:False):
        self.busy = busy
        self.enabled = tk.BooleanVar()
        self.requests = SimpleQueue()
        self.checking = False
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
        field(line,"主机",self.host,25)
        field(line,"端口",self.port,5)
        line = row(body)
        field(line,"用户名",self.user,36)
        label(line,"保留平台用户名中的 @ 和实例名",12,MUTED).pack(side="left")
        line = row(body)
        field(line,"密码",self.password,19).configure(show="●")
        field(line,"Python",self.python,20)
        field(line,"设备",self.device,8)
        line = row(body)
        label(line,"通道",12,MUTED).pack(side="left",padx=(0,6))
        self.transport = ttk.Combobox(line,state="readonly",width=17,
            values=("自动选择","标准 SSH exec","终端 + SFTP"))
        self.transport.current(0)
        self.transport.pack(side="left",padx=(0,10))
        label(line,"python3 自动查找环境，也可填绝对路径",12,MUTED).pack(side="left")
        line = row(body)
        field(line,"主机指纹",self.pin,47)
        self.inspect = ttk.Button(line,text="获取并核对",command=lambda:self.check(True))
        self.inspect.pack(side="left")
        line = row(body)
        self.probe = ttk.Button(line,text="登录并测试计算",command=lambda:self.check(False))
        self.probe.pack(side="left")
        self.status = label(line,"  先与平台核对指纹。密码仅本次会话使用。",12,TEAL,wraplength=535)
        self.status.pack(side="left")
        label(body,"测试用 64 × 64 合成双平面目标，执行 3 步波长扰动优化并核对回传相位。",12,MUTED).pack(anchor="w")
        for var in (self.host,self.port):
            var.trace_add("write",lambda *_:self.pin.set(""))

        for var in (self.host,self.port,self.user):
            var.trace_add("write",lambda *_:self.password.set(""))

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

    def request_stage(self,text):
        # The SSH worker waits here. Only the Tk thread ever creates dialogs.
        reply = Future()
        self.requests.put((text,reply))
        try:
            return reply.result(timeout=90)
        except TimeoutError:
            reply.cancel()
            raise TimeoutError("等待后续认证超时，未发送后续口令。") from None

    def poll_stage(self,cancel=None):
        try:
            text,reply = self.requests.get_nowait()
        except Empty:
            return
        if not reply.set_running_or_notify_cancel():
            return

        def ready():
            return self.enabled.get() and not (cancel and cancel.is_set())

        try:
            answer = simpledialog.askstring("SSH 后续认证",text+"\n请在 90 秒内完成。",show="●",
                                            parent=self.box.winfo_toplevel()) if ready() else None
            reply.set_result(answer if ready() else None)
        except Exception as exc:
            reply.set_exception(exc)

    def login(self,inspect=False):
        if self.checking:
            raise ValueError("请等待当前 SSH 检查结束。")
        login = Login(self.host.get().strip(),int(self.port.get()),self.user.get().strip(),
                      "" if inspect else self.password.get(),self.pin.get().strip(),
                      self.python.get().strip(),self.device.get().strip(),
                      continuation=None if inspect else self.request_stage,
                      transport=("auto","exec","terminal")[self.transport.current()])
        if not inspect and (not login.password or not login.fingerprint):
            raise ValueError("请核对 SSH 主机指纹并填写密码。")
        return login

    def check(self,inspect):
        if self.checking:
            return
        if self.busy():
            self.status.configure(text="  请在当前计算结束后测试连接。")
            return
        try:
            login = self.login(inspect)
        except ValueError as exc:
            messagebox.showerror("请检查连接设置",str(exc),parent=self.box)
            return
        for btn in (self.inspect,self.probe):
            btn.state(["disabled"])
        self.checking = True
        self.status.configure(text="  正在核对主机…" if inspect else "  正在登录并运行三步远程优化…")
        pool = ThreadPoolExecutor(max_workers=1)
        task = pool.submit(connect,login,True) if inspect else pool.submit(probe_optimizer,login)
        pool.shutdown(wait=False)
        def poll():
            self.poll_stage()
            if not task.done():
                self.box.after(100,poll)
                return
            self.checking = False
            for btn in (self.inspect,self.probe):
                btn.state(["!disabled"])
            try:
                value = task.result()
                if (self.host.get().strip(),self.port.get().strip())!=(login.host,str(login.port)):
                    raise ValueError("连接地址已改变，请重新核对。")
                if not inspect and (self.user.get().strip(),self.python.get().strip(),self.device.get().strip(),
                        ("auto","exec","terminal")[self.transport.current()])!=(
                        login.user,login.python,login.device,login.transport):
                    raise ValueError("测试期间连接设置已变更，请重新测试当前环境。")
                if inspect:
                    accepted = messagebox.askyesno("请核对 SSH 主机指纹",
                        f"{login.host}  端口 {login.port}\n{value}\n\n是否与平台或管理员提供的指纹一致？无法确认时请选择否。",
                        default="no",parent=self.box)
                    self.pin.set(value if accepted else "")
                    self.status.configure(text="  指纹已确认" if accepted else "  指纹未确认，尚未发送密码")
                else:
                    self.status.configure(text="  FFT、优化、预览、相位回传复算通过 · "+value)
            except InterruptedError:
                self.status.configure(text="  已取消后续认证，未再次发送密码。")
            except Exception as exc:
                self.status.configure(text="  连接未完成")
                messagebox.showerror("SSH 检查未完成",str(exc),parent=self.box)
        poll()
