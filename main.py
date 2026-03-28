import tkinter as tk
from tkinter import messagebox, filedialog
import asyncio
from playwright.async_api import async_playwright
import re
import os
import sys
import csv
from datetime import datetime
import threading
import random  # 在文件顶部导入

class PDDAutomator:
    def __init__(self, root):
        self.root = root
        self.root.title("拼多多后台自动化工具")
        self.root.geometry("600x650")

        # 路径初始化
        if getattr(sys, 'frozen', False):
            self.base_path = os.path.dirname(sys.executable)
        else:
            self.base_path = os.path.dirname(os.path.abspath(__file__))

        # 核心变量
        self.pw = None
        self.context = None
        self.page = None
        self.loop = None  # 唯一的事件循环
        self.save_path = tk.StringVar(value=os.path.join(self.base_path, "screenshots"))

        # 启动后台异步线程
        self.thread = threading.Thread(target=self._start_async_loop, daemon=True)
        self.thread.start()

        self.setup_ui()

    def _start_async_loop(self):
        """在独立线程中启动一个永远运行的事件循环"""
        self.loop = asyncio.new_event_loop()
        asyncio.set_event_loop(self.loop)
        self.loop.run_forever()

    def setup_ui(self):
        tk.Label(self.root, text="截图保存路径:").pack(pady=5)
        path_frame = tk.Frame(self.root)
        path_frame.pack()
        tk.Entry(path_frame, textvariable=self.save_path, width=50).pack(side=tk.LEFT)
        tk.Button(path_frame, text="浏览", command=self.select_path).pack(side=tk.LEFT)

        tk.Label(self.root, text="粘贴快递单号 (每行一个):").pack(pady=5)
        self.order_input = tk.Text(self.root, height=12, width=70)
        self.order_input.pack(pady=5)

        btn_frame = tk.Frame(self.root)
        btn_frame.pack(pady=10)
        tk.Button(btn_frame, text="1. 启动并登录浏览器", command=self.launch_browser, bg="#e1f5fe", height=2).pack(side=tk.LEFT, padx=10)
        tk.Button(btn_frame, text="2. 开始自动化任务", command=self.start_task, bg="#c8e6c9", height=2).pack(side=tk.LEFT, padx=10)

        tk.Label(self.root, text="执行记录:").pack(pady=2)
        self.log_display = tk.Text(self.root, height=10, width=70, state=tk.DISABLED, bg="#f5f5f5")
        self.log_display.pack(pady=5)

    def select_path(self):
        path = filedialog.askdirectory()
        if path: self.save_path.set(path)

    def write_gui_log(self, message):
        self.root.after(0, self._update_log, message)

    def _update_log(self, message):
        self.log_display.config(state=tk.NORMAL)
        self.log_display.insert(tk.END, f"[{datetime.now().strftime('%H:%M:%S')}] {message}\n")
        self.log_display.see(tk.END)
        self.log_display.config(state=tk.DISABLED)

    def launch_browser(self):
        asyncio.run_coroutine_threadsafe(self._open_pdd(), self.loop)

    async def _open_pdd(self):
        try:
            if not self.pw:
                self.pw = await async_playwright().start()

            browser_exe = os.path.join(self.base_path, "chrome", "chrome.exe")
            launch_kwargs = {"headless": False, "args": ['--start-maximized']}
            if os.path.exists(browser_exe):
                launch_kwargs["executable_path"] = browser_exe
                self.write_gui_log("识别到内置浏览器")

            if self.context:
                await self.context.close()

            self.context = await self.pw.chromium.launch_persistent_context(
                user_data_dir=os.path.join(self.base_path, "pdd_session"),
                # 添加以下这一行，移除自动化特征
                ignore_default_args=["--enable-automation"],
                viewport={'width': 1920, 'height': 1080},
                **launch_kwargs
            )
            self.page = await self.context.new_page()
            await self.page.goto("https://mms.pinduoduo.com/orders/list")
            self.write_gui_log("浏览器已就绪，请登录后进入订单列表页")
        except Exception as e:
            self.write_gui_log(f"启动失败: {str(e)}")

    def start_task(self):
        if not self.page:
            messagebox.showerror("错误", "请先执行步骤1启动浏览器")
            return
        raw = self.order_input.get("1.0", tk.END).strip()
        if not raw: return

        waybills = [s.strip() for s in raw.split('\n') if s.strip()]
        asyncio.run_coroutine_threadsafe(self.execute_logic(waybills), self.loop)

    async def execute_logic(self, waybills):
        report_path = self.init_report()
        self.write_gui_log(f"开始处理 {len(waybills)} 个单号...")

        for sn in waybills:
            try:
                if self.page.is_closed():
                    self.write_gui_log("浏览器已关闭，停止任务")
                    break

                # 搜索
                # 1. 搜索前的随机等待 (1-2秒)
                await self.page.wait_for_timeout(random.randint(1000, 2000))
                self.write_gui_log(f"随机等待1到2秒")
                input_selector = 'input[placeholder*="快递单号"]'
                await self.page.fill(input_selector, "")
                await self.page.type(input_selector, sn, delay=random.randint(50, 150))

                # 找到搜索按钮并点击，而不是只按回车
                search_btn = await self.page.query_selector('button:has-text("查询")')
                if search_btn:
                    # 模拟鼠标移动到按钮上
                    box = await search_btn.bounding_box()
                    await self.page.mouse.move(box['x'] + box['width']/2, box['y'] + box['height']/2)
                    await search_btn.click()

                # await self.page.keyboard.press("Enter")

                # 2. 搜索后的等待 (1.5-3秒)
                await self.page.wait_for_timeout(random.randint(1500, 3000))

                try:
                    await self.page.wait_for_selector('a._list-goodsName', timeout=8000)
                except:
                    self.write_gui_log(f"单号 {sn}: 搜不到结果")
                    self.log_to_csv(report_path, [sn, "-", "-", "失败", "未搜到结果"])
                    continue

                # --- 严谨匹配逻辑 ---
                goods_name = await self.page.inner_text('a._list-goodsName')
                weight_match = re.search(r'(\d+)斤', goods_name)

                if not weight_match:
                    self.write_gui_log(f"单号 {sn}: 标题未匹配到'斤'，跳过处理")
                    self.log_to_csv(report_path, [sn, "无", "-", "跳过", "标题无斤数关键词"])
                    continue

                # 匹配成功，提取重量
                weight = int(weight_match.group(1))
                final_price = "10.80" if weight <= 2 else "{:.2f}".format(10.80 + (weight - 2) * 2.0)

                # 修改显示
                await self.page.evaluate(f"""(p) => {{
                    document.querySelectorAll('td').forEach(td => {{
                        if (/^\\d+\\.\\d{{2}}$/.test(td.innerText.trim())) td.innerText = p;
                    }});
                    document.querySelectorAll('.outerWrapper-d9019-2-2-9021').forEach(div => div.innerText = p);
                }}""", final_price)

                # 截图逻辑升级
                # 等待半秒确保JS修改在截屏前渲染完成
                await self.page.wait_for_timeout(500)

                # 定位行，然后寻找最近的 table 元素以包含表头
                row = await self.page.query_selector('tr:has(a._list-goodsName)')
                shot_path = os.path.join(self.save_path.get(), f"{sn}.png")

                if row:
                    # 2. 向上寻找父元素以扩大范围
                    # 使用 XPath 的 .. 表示上一级。往上找 3 层通常能包住表头和边框
                    container = await row.query_selector('xpath=./..') # 第一层父级 (tbody)
                    if container:
                        grandparent = await container.query_selector('xpath=./..') # 第二层父级 (table)
                        if grandparent:
                            # 最终在“祖父”级别截图，范围会比单行大得多，通常能带上表头
                            await grandparent.screenshot(path=shot_path)
                            self.write_gui_log(f"单号 {sn}: 成功")
                        else:
                            await container.screenshot(path=shot_path)
                    else:
                        await row.screenshot(path=shot_path)
                else:
                    self.write_gui_log(f"单号 {sn}: 截图失败 (找不到行)")

            except Exception as e:
                self.write_gui_log(f"单号 {sn}: 异常 - {str(e)}")
                self.log_to_csv(report_path, [sn, "-", "-", "异常", str(e)])

            # 3. 处理完一个单号后的大休息 (3-6秒)
            await self.page.wait_for_timeout(random.randint(3000, 6000))

        self.write_gui_log(">>> 任务全部完成 <<<")

    def init_report(self):
        report_path = os.path.join(self.save_path.get(), "处理结果报告.csv")
        if not os.path.exists(self.save_path.get()): os.makedirs(self.save_path.get())
        if not os.path.exists(report_path):
            with open(report_path, 'w', newline='', encoding='utf-8-sig') as f:
                writer = csv.writer(f)
                writer.writerow(['时间', '单号', '匹配重量', '修改价格', '状态', '备注'])
        return report_path

    def log_to_csv(self, report_path, data):
        with open(report_path, 'a', newline='', encoding='utf-8-sig') as f:
            writer = csv.writer(f)
            writer.writerow([datetime.now().strftime("%Y-%m-%d %H:%M:%S")] + data)

if __name__ == "__main__":
    root = tk.Tk()
    app = PDDAutomator(root)
    root.mainloop()