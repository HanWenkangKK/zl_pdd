import tkinter as tk
from tkinter import messagebox, filedialog, scrolledtext
import asyncio
from playwright.async_api import async_playwright
import os
import sys
import csv
import time
import random
import threading
import pyautogui
import pyperclip
import pygetwindow as gw
from datetime import datetime

class PDDAutomatorV2:
    def __init__(self, root):
        self.root = root
        self.root.title("拼多多后台自动化工具 (采集+处理一体化版)")
        self.root.geometry("700x750")

        # 路径初始化
        if getattr(sys, 'frozen', False):
            self.base_path = os.path.dirname(sys.executable)
        else:
            self.base_path = os.path.dirname(os.path.abspath(__file__))

        # 核心变量
        self.loop = None
        self.is_running = False
        self.coords = {"search": None, "query": None}

        # 配置变量
        self.mhtml_path = tk.StringVar(value=os.path.join(self.base_path, "mhtml_files"))
        self.save_path = tk.StringVar(value=os.path.join(self.base_path, "screenshots"))
        self.target_price = tk.StringVar(value="0.01")

        # 启动后台异步线程 (用于离线处理阶段)
        self.thread = threading.Thread(target=self._start_async_loop, daemon=True)
        self.thread.start()

        self.setup_ui()

    def _start_async_loop(self):
        self.loop = asyncio.new_event_loop()
        asyncio.set_event_loop(self.loop)
        self.loop.run_forever()

    def setup_ui(self):
        # --- 1. 采集配置区 ---
        frame_top = tk.LabelFrame(self.root, text="阶段一：在线采集 (物理模拟)", padx=10, pady=10)
        frame_top.pack(fill="x", padx=10, pady=5)

        tk.Button(frame_top, text="拾取 360 浏览器坐标 (搜索框 & 查询按钮)",
                  command=self.pick_coords, bg="#e3f2fd").grid(row=0, column=0, columnspan=2, sticky="ew", pady=5)

        tk.Label(frame_top, text="MHTML 保存目录:").grid(row=1, column=0, sticky="w")
        tk.Entry(frame_top, textvariable=self.mhtml_path).grid(row=1, column=1, sticky="ew")

        tk.Label(frame_top, text="待查单号 (一行一个):").grid(row=2, column=0, sticky="nw")
        self.sn_input = scrolledtext.ScrolledText(frame_top, height=8, width=50)
        self.sn_input.grid(row=2, column=1, pady=5)

        tk.Button(frame_top, text="开始【查询并保存MHTML】", command=self.start_capture, bg="#c8e6c9").grid(row=3, column=0, columnspan=2, sticky="ew")

        # --- 2. 离线处理区 ---
        frame_bot = tk.LabelFrame(self.root, text="阶段二：离线处理 (Playwright)", padx=10, pady=10)
        frame_bot.pack(fill="x", padx=10, pady=5)

        tk.Label(frame_bot, text="修改价格为:").grid(row=0, column=0, sticky="w")
        tk.Entry(frame_bot, textvariable=self.target_price).grid(row=0, column=1, sticky="ew")

        tk.Label(frame_bot, text="截图保存目录:").grid(row=1, column=0, sticky="w")
        tk.Entry(frame_bot, textvariable=self.save_path).grid(row=1, column=1, sticky="ew")

        tk.Button(frame_bot, text="开始【批量修改并截图】", command=self.start_process, bg="#fff9c4").grid(row=2, column=0, columnspan=2, sticky="ew", pady=10)

        # --- 3. 日志区 ---
        self.log_area = scrolledtext.ScrolledText(self.root, height=10, state='disabled', bg="#f5f5f5")
        self.log_area.pack(fill="both", expand=True, padx=10, pady=5)

    def write_gui_log(self, msg):
        now = datetime.now().strftime('%H:%M:%S')
        self.log_area.configure(state='normal')
        self.log_area.insert(tk.END, f"[{now}] {msg}\n")
        self.log_area.see(tk.END)
        self.log_area.configure(state='disabled')

    # ================= 阶段一：物理模拟采集逻辑 =================
    def pick_coords(self):
        def _pick():
            messagebox.showinfo("提示", "点击确定后，3秒内将鼠标移至【搜索框】并保持不动")
            time.sleep(3)
            self.coords["search"] = pyautogui.position()
            self.write_gui_log(f"已记录搜索框: {self.coords['search']}")

            messagebox.showinfo("提示", "点击确定后，3秒内将鼠标移至【查询按钮】并保持不动")
            time.sleep(3)
            self.coords["query"] = pyautogui.position()
            self.write_gui_log(f"已记录查询按钮: {self.coords['query']}")
            messagebox.showinfo("成功", "坐标拾取完成！")
        threading.Thread(target=_pick, daemon=True).start()

    def start_capture(self):
        if not self.coords["search"]: return messagebox.showwarning("错误", "请先拾取坐标")
        sns = [s.strip() for s in self.sn_input.get("1.0", tk.END).split('\n') if s.strip()]
        if not sns: return

        self.is_running = True
        threading.Thread(target=self.run_capture_loop, args=(sns,), daemon=True).start()

    def run_capture_loop(self, sns):
        # 尝试激活 360 浏览器窗口
        wins = gw.getWindowsWithTitle("拼多多商家后台")
        if wins: wins[0].activate()

        if not os.path.exists(self.mhtml_path.get()): os.makedirs(self.mhtml_path.get())

        for sn in sns:
            if not self.is_running: break
            self.write_gui_log(f"正在查询并保存: {sn}")

            # 1. 查询操作
            pyautogui.click(self.coords["search"])
            pyautogui.hotkey('ctrl', 'a'); pyautogui.press('backspace')
            pyperclip.copy(sn)
            pyautogui.hotkey('ctrl', 'v')
            pyautogui.click(self.coords["query"])

            time.sleep(random.uniform(4, 6)) # 等待页面完全加载

            # 2. 模拟保存 (Ctrl+S)
            pyautogui.hotkey('ctrl', 's')
            time.sleep(2) # 等待弹窗

            # 3. 自动输入文件名并回车
            # 假设你的 360 浏览器另存为窗口默认指向了你想要的位置
            pyperclip.copy(sn)
            pyautogui.hotkey('ctrl', 'v')
            time.sleep(0.5)
            pyautogui.press('enter')

            self.write_gui_log(f"单号 {sn}: MHTML 已发起保存请求")
            time.sleep(random.randint(6, 12)) # 避风控大间隔

    # ================= 阶段二：Playwright 离线处理逻辑 =================
    def start_process(self):
        mhtml_dir = self.mhtml_path.get()
        if not os.path.exists(mhtml_dir): return messagebox.showwarning("错误", "MHTML 目录不存在")

        asyncio.run_coroutine_threadsafe(self.run_offline_task(mhtml_dir), self.loop)

    async def run_offline_task(self, mhtml_dir):
        self.write_gui_log(">>> 开始离线批量处理 <<<")
        report_path = self.init_report()

        async with async_playwright() as p:
            # 离线处理不需要隐藏指纹，但为了格式正确，设置大视口
            browser = await p.chromium.launch(headless=False)
            context = await browser.new_context(viewport={'width': 1920, 'height': 1080})
            page = await context.new_page()

            files = [f for f in os.listdir(mhtml_dir) if f.endswith(".mhtml")]

            for file_name in files:
                sn = file_name.replace(".mhtml", "")
                file_url = f"file:///{os.path.abspath(os.path.join(mhtml_dir, file_name))}"

                try:
                    await page.goto(file_url)
                    # 关键：修改 HTML 内容
                    target_p = self.target_price.get()
                    await page.evaluate(f"""() => {{
                        document.body.innerHTML = document.body.innerHTML.replace(/原价/g, '{target_p}');
                        // 这里可以根据实际需要添加更多的 DOM 操作，比如隐藏收件人
                    }}""")

                    # 截图逻辑 (参考你之前的 container/grandparent 逻辑)
                    shot_path = os.path.join(self.save_path.get(), f"final_{sn}.png")
                    if not os.path.exists(self.save_path.get()): os.makedirs(self.save_path.get())

                    # 尝试寻找订单行容器，如果找不到就全屏截
                    await page.screenshot(path=shot_path)

                    self.write_gui_log(f"单号 {sn}: 离线截图成功")
                    self.log_to_csv(report_path, [sn, "成功", target_p])
                except Exception as e:
                    self.write_gui_log(f"单号 {sn}: 处理失败 - {str(e)}")

            await browser.close()
        self.write_gui_log(">>> 离线任务全部完成 <<<")

    def init_report(self):
        report_path = os.path.join(self.save_path.get(), "离线处理报告.csv")
        if not os.path.exists(self.save_path.get()): os.makedirs(self.save_path.get())
        if not os.path.exists(report_path):
            with open(report_path, 'w', newline='', encoding='utf-8-sig') as f:
                writer = csv.writer(f)
                writer.writerow(['时间', '单号', '修改价格', '状态'])
        return report_path

    def log_to_csv(self, path, data):
        with open(path, 'a', newline='', encoding='utf-8-sig') as f:
            writer = csv.writer(f)
            writer.writerow([datetime.now().strftime('%Y-%m-%d %H:%M:%S')] + data)

if __name__ == "__main__":
    root = tk.Tk()
    app = PDDAutomatorV2(root)
    root.mainloop()