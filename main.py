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

class PDDAutomator:
    def __init__(self, root):
        self.root = root
        self.root.title("拼多多后台自动化工具")
        self.root.geometry("600x650")

        # --- 路径及变量初始化 ---
        if getattr(sys, 'frozen', False):
            self.base_path = os.path.dirname(sys.executable)
        else:
            self.base_path = os.path.dirname(os.path.abspath(__file__))

        # 核心变量预设 (修复 AttributeError)
        self.pw = None
        self.context = None
        self.page = None
        self.waybill_list = []
        self.save_path = tk.StringVar(value=os.path.join(self.base_path, "screenshots"))

        self.setup_ui()

    def setup_ui(self):
        # 1. 保存路径
        tk.Label(self.root, text="截图保存路径:").pack(pady=5)
        path_frame = tk.Frame(self.root)
        path_frame.pack()
        tk.Entry(path_frame, textvariable=self.save_path, width=50).pack(side=tk.LEFT)
        tk.Button(path_frame, text="浏览", command=self.select_path).pack(side=tk.LEFT)

        # 2. 快递单号输入
        tk.Label(self.root, text="粘贴快递单号 (每行一个):").pack(pady=5)
        self.order_input = tk.Text(self.root, height=12, width=70)
        self.order_input.pack(pady=5)

        # 3. 控制按钮
        btn_frame = tk.Frame(self.root)
        btn_frame.pack(pady=10)
        tk.Button(btn_frame, text="1. 启动并登录浏览器", command=self.launch_browser, bg="#e1f5fe", height=2).pack(side=tk.LEFT, padx=10)
        tk.Button(btn_frame, text="2. 开始自动化任务", command=self.start_task, bg="#c8e6c9", height=2).pack(side=tk.LEFT, padx=10)

        # 4. 实时日志状态栏
        tk.Label(self.root, text="执行记录 (失败单号会记录在报告中):").pack(pady=2)
        self.log_display = tk.Text(self.root, height=10, width=70, state=tk.DISABLED, bg="#f5f5f5")
        self.log_display.pack(pady=5)

    def select_path(self):
        path = filedialog.askdirectory()
        if path: self.save_path.set(path)

    def write_gui_log(self, message):
        self.log_display.config(state=tk.NORMAL)
        self.log_display.insert(tk.END, f"[{datetime.now().strftime('%H:%M:%S')}] {message}\n")
        self.log_display.see(tk.END)
        self.log_display.config(state=tk.DISABLED)

    def init_report(self):
        report_path = os.path.join(self.save_path.get(), "处理结果报告.csv")
        if not os.path.exists(self.save_path.get()):
            os.makedirs(self.save_path.get())
        if not os.path.exists(report_path):
            with open(report_path, 'w', newline='', encoding='utf-8-sig') as f:
                writer = csv.writer(f)
                writer.writerow(['时间', '单号', '匹配重量', '修改价格', '状态', '备注'])
        return report_path

    def log_to_csv(self, report_path, data):
        with open(report_path, 'a', newline='', encoding='utf-8-sig') as f:
            writer = csv.writer(f)
            writer.writerow([datetime.now().strftime("%Y-%m-%d %H:%M:%S")] + data)

    def launch_browser(self):
        # 使用单独线程启动 Playwright，避免阻塞 Tkinter
        threading.Thread(target=self._run_async_launch, daemon=True).start()

    def _run_async_launch(self):
        asyncio.run(self._open_pdd())

    async def _open_pdd(self):
        try:
            if self.pw is None:
                self.pw = await async_playwright().start()

            # 浏览器路径指向打包目录下的 chrome 文件夹
            browser_exe = os.path.join(self.base_path, "chrome", "chrome.exe")

            launch_kwargs = {"headless": False, "args": ['--start-maximized']}
            if os.path.exists(browser_exe):
                launch_kwargs["executable_path"] = browser_exe
                self.write_gui_log(f"已找到内置浏览器: {browser_exe}")
            else:
                self.write_gui_log("警告: 未找到内置浏览器，尝试系统路径...")

            self.context = await self.pw.chromium.launch_persistent_context(
                user_data_dir=os.path.join(self.base_path, "pdd_session"),
                **launch_kwargs
            )
            self.page = await self.context.new_page()
            await self.page.goto("https://mms.pinduoduo.com/orders/list")
            self.write_gui_log("浏览器已开启，请先完成登录，然后确保停留在订单列表页。")
        except Exception as e:
            self.write_gui_log(f"启动失败: {str(e)}")

    def start_task(self):
        # 预检：防止 NoneType 错误
        if not self.page:
            messagebox.showerror("错误", "请先执行步骤1启动浏览器并登录")
            return

        raw = self.order_input.get("1.0", tk.END).strip()
        if not raw:
            messagebox.showwarning("提示", "请输入快递单号")
            return

        self.waybill_list = [s.strip() for s in raw.split('\n') if s.strip()]
        threading.Thread(target=self._run_async_task, daemon=True).start()

    def _run_async_task(self):
        asyncio.run(self.execute_logic())

    async def execute_logic(self):
        # 任务开始前的二次检查
        if self.page.is_closed():
            self.write_gui_log("错误: 浏览器已关闭，请重新启动")
            return

        report_path = self.init_report()
        self.write_gui_log(f"开始处理 {len(self.waybill_list)} 个单号...")

        for sn in self.waybill_list:
            try:
                # 1. 快递单号搜索
                input_selector = 'input[placeholder="请输入完整快递单号"]'
                # 兼容性处理：如果拼多多微调了 placeholder
                if not await self.page.query_selector(input_selector):
                    input_selector = 'input[placeholder*="快递单号"]'

                await self.page.fill(input_selector, "")
                await self.page.fill(input_selector, sn)
                await self.page.keyboard.press("Enter")

                # 2. 等待商品信息渲染
                try:
                    await self.page.wait_for_selector('a._list-goodsName', timeout=8000)
                except:
                    self.write_gui_log(f"单号 {sn}: 搜不到结果或加载超时")
                    self.log_to_csv(report_path, [sn, "-", "-", "失败", "未搜到结果"])
                    continue

                # 3. 计算价格
                goods_name = await self.page.inner_text('a._list-goodsName')
                weight_match = re.search(r'(\d+)斤', goods_name)
                weight = int(weight_match.group(1)) if weight_match else 2
                final_price = "10.80" if weight <= 2 else "{:.2f}".format(10.80 + (weight - 2) * 2.0)

                # 4. 注入 JS 修改价格显示
                await self.page.evaluate(f"""
                    (price) => {{
                        document.querySelectorAll('td').forEach(td => {{
                            if (/^\\d+\\.\\d{{2}}$/.test(td.innerText.trim())) td.innerText = price;
                        }});
                        // 修改实收金额 (根据 class 定位)
                        document.querySelectorAll('.outerWrapper-d9019-2-2-9021').forEach(div => div.innerText = price);
                    }}
                """, final_price)

                # 5. 截图 (以快递单号命名)
                row = await self.page.query_selector('tr:has(a._list-goodsName)')
                shot_path = os.path.join(self.save_path.get(), f"{sn}.png")
                await (row if row else self.page).screenshot(path=shot_path)

                self.write_gui_log(f"单号 {sn}: 处理成功 ({weight}斤)")
                self.log_to_csv(report_path, [sn, f"{weight}斤", final_price, "成功", ""])

            except Exception as e:
                self.write_gui_log(f"单号 {sn}: 异常 - {str(e)}")
                self.log_to_csv(report_path, [sn, "-", "-", "异常", str(e)])

        self.write_gui_log(">>> 任务全部完成 <<<")
        self.root.after(0, lambda: messagebox.showinfo("完成", "所有单号处理完毕，请查看报告"))

if __name__ == "__main__":
    root = tk.Tk()
    app = PDDAutomator(root)
    root.mainloop()