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
        self.root.geometry("600x600")

        # 路径初始化
        if getattr(sys, 'frozen', False):
            self.base_path = os.path.dirname(sys.executable)
        else:
            self.base_path = os.path.dirname(os.path.abspath(__file__))

        self.save_path = tk.StringVar(value=os.path.join(self.base_path, "screenshots"))
        self.waybill_list = [] # 快递单号列表
        self.page = None
        self.is_running = False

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
        self.order_input = tk.Text(self.root, height=15, width=70)
        self.order_input.pack(pady=5)

        # 3. 控制按钮
        btn_frame = tk.Frame(self.root)
        btn_frame.pack(pady=10)
        tk.Button(btn_frame, text="1. 启动并登录浏览器", command=self.launch_browser, bg="#e1f5fe").pack(side=tk.LEFT, padx=10)
        tk.Button(btn_frame, text="2. 开始自动化任务", command=self.start_task, bg="#c8e6c9").pack(side=tk.LEFT, padx=10)

        # 4. 实时日志状态栏
        tk.Label(self.root, text="执行日志:").pack(pady=2)
        self.log_display = tk.Text(self.root, height=8, width=70, state=tk.DISABLED, bg="#f5f5f5")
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
                writer.writerow(['时间', '快递单号', '匹配重量', '修改价格', '状态', '备注'])
        return report_path

    def log_to_csv(self, report_path, data):
        with open(report_path, 'a', newline='', encoding='utf-8-sig') as f:
            writer = csv.writer(f)
            writer.writerow([datetime.now().strftime("%Y-%m-%d %H:%M:%S")] + data)

    def launch_browser(self):
        threading.Thread(target=lambda: asyncio.run(self._open_pdd()), daemon=True).start()

    async def _open_pdd(self):
        try:
            self.pw = await async_playwright().start()
            browser_exe = os.path.join(self.base_path, "chrome", "chrome.exe")
            launch_kwargs = {"headless": False, "args": ['--start-maximized']}
            if os.path.exists(browser_exe):
                launch_kwargs["executable_path"] = browser_exe

            self.context = await self.pw.chromium.launch_persistent_context(
                user_data_dir=os.path.join(self.base_path, "pdd_session"),
                **launch_kwargs
            )
            self.page = await self.context.new_page()
            await self.page.goto("https://mms.pinduoduo.com/orders/list")
            self.write_gui_log("浏览器已开启，请进入订单列表页并确保有'快递单号'搜索框")
        except Exception as e:
            self.write_gui_log(f"启动失败: {str(e)}")

    def start_task(self):
        if not self.page:
            messagebox.showerror("错误", "请先启动浏览器")
            return
        raw = self.order_input.get("1.0", tk.END).strip()
        if not raw:
            messagebox.showwarning("提示", "请输入单号")
            return
        self.waybill_list = raw.split('\n')
        threading.Thread(target=lambda: asyncio.run(self.execute_logic()), daemon=True).start()

    async def execute_logic(self):
        report_path = self.init_report()
        self.write_gui_log(f"开始处理 {len(self.waybill_list)} 个单号...")

        for index, sn in enumerate(self.waybill_list):
            sn = sn.strip()
            if not sn: continue

            try:
                # 定位器改为“请输入完整快递单号”
                input_selector = 'input[placeholder="请输入完整快递单号"]'

                # 检查输入框是否存在
                if not await self.page.query_selector(input_selector):
                    # 容错：如果找不到快递单号输入框，尝试寻找包含“快递单号”字样的通用输入框
                    input_selector = 'input[placeholder*="快递单号"]'

                await self.page.fill(input_selector, "")
                await self.page.fill(input_selector, sn)
                await self.page.keyboard.press("Enter")

                # 等待加载
                try:
                    await self.page.wait_for_selector('a._list-goodsName', timeout=7000)
                except:
                    self.write_gui_log(f"单号 {sn}: 搜不到结果或加载慢")
                    self.log_to_csv(report_path, [sn, "-", "-", "失败", "未搜到结果"])
                    continue

                # 计算价格逻辑
                goods_name = await self.page.inner_text('a._list-goodsName')
                weight_match = re.search(r'(\d+)斤', goods_name)
                weight = int(weight_match.group(1)) if weight_match else 2
                final_price = "10.80" if weight <= 2 else "{:.2f}".format(10.80 + (weight - 2) * 2.0)

                # 修改 HTML
                await self.page.evaluate(f"""
                    (price) => {{
                        document.querySelectorAll('td').forEach(td => {{
                            if (/^\\d+\\.\\d{{2}}$/.test(td.innerText.trim())) td.innerText = price;
                        }});
                        document.querySelectorAll('.outerWrapper-d9019-2-2-9021').forEach(div => div.innerText = price);
                    }}
                """, final_price)

                # 截图 (以快递单号命名)
                row = await self.page.query_selector('tr:has(a._list-goodsName)')
                shot_path = os.path.join(self.save_path.get(), f"{sn}.png")
                await (row if row else self.page).screenshot(path=shot_path)

                self.write_gui_log(f"单号 {sn}: 成功 ({weight}斤)")
                self.log_to_csv(report_path, [sn, f"{weight}斤", final_price, "成功", ""])

            except Exception as e:
                self.write_gui_log(f"单号 {sn}: 错误 - {str(e)}")
                self.log_to_csv(report_path, [sn, "-", "-", "异常", str(e)])

        self.write_gui_log("全部任务完成！")
        self.root.after(0, lambda: messagebox.showinfo("完成", "处理完毕，请查看报表"))

if __name__ == "__main__":
    root = tk.Tk()
    app = PDDAutomator(root)
    root.mainloop()