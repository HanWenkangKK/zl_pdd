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

class PDDAutomatorV3:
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

        # 启动后台异步线程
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

        tk.Button(frame_top, text="第一步：拾取 360 浏览器坐标",
                  command=self.pick_coords, bg="#e3f2fd").grid(row=0, column=0, columnspan=2, sticky="ew", pady=5)

        tk.Label(frame_top, text="MHTML 保存目录:").grid(row=1, column=0, sticky="w")
        tk.Entry(frame_top, textvariable=self.mhtml_path).grid(row=1, column=1, sticky="ew")

        tk.Label(frame_top, text="待查单号 (一行一个):").grid(row=2, column=0, sticky="nw")
        self.sn_input = scrolledtext.ScrolledText(frame_top, height=8, width=50)
        self.sn_input.grid(row=2, column=1, pady=5)

        self.btn_capture = tk.Button(frame_top, text="开始【查询并保存MHTML】", command=self.start_capture, bg="#c8e6c9")
        self.btn_capture.grid(row=3, column=0, columnspan=2, sticky="ew")

        # --- 2. 离线处理区 ---
        frame_bot = tk.LabelFrame(self.root, text="阶段二：离线处理 (Playwright)", padx=10, pady=10)
        frame_bot.pack(fill="x", padx=10, pady=5)

        tk.Label(frame_bot, text="修改价格为:").grid(row=0, column=0, sticky="w")
        tk.Entry(frame_bot, textvariable=self.target_price).grid(row=0, column=1, sticky="ew")

        tk.Label(frame_bot, text="截图保存目录:").grid(row=1, column=0, sticky="w")
        tk.Entry(frame_bot, textvariable=self.save_path).grid(row=1, column=1, sticky="ew")

        self.btn_process = tk.Button(frame_bot, text="开始【批量修改并截图】", command=self.start_process, bg="#fff9c4")
        self.btn_process.grid(row=2, column=0, columnspan=2, sticky="ew", pady=10)

        # --- 3. 日志区 ---
        self.log_area = scrolledtext.ScrolledText(self.root, height=10, state='disabled', bg="#f5f5f5")
        self.log_area.pack(fill="both", expand=True, padx=10, pady=5)

    def write_gui_log(self, msg):
        now = datetime.now().strftime('%H:%M:%S')
        self.log_area.configure(state='normal')
        self.log_area.insert(tk.END, f"[{now}] {msg}\n")
        self.log_area.see(tk.END)
        self.log_area.configure(state='disabled')

    # ================= 阶段一：采集逻辑 =================
    def pick_coords(self):
        def _pick():
            messagebox.showinfo("拾取指引", "点击确定后，3秒内将鼠标移至【搜索框】并保持不动")
            time.sleep(3)
            self.coords["search"] = pyautogui.position()
            self.write_gui_log(f"已记录搜索框坐标: {self.coords['search']}")

            messagebox.showinfo("拾取指引", "点击确定后，3秒内将鼠标移至【查询按钮】并保持不动")
            time.sleep(3)
            self.coords["query"] = pyautogui.position()
            self.write_gui_log(f"已记录查询按钮坐标: {self.coords['query']}")
            messagebox.showinfo("成功", "所有必要坐标拾取完成！")
        threading.Thread(target=_pick, daemon=True).start()

    def start_capture(self):
        if not self.coords["search"] or not self.coords["query"]:
            return messagebox.showwarning("提示", "请先完成坐标拾取！")

        sns = [s.strip() for s in self.sn_input.get("1.0", tk.END).split('\n') if s.strip()]
        if not sns:
            return messagebox.showwarning("提示", "请输入待查单号！")

        self.btn_capture.config(state="disabled", text="任务运行中...")
        self.is_running = True
        threading.Thread(target=self.run_capture_loop, args=(sns,), daemon=True).start()

    def run_capture_loop(self, sns):
        try:
            if not os.path.exists(self.mhtml_path.get()): os.makedirs(self.mhtml_path.get())

            total = len(sns)
            for idx, sn in enumerate(sns):
                if not self.is_running: break
                self.write_gui_log(f"({idx+1}/{total}) 正在处理: {sn}")

                # 1. 模拟输入与点击
                pyautogui.click(self.coords["search"])
                pyautogui.hotkey('ctrl', 'a'); pyautogui.press('backspace')
                pyperclip.copy(sn)
                pyautogui.hotkey('ctrl', 'v')
                pyautogui.click(self.coords["query"])

                time.sleep(random.uniform(1.5, 2.0)) # 等待加载

                # 2. 模拟 Ctrl+S
                pyautogui.hotkey('ctrl', 's')
                time.sleep(1.5)

                # 3. 自动输入单号作为文件名
                pyperclip.copy(sn)
                pyautogui.hotkey('ctrl', 'v')
                time.sleep(0.5)
                pyautogui.press('enter')

                self.write_gui_log(f"单号 {sn}: 保存指令已发送")
                time.sleep(random.randint(5, 8)) # 避风控

            self.write_gui_log(">>> 采集任务全部完成 <<<")
            self.root.after(0, lambda: messagebox.showinfo("任务完成", f"已完成 {total} 个单号的 MHTML 采集保存！"))

        finally:
            self.is_running = False
            self.root.after(0, lambda: self.btn_capture.config(state="normal", text="开始【查询并保存MHTML】"))

    # ================= 阶段二：离线处理逻辑 =================
    def start_process(self):
        mhtml_dir = self.mhtml_path.get()
        if not os.path.exists(mhtml_dir):
            return messagebox.showwarning("错误", "MHTML 目录不存在，请先执行采集任务。")

        self.btn_process.config(state="disabled", text="离线处理中...")
        asyncio.run_coroutine_threadsafe(self.run_offline_task(mhtml_dir), self.loop)

    async def run_offline_task(self, mhtml_dir):
        report_path = self.init_report()
        files = [f for f in os.listdir(mhtml_dir) if f.endswith(".mhtml")]
        total = len(files)

        if total == 0:
            self.write_gui_log("文件夹内没有找到 .mhtml 文件")
            self.root.after(0, lambda: self.btn_process.config(state="normal", text="开始【批量修改并截图】"))
            return

        async with async_playwright() as p:
            browser = await p.chromium.launch(headless=False) # 设为 False 方便朋友查看过程
            context = await browser.new_context(viewport={'width': 1920, 'height': 1080})
            page = await context.new_page()

            for idx, file_name in enumerate(files):
                sn = file_name.replace(".mhtml", "")
                file_url = f"file:///{os.path.abspath(os.path.join(mhtml_dir, file_name))}"

                try:
                    await page.goto(file_url)
                    target_p = self.target_price.get()

                    # 修改 HTML 文字逻辑
                    await page.evaluate(f"document.body.innerHTML = document.body.innerHTML.replace(/原价/g, '{target_p}')")

                    shot_path = os.path.join(self.save_path.get(), f"final_{sn}.png")
                    if not os.path.exists(self.save_path.get()): os.makedirs(self.save_path.get())

                    await page.screenshot(path=shot_path)
                    self.write_gui_log(f"({idx+1}/{total}) 处理成功: {sn}")
                    self.log_to_csv(report_path, [sn, "成功", target_p])
                except Exception as e:
                    self.write_gui_log(f"单号 {sn}: 截图异常 - {str(e)}")

            await browser.close()

        self.write_gui_log(">>> 离线处理全部完成 <<<")
        self.root.after(0, lambda: self.btn_process.config(state="normal", text="开始【批量修改并截图】"))
        self.root.after(0, lambda: messagebox.showinfo("离线任务完成", f"已处理 {total} 张截图，请查看 screenshots 文件夹。"))

    def init_report(self):
        report_path = os.path.join(self.save_path.get(), "离线截图报告.csv")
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
    app = PDDAutomatorV3(root)
    root.mainloop()