import tkinter as tk
from tkinter import messagebox, filedialog, scrolledtext
import asyncio
from playwright.async_api import async_playwright
import re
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

class PDDAutomatorV4:
    def __init__(self, root):
        self.root = root
        self.root.title("拼多多后台自动化工具 (离线处理增强版)")
        self.root.geometry("750x800")

        # 路径初始化
        if getattr(sys, 'frozen', False):
            self.base_path = os.path.dirname(sys.executable)
        else:
            self.base_path = os.path.dirname(os.path.abspath(__file__))

        # 核心变量
        self.loop = None
        self.is_running = False
        self.coords = {"search": None, "query": None}

        # 配置变量 (全部通过 StringVar 管理，方便界面同步)
        self.mhtml_path = tk.StringVar(value=os.path.join(self.base_path, "mhtml_files"))
        self.save_path = tk.StringVar(value=os.path.join(self.base_path, "screenshots"))

        # 启动后台异步线程
        self.thread = threading.Thread(target=self._start_async_loop, daemon=True)
        self.thread.start()

        self.setup_ui()

    def _start_async_loop(self):
        self.loop = asyncio.new_event_loop()
        asyncio.set_event_loop(self.loop)
        self.loop.run_forever()

    def setup_ui(self):
        # --- 阶段一：在线采集 (物理模拟) ---
        frame_top = tk.LabelFrame(self.root, text="阶段一：在线保存 MHTML (使用360浏览器)", padx=10, pady=10)
        frame_top.pack(fill="x", padx=10, pady=5)

        tk.Button(frame_top, text="1. 拾取浏览器坐标 (搜索框 & 查询按钮)",
                  command=self.pick_coords, bg="#e3f2fd").pack(fill="x", pady=5)

        tk.Label(frame_top, text="待查单号 (一行一个):").pack(anchor="w")
        self.sn_input = scrolledtext.ScrolledText(frame_top, height=8)
        self.sn_input.pack(fill="x", pady=5)

        self.btn_capture = tk.Button(frame_top, text="开始自动查询并保存", command=self.start_capture, bg="#c8e6c9")
        self.btn_capture.pack(fill="x")

        # --- 阶段二：离线处理 (Playwright) ---
        frame_bot = tk.LabelFrame(self.root, text="阶段二：批量处理 MHTML (Playwright)", padx=10, pady=10)
        frame_bot.pack(fill="x", padx=10, pady=5)

        # MHTML 读取路径
        tk.Label(frame_bot, text="MHTML 文件所在目录:").pack(anchor="w")
        path_mhtml_f = tk.Frame(frame_bot)
        path_mhtml_f.pack(fill="x")
        tk.Entry(path_mhtml_f, textvariable=self.mhtml_path).pack(side=tk.LEFT, fill="x", expand=True)
        tk.Button(path_mhtml_f, text="浏览", command=lambda: self.select_dir(self.mhtml_path)).pack(side=tk.LEFT)

        # 截图保存路径
        tk.Label(frame_bot, text="截图保存目录:").pack(anchor="w", pady=(5,0))
        path_save_f = tk.Frame(frame_bot)
        path_save_f.pack(fill="x")
        tk.Entry(path_save_f, textvariable=self.save_path).pack(side=tk.LEFT, fill="x", expand=True)
        tk.Button(path_save_f, text="浏览", command=lambda: self.select_dir(self.save_path)).pack(side=tk.LEFT)

        self.btn_process = tk.Button(frame_bot, text="开始【修改价格+计算重量+截图】",
                                     command=self.start_process, bg="#fff9c4", height=2)
        self.btn_process.pack(fill="x", pady=10)

        # --- 日志显示 ---
        self.log_area = scrolledtext.ScrolledText(self.root, height=10, state='disabled', bg="#f5f5f5")
        self.log_area.pack(fill="both", expand=True, padx=10, pady=5)

    def select_dir(self, var):
        path = filedialog.askdirectory()
        if path: var.set(path)

    def write_gui_log(self, msg):
        now = datetime.now().strftime('%H:%M:%S')
        self.log_area.configure(state='normal')
        self.log_area.insert(tk.END, f"[{now}] {msg}\n")
        self.log_area.see(tk.END)
        self.log_area.configure(state='disabled')

    # ================= 阶段一：采集逻辑 =================
    def pick_coords(self):
        def _pick():
            messagebox.showinfo("指引", "点击确定后，3秒内将鼠标移至【搜索框】")
            time.sleep(3)
            self.coords["search"] = pyautogui.position()
            messagebox.showinfo("指引", "已记录。3秒内将鼠标移至【查询按钮】")
            time.sleep(3)
            self.coords["query"] = pyautogui.position()
            messagebox.showinfo("成功", "坐标拾取完成！")
            self.write_gui_log("坐标拾取成功。")
        threading.Thread(target=_pick, daemon=True).start()

    def start_capture(self):
        if not self.coords["search"]: return messagebox.showwarning("错误", "请先拾取坐标")
        sns = [s.strip() for s in self.sn_input.get("1.0", tk.END).split('\n') if s.strip()]
        if not sns: return
        self.btn_capture.config(state="disabled")
        threading.Thread(target=self.run_capture_loop, args=(sns,), daemon=True).start()

    def run_capture_loop(self, sns):
        try:
            wins = gw.getWindowsWithTitle("拼多多商家后台")
            if wins: wins[0].activate()

            for sn in sns:
                pyautogui.click(self.coords["search"])
                pyautogui.hotkey('ctrl', 'a'); pyautogui.press('backspace')
                pyperclip.copy(sn)
                pyautogui.hotkey('ctrl', 'v')
                pyautogui.click(self.coords["query"])
                time.sleep(random.uniform(4, 6))

                # 保存 MHTML
                pyautogui.hotkey('ctrl', 's')
                time.sleep(2)
                pyperclip.copy(sn)
                pyautogui.hotkey('ctrl', 'v')
                time.sleep(0.5)
                pyautogui.press('enter')

                self.write_gui_log(f"单号 {sn}: 已发起保存请求")
                time.sleep(random.randint(5, 8))

            self.root.after(0, lambda: messagebox.showinfo("完成", "所有单号查询及保存指令已完成！"))
        finally:
            self.root.after(0, lambda: self.btn_capture.config(state="normal"))

    # ================= 阶段二：离线处理 (Playwright) =================
    def start_process(self):
        mhtml_dir = self.mhtml_path.get()
        if not os.path.exists(mhtml_dir): return messagebox.showwarning("错误", "MHTML 目录不存在")
        self.btn_process.config(state="disabled")
        asyncio.run_coroutine_threadsafe(self.run_offline_task(mhtml_dir), self.loop)

    async def run_offline_task(self, mhtml_dir):
        report_path = self.init_report()
        files = [f for f in os.listdir(mhtml_dir) if f.endswith(".mhtml")]

        async with async_playwright() as p:
            # --- 找回内置浏览器路径逻辑 ---
            browser_exe = os.path.join(self.base_path, "chrome", "chrome.exe")
            launch_kwargs = {
                "headless": False,
                "args": [
                    '--start-maximized',
                    '--no-sandbox',
                    '--disable-setuid-sandbox',
                    '--disable-blink-features=AutomationControlled'
                ]
            }

            # 如果存在内置浏览器则使用，否则尝试调取系统默认（增加兼容性）
            if os.path.exists(browser_exe):
                launch_kwargs["executable_path"] = browser_exe
                self.write_gui_log("使用内置浏览器处理离线文件...")
            else:
                self.write_gui_log("未找到内置浏览器，尝试调用系统环境...")

            # 启动浏览器
            browser = await p.chromium.launch(**launch_kwargs)
            # --------------------------
            context = await browser.new_context(viewport={'width': 1920, 'height': 1080})
            page = await context.new_page()

            for file_name in files:
                sn = file_name.replace(".mhtml", "")
                file_url = f"file:///{os.path.abspath(os.path.join(mhtml_dir, file_name))}"

                try:
                    await page.goto(file_url)
                    await page.wait_for_timeout(500) # 等待渲染

                    # --- 优化后的识别逻辑 ---
                    # 1. 找到订单行
                    row = await page.query_selector('tr:has(a._list-goodsName)')

                    if row:
                        # 获取整行的文本内容（包含标题、规格、价格等所有文字）
                        full_text = await row.inner_text()

                        # 在全文中匹配“XX斤”
                        weight_match = re.search(r'(\d+)斤', full_text)

                        if weight_match:
                            weight = int(weight_match.group(1))
                            # 阶梯计费逻辑
                            final_price = "10.80" if weight <= 2 else "{:.2f}".format(10.80 + (weight - 2) * 2.0)

                            # 修改价格显示
                            await page.evaluate(f"""(p) => {{
                                // 修改所有符合价格格式的单元格
                                document.querySelectorAll('td').forEach(td => {{
                                    if (/^\\d+\\.\\d{{2}}$/.test(td.innerText.trim())) td.innerText = p;
                                }});
                                // 修改特定样式的价格容器
                                document.querySelectorAll('div[class*=\"outerWrapper\"]').forEach(div => {{
                                    if (/^\\d+\\.\\d{{2}}$/.test(div.innerText.trim())) div.innerText = p;
                                }});
                            }}""", final_price)

                            # 截图逻辑 (保持祖父级截图，确保带表头)
                            shot_path = os.path.join(self.save_path.get(), f"{sn}.png")
                            container = await row.query_selector('xpath=./..') # tbody
                            grandparent = await container.query_selector('xpath=./..') if container else None # table
                            target = grandparent if grandparent else (container if container else row)

                            await target.screenshot(path=shot_path)
                            self.write_gui_log(f"单号 {sn}: 匹配成功 ({weight}斤 -> {final_price}元)")
                            self.log_to_csv(report_path, [sn, weight, final_price, "成功"])
                        else:
                            self.write_gui_log(f"单号 {sn}: 未在标题或规格中找到'斤'，跳过")
                            self.log_to_csv(report_path, [sn, "-", "-", "跳过"])
                    else:
                        self.write_gui_log(f"单号 {sn}: 页面未识别到订单行结构")

                except Exception as e:
                    self.write_gui_log(f"单号 {sn}: 处理异常 - {str(e)}")
            await browser.close()

        self.root.after(0, lambda: self.btn_process.config(state="normal"))
        self.root.after(0, lambda: messagebox.showinfo("处理完成", "离线修改及截图任务已全部结束！"))

    def init_report(self):
        report_path = os.path.join(self.save_path.get(), "处理结果报告.csv")
        if not os.path.exists(self.save_path.get()): os.makedirs(self.save_path.get())
        if not os.path.exists(report_path):
            with open(report_path, 'w', newline='', encoding='utf-8-sig') as f:
                writer = csv.writer(f)
                writer.writerow(['时间', '单号', '匹配重量', '修改价格', '状态'])
        return report_path

    def log_to_csv(self, path, data):
        with open(path, 'a', newline='', encoding='utf-8-sig') as f:
            writer = csv.writer(f)
            writer.writerow([datetime.now().strftime('%Y-%m-%d %H:%M:%S')] + data)

if __name__ == "__main__":
    root = tk.Tk()
    app = PDDAutomatorV4(root)
    root.mainloop()