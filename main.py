import tkinter as tk
from tkinter import messagebox, filedialog
import asyncio
from playwright.async_api import async_playwright
import re
import os
import sys
import json

class PDDAutomator:
    def __init__(self, root):
        self.root = root
        self.root.title("订单后台自动化修改截图工具")
        self.root.geometry("600x500")

        # 配置变量
        self.save_path = tk.StringVar(value=os.getcwd() + "/screenshots")
        self.order_list = []
        self.is_running = False

        self.setup_ui()

    def setup_ui(self):
        # 1. 保存路径
        tk.Label(self.root, text="截图保存路径:").pack(pady=5)
        path_frame = tk.Frame(self.root)
        path_frame.pack()
        tk.Entry(path_frame, textvariable=self.save_path, width=50).pack(side=tk.LEFT)
        tk.Button(path_frame, text="浏览", command=self.select_path).pack(side=tk.LEFT)

        # 2. 订单输入
        tk.Label(self.root, text="粘贴订单编号 (每行一个):").pack(pady=5)
        self.order_input = tk.Text(self.root, height=15, width=70)
        self.order_input.pack(pady=5)

        # 3. 控制按钮
        btn_frame = tk.Frame(self.root)
        btn_frame.pack(pady=10)
        tk.Button(btn_frame, text="启动并登录浏览器", command=self.launch_browser, bg="#e1f5fe").pack(side=tk.LEFT, padx=10)
        tk.Button(btn_frame, text="开始自动化任务", command=self.start_task, bg="#c8e6c9").pack(side=tk.LEFT, padx=10)

        # 4. 状态栏
        self.status_label = tk.Label(self.root, text="状态: 等待操作", fg="blue")
        self.status_label.pack(side=tk.BOTTOM, fill=tk.X)

    def select_path(self):
        path = filedialog.askdirectory()
        if path: self.save_path.set(path)

    def launch_browser(self):
        # 异步启动浏览器，方便用户扫码登录
        import threading
        threading.Thread(target=self._run_browser_thread).start()

    def _run_browser_thread(self):
        asyncio.run(self._open_pdd())

    async def _open_pdd(self):
        self.pw = await async_playwright().start()

        # 获取当前运行目录
        if getattr(sys, 'frozen', False):
            base_path = os.path.dirname(sys.executable)
        else:
            base_path = os.path.dirname(os.path.abspath(__file__))

        # 重点：指定内置浏览器的路径
        browser_exe = os.path.join(base_path, "chrome", "chrome.exe")

        launch_kwargs = {
            "headless": False,
            "args": ['--start-maximized']
        }

        # 如果文件夹里有浏览器，就用文件夹里的
        if os.path.exists(browser_exe):
            launch_kwargs["executable_path"] = browser_exe

        self.context = await self.pw.chromium.launch_persistent_context(
            user_data_dir=os.path.join(base_path, "pdd_session"),
            **launch_kwargs
        )
        self.page = await self.context.new_page()
        await self.page.goto("https://mms.pinduoduo.com/orders/list")
    def start_task(self):
        orders_raw = self.order_input.get("1.0", tk.END).strip()
        if not orders_raw:
            messagebox.showwarning("提示", "请输入订单编号")
            return
        self.order_list = orders_raw.split('\n')
        self.is_running = True
        import threading
        threading.Thread(target=self._run_task_thread).start()

    def _run_task_thread(self):
        asyncio.run(self.execute_logic())

    async def execute_logic(self):
        if not os.path.exists(self.save_path.get()):
            os.makedirs(self.save_path.get())

        for index, order_sn in enumerate(self.order_list):
            if not self.is_running: break

            try:
                self.status_label.config(text=f"正在处理第 {index+1}/{len(self.order_list)} 个: {order_sn}")

                # 1. 输入订单号并查询 (根据你提供的 class 和 placeholder)
                input_selector = 'input[placeholder="请输入完整订单编号"]'
                await self.page.fill(input_selector, "") # 清空
                await self.page.fill(input_selector, order_sn.strip())
                await self.page.keyboard.press("Enter")

                # 等待结果加载 (等待商品链接出现)
                await self.page.wait_for_selector('a._list-goodsName', timeout=10000)
                await asyncio.sleep(0.5) # 稍微缓冲

                # 2. 获取商品名计算价格
                goods_name = await self.page.inner_text('a._list-goodsName')
                weight_match = re.search(r'(\d+)斤', goods_name)

                weight = 2 # 默认
                if weight_match:
                    weight = int(weight_match.group(1))

                # 计算逻辑
                if weight <= 2:
                    final_price = "10.80"
                else:
                    final_price = "{:.2f}".format(10.80 + (weight - 2) * 2.0)

                # 3. JS 注入修改 HTML (针对你提供的 td 和 div 结构)
                await self.page.evaluate(f"""
                    (price) => {{
                        // 修改商品总价 (找到包含数字的小数单元格)
                        const tds = Array.from(document.querySelectorAll('td'));
                        tds.forEach(td => {{
                            if (/^\d+\.\d{{2}}$/.test(td.innerText.trim())) {{
                                td.innerText = price;
                            }}
                        }});
                        
                        // 修改实收金额 (根据你提供的 class)
                        const divs = document.querySelectorAll('.outerWrapper-d9019-2-2-9021');
                        divs.forEach(div => {{
                            div.innerText = price;
                        }});
                    }}
                """, final_price)

                # 4. 截图并保存 (定位整个订单表格行)
                # 拼多多的表格行通常在 tr 标签内
                row = await self.page.query_selector('tr:has(a._list-goodsName)')
                if row:
                    await row.screenshot(path=f"{self.save_path.get()}/{order_sn.strip()}.png")
                else:
                    await self.page.screenshot(path=f"{self.save_path.get()}/{order_sn.strip()}.png")

            except Exception as e:
                print(f"订单 {order_sn} 处理失败: {e}")
                continue

        self.status_label.config(text="任务完成！", fg="green")
        messagebox.showinfo("完成", "所有订单处理完毕")

if __name__ == "__main__":
    root = tk.Tk()
    app = PDDAutomator(root)
    root.mainloop()