"""
浏览器管理器 — 严格单例 + 完整生命周期管理 + 孤儿进程清理 + 自动恢复
"""
import json
import os
import queue
import subprocess
import threading
import time
from pathlib import Path
from typing import Optional, Any

STATE_FILE = Path("storage/browser_state.json")
import json as _json


class BrowserManager:
    """Playwright 浏览器管理器 — 严格单例"""

    def __init__(self):
        self._headless = True
        self._playwright = None
        self._browser = None
        self._context = None
        self._page = None
        self._running = False
        self._ready = threading.Event()
        self._launch_error: Optional[str] = None
        self._task_queue: queue.Queue = queue.Queue()
        self._result_queue: queue.Queue = queue.Queue()
        self._thread: Optional[threading.Thread] = None
        self._lock = threading.Lock()
        self._launching = False  # 防止并发启动

    # ===== 对外接口 =====

    def _submit(self, func, *args) -> Any:
        """提交任务，自动处理浏览器不可用的情况"""
        if not self._ensure_ready():
            # 尝试恢复一次
            self._recover()
            if not self._ensure_ready():
                raise Exception(f"浏览器不可用: {self._launch_error or '未知原因'}。请重启 Agent 后重试。")
        self._task_queue.put((func, args))
        try:
            result = self._result_queue.get(timeout=120)
            if isinstance(result, Exception):
                # 如果是因为页面关闭导致的错误，标记需要重启
                if "closed" in str(result).lower() or "target" in str(result).lower():
                    self._mark_dead()
                raise result
            return result
        except queue.Empty:
            self._mark_dead()
            raise Exception("浏览器操作超时（120秒），可能已卡死")

    def _ensure_ready(self) -> bool:
        """检查浏览器是否存活且就绪"""
        if not self._running:
            return False
        if not self._ready.is_set():
            return False
        # 验证页面对象仍然可用
        if self._page is None:
            return False
        try:
            if self._page.is_closed():
                self._mark_dead()
                return False
        except Exception:
            self._mark_dead()
            return False
        return True

    def _mark_dead(self):
        """标记浏览器为死亡状态"""
        self._ready.clear()
        self._page = None
        self._context = None
        self._browser = None

    def _recover(self):
        """尝试恢复浏览器"""
        self._kill_orphans()
        self._launch_error = None
        self._ready.clear()
        if self._thread and self._thread.is_alive():
            # 旧线程还在跑，尝试关掉
            self._running = False
            self._thread.join(timeout=3)
        self._start_and_wait()

    def _start_and_wait(self):
        """启动浏览器线程，等待就绪（15秒）"""
        if self._launching:
            return  # 正在启动中
        self._launching = True
        try:
            self._kill_orphans()
            with self._lock:
                self._ready.clear()
                self._launch_error = None
                self._running = True
                self._thread = threading.Thread(target=self._thread_loop, daemon=True)
                self._thread.start()
            if not self._ready.wait(timeout=15):
                self._launch_error = "浏览器启动超时（15秒），可能系统资源不足"
        finally:
            self._launching = False

    def set_visible(self, visible: bool = True):
        """强制可见模式启动（保存登录态 → 关旧 → 开新）"""
        self._headless = not visible
        self._running = False
        if self._page:
            try:
                self._do_save_state()  # ★ 先保存登录态
                self._do_close()
            except Exception:
                pass
        self._page = self._context = self._browser = None
        self._ready.clear()
        self._kill_orphans()
        time.sleep(0.5)
        self._start_and_wait()

    def close(self):
        """关闭浏览器并清理"""
        self._running = False
        self._ready.clear()
        if self._page:
            try:
                self._submit("_do_close_now")
            except Exception:
                pass
        self._page = self._context = self._browser = None
        self._kill_orphans()

    def save_state(self) -> bool:
        if not self._page: return False
        try: return self._submit("save_state")
        except: return False

    def clear_state(self):
        if STATE_FILE.exists(): STATE_FILE.unlink()

    # ===== 便捷方法 =====
    def navigate(self, url: str) -> str:
        return self._submit("navigate", url)

    def get_elements(self) -> str:
        return self._submit("get_elements")

    def click_ref(self, ref: str) -> str:
        return self._submit("click_ref", ref)

    def fill_ref(self, ref: str, value: str) -> str:
        return self._submit("fill_ref", ref, value)

    def click_selector(self, sel: str) -> str:
        return self._submit("click_selector", sel)

    def fill_selector(self, sel: str, value: str) -> str:
        return self._submit("fill_selector", sel, value)

    def click_xy(self, x: int, y: int) -> str:
        return self._submit("click_xy", x, y)

    def upload_file(self, sel: str, file_path: str) -> str:
        return self._submit("upload_file", sel, file_path)

    def pick_file(self, file_path: str) -> str:
        return self._submit("pick_file", file_path)

    def read_page(self, sel: str = "body") -> str:
        return self._submit("read_page", sel)

    def screenshot(self, path: str = None) -> str:
        return self._submit("screenshot", path)

    def wait_for(self, sel: str = "") -> str:
        return self._submit("wait_for", sel)

    @property
    def is_alive(self) -> bool:
        return self._ensure_ready()

    # ===== 孤儿进程清理 =====

    @staticmethod
    def _kill_orphans():
        """杀死所有可能残留的 Chromium 进程"""
        try:
            subprocess.run(
                ["taskkill", "/F", "/IM", "chrome.exe"],
                capture_output=True, timeout=5,
            )
        except Exception:
            pass

    # ===== 后台线程 =====

    def _thread_loop(self):
        try:
            self._launch()
            self._ready.set()
        except Exception as e:
            self._launch_error = str(e)
            self._ready.set()
            self._running = False
            return
        while self._running:
            try:
                func_name, args = self._task_queue.get(timeout=1)
                result = self._dispatch(func_name, args)
                self._result_queue.put(result)
            except queue.Empty:
                continue
            except Exception as e:
                try:
                    self._result_queue.put(e)
                except Exception:
                    pass

    def _launch(self):
        from playwright.sync_api import sync_playwright

        storage_state = None
        if STATE_FILE.exists():
            try:
                with open(STATE_FILE, "r", encoding="utf-8") as f:
                    storage_state = _json.load(f)
            except Exception:
                pass

        pw = sync_playwright().start()
        self._playwright = pw
        try:
            self._browser = pw.chromium.launch(
                headless=self._headless,
                args=[
                    "--no-sandbox",
                    "--disable-setuid-sandbox",
                    "--disable-dev-shm-usage",
                    "--disable-gpu",
                ],
            )
            self._context = self._browser.new_context(
                viewport={"width": 1280, "height": 900},
                storage_state=storage_state,
            )
            self._page = self._context.new_page()
            self._page.goto("about:blank", timeout=10000)
        except Exception:
            try:
                if self._context: self._context.close()
                if self._browser: self._browser.close()
                if pw: pw.stop()
            except Exception:
                pass
            raise

    def _dispatch(self, func_name: str, args: tuple) -> Any:
        if func_name == "navigate": return self._do_navigate(args[0])
        if func_name == "get_elements": return self._do_get_elements()
        if func_name == "click_ref": return self._do_click_ref(args[0])
        if func_name == "fill_ref": return self._do_fill_ref(args[0], args[1])
        if func_name == "click_selector": return self._do_click_selector(args[0])
        if func_name == "fill_selector": return self._do_fill_selector(args[0], args[1])
        if func_name == "click_xy": return self._do_click_xy(args[0], args[1])
        if func_name == "upload_file": return self._do_upload_file(args[0], args[1])
        if func_name == "pick_file": return self._do_pick_file(args[0])
        if func_name == "read_page": return self._do_read_page(args[0])
        if func_name == "screenshot": return self._do_screenshot(args[0])
        if func_name == "wait_for": return self._do_wait_for(args[0])
        if func_name == "_wait_user_click": return self._do_wait_user_click()
        if func_name == "save_state": return self._do_save_state()
        if func_name == "_do_close_now": self._do_close(); return "closed"
        if func_name == "close": self._do_close(); return "closed"
        return None

    # ===== 具体操作（保持不变） =====
    def _do_navigate(self, url: str) -> str:
        if not url.startswith("http"): url = "https://" + url
        self._page.goto(url, timeout=30000)
        return f"已打开: {self._page.title()}\nURL: {url}"

    def _do_get_elements(self) -> str:
        elements = self._page.evaluate("""() => {
            const results = []; let refIdx = 0;
            function scan(doc, label) {
                doc.querySelectorAll('a,button,input,textarea,select,[role="button"],[role="link"],[role="textbox"],[onclick],[tabindex]').forEach(el => {
                    if (el.offsetParent !== null || el.tagName === 'INPUT') {
                        const tag = el.tagName.toLowerCase();
                        const txt = (el.textContent||el.value||el.placeholder||el.getAttribute('aria-label')||'').trim().substring(0,50);
                        if (!txt && tag==='input' && el.type==='file') return;
                        if (!txt && tag!=='input') return;
                        const cls = (typeof el.className==='string')?el.className.split(' ').slice(0,3).join(' '):'';
                        results.push({ref:'e'+(refIdx++),tag:tag,text:txt,id:el.id||'',name:el.name||'',cls:cls,type:el.type||'',frame:label,selector:el.id?'#'+CSS.escape(el.id):(el.name?tag+'[name="'+el.name+'"]':'')});
                    }
                });
                doc.querySelectorAll('iframe').forEach(iframe => {
                    try { const d=iframe.contentDocument||iframe.contentWindow.document; if(d) scan(d,label+'/iframe'); } catch(e){}
                });
            }
            scan(document, 'main');
            return results;
        }""")
        if not elements: return "页面无可见交互元素"
        lines = [f"共 {len(elements)} 个元素:"]
        for el in elements[:40]:
            ft = f" [{el['frame']}]" if el['frame']!='main' else ""
            lines.append(f"  #{el['ref']} [{el['tag']}] \"{el['text']}\"{ft} {el['selector']}")
        return "\n".join(lines)

    def _do_click_ref(self, ref: str) -> str:
        idx = int(ref.replace("e", ""))
        el = self._page.evaluate(f"(function(){{const r=[];document.querySelectorAll('a,button,input,textarea,select,[role=\"button\"],[role=\"link\"],[onclick]').forEach((el,i)=>{{if(el.offsetParent!==null){{const t=(el.textContent||el.value||'').trim().substring(0,50);r.push({{ref:'e'+i,tag:el.tagName.toLowerCase(),text:t,id:el.id||''}});}}}});return r[{idx}];}})()")
        if not el: raise Exception(f"ref={ref} 无效")
        tag, text, eid = el["tag"], el["text"], el["id"]
        if eid:
            old_pages = len(self._context.pages) if self._context else 0
            self._page.click("#"+eid)
            return self._check_new_tab(old_pages, f"已点击 #{ref} [{tag}]")
        if text:
            try:
                old_pages = len(self._context.pages) if self._context else 0
                self._page.click(f'{tag}:has-text(\"{text[:30]}\")')
                return self._check_new_tab(old_pages, f"已点击 #{ref} [{tag}]")
            except: pass
        all_el = self._page.locator("a,button,input,textarea,select,[role='button'],[role='link']").all()
        if idx < len(all_el): all_el[idx].click(); return f"已点击 #{ref} (索引)"
        raise Exception(f"无法点击 ref={ref}")

    def _do_fill_ref(self, ref: str, value: str) -> str:
        idx = int(ref.replace("e", ""))
        el = self._page.evaluate(f"(function(){{const r=[];document.querySelectorAll('input,textarea,select,[role=\"textbox\"]').forEach((el,i)=>{{if(el.offsetParent!==null)r.push({{ref:'e'+i,tag:el.tagName.toLowerCase(),id:el.id||'',name:el.name||''}});}});return r[{idx}];}})()")
        if not el: raise Exception(f"ref={ref} 无效")
        eid, name = el["id"], el["name"]
        if eid: self._page.fill("#"+eid, value); return f"已填入 #{ref}: {value[:50]}"
        if name: self._page.fill(f'[name="{name}"]', value); return f"已填入 #{ref}: {value[:50]}"
        all_inp = self._page.locator("input,textarea,select,[role='textbox']").all()
        if idx < len(all_inp): all_inp[idx].fill(value); return f"已填入 #{ref}: {value[:50]}"
        raise Exception(f"无法填写 ref={ref}")

    def _do_click_selector(self, sel: str) -> str:
        self._page.wait_for_selector(sel, timeout=10000)
        self._page.click(sel)
        return f"已点击: {sel}"

    def _do_fill_selector(self, sel: str, value: str) -> str:
        self._page.wait_for_selector(sel, timeout=10000)
        self._page.fill(sel, value)
        return f"已填入 {sel}: {value[:50]}"

    def _do_click_xy(self, x: int, y: int) -> str:
        self._page.mouse.click(x, y)
        return f"已点击({x},{y})"

    def _do_upload_file(self, sel: str, file_path: str) -> str:
        if not os.path.isfile(file_path): raise Exception(f"文件不存在: {file_path}")
        inputs = self._page.locator("input[type=\"file\"]").all()
        if inputs: inputs[-1].set_input_files(file_path); return f"已选择: {os.path.basename(file_path)}"
        self._page.wait_for_selector(sel, timeout=5000)
        fc = self._page.wait_for_event("filechooser", timeout=5000)
        self._page.click(sel); fc.set_files(file_path)
        return f"已选择: {os.path.basename(file_path)}"

    def _do_pick_file(self, file_path: str) -> str:
        if not os.path.isfile(file_path): raise Exception(f"文件不存在: {file_path}")
        inputs = self._page.locator("input[type=\"file\"]").all()
        if not inputs: raise Exception("无文件上传控件")
        for inp in inputs:
            try: inp.set_input_files(file_path); return f"已选择: {os.path.basename(file_path)}"
            except: continue
        raise Exception("无法注入文件")

    def _do_read_page(self, sel: str) -> str:
        try: return self._page.locator(sel).inner_text()[:2000]
        except: return self._page.content()[:3000]

    def _do_screenshot(self, path: str = None):
        if not path:
            tmp = Path(__import__('tempfile').gettempdir()) / "MyAgent" / "screenshots"
            tmp.mkdir(parents=True, exist_ok=True)
            path = str(tmp / f"web_{int(time.time())}.png")
        self._page.screenshot(path=path)
        return str(path)

    def _do_wait_for(self, sel: str) -> str:
        if sel: self._page.wait_for_selector(sel, timeout=30000); return f"元素已出现: {sel}"
        time.sleep(3); return "已等待3秒"

    def _do_wait_user_click(self) -> str:
        self._page.evaluate("""() => {
            window.__wf_click_result = null;
            document.addEventListener('click', function handler(e) {
                e.preventDefault(); e.stopPropagation();
                const el = e.target; document.removeEventListener('click', handler, true);
                const tag = el.tagName.toLowerCase();
                const text = (el.textContent||el.value||el.placeholder||'').trim().substring(0,80);
                const fp = {tag:tag,text:text,id:el.id||'',name:el.name||'',class:typeof el.className==='string'?el.className:'',type:el.type||'',href:el.href||'',aria:el.getAttribute?el.getAttribute('aria-label')||'':'',role:el.getAttribute?el.getAttribute('role')||'':'',parent_id:'',parent_class:'',parent_tag:'',in_iframe:window!==window.top};
                let p=el.parentElement;
                for(let d=0;d<3&&p;d++){if(p.id){fp.parent_id=p.id;fp.parent_tag=p.tagName.toLowerCase();fp.parent_class=typeof p.className==='string'?p.className:'';break;}p=p.parentElement;}
                window.__wf_click_result = JSON.stringify(fp);
            }, true);
        }""")
        for _ in range(200):
            time.sleep(0.3)
            raw = self._page.evaluate("window.__wf_click_result")
            if raw:
                fp = _json.loads(raw)
                tag, text, eid, ename, cls, pid = fp["tag"], fp["text"], fp["id"], fp["name"], fp["class"], fp["parent_id"]
                elements = self._page.evaluate(f"""(function(){{const r=[];let idx=0;
                    function scan(doc){{doc.querySelectorAll('a,button,input,textarea,select,[role="button"],[role="link"],[role="textbox"],[onclick],[tabindex]').forEach(el=>{{const t=(el.textContent||el.value||el.placeholder||el.getAttribute('aria-label')||'').trim().substring(0,80);r.push({{ref:'e'+(idx++),tag:el.tagName.toLowerCase(),text:t,id:el.id||'',name:el.name||'',cls:typeof el.className==='string'?el.className:''}});}});
                    doc.querySelectorAll('iframe').forEach(iframe=>{{try{{const d=iframe.contentDocument||iframe.contentWindow.document;if(d)scan(d);}}catch(e){{}}}});}}
                    scan(document);return r;}})()""")
                for el in (elements or []):
                    if eid and el["id"]==eid: return _json.dumps({"ref":el["ref"],"tag":tag,"text":text,"match":"id","fp":fp})
                for el in (elements or []):
                    if ename and el["name"]==ename and el["tag"]==tag: return _json.dumps({"ref":el["ref"],"tag":tag,"text":text,"match":"name","fp":fp})
                for el in (elements or []):
                    if text and el["text"]==text and el["tag"]==tag: return _json.dumps({"ref":el["ref"],"tag":tag,"text":text,"match":"text","fp":fp})
                return _json.dumps({"ref":None,"fp":fp,"hint":"无ref匹配，已保存元素指纹"})
        return _json.dumps({"error":"超时","hint":"60秒未检测到点击"})


    def _check_new_tab(self, old_count: int, base_msg: str) -> str:
        """检测点击后是否打开了新标签页"""
        import time as _time
        _time.sleep(0.5)
        new_pages = self._context.pages if self._context else []
        if len(new_pages) > old_count:
            newest = new_pages[-1]
            try: newest.bring_to_front()
            except: pass
            self._page = newest
            try: newest.wait_for_load_state(timeout=5000)
            except: pass
            return f"{base_msg}\n⚠️ 检测到新标签页已打开，已自动切换到新页面: {newest.url[:80]}"
        return base_msg

    def _do_save_state(self) -> bool:
        if not self._context: return False
        try:
            STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
            state = self._context.storage_state()
            with open(STATE_FILE, "w", encoding="utf-8") as f:
                _json.dump(state, f, ensure_ascii=False, indent=2)
            return True
        except: return False

    def _do_close(self):
        try:
            if self._page: self._page.close()
            if self._context: self._context.close()
            if self._browser: self._browser.close()
            if self._playwright: self._playwright.stop()
        except Exception: pass
        self._page = self._context = self._browser = self._playwright = None


# 严格单例
_manager: Optional[BrowserManager] = None
_manager_lock = threading.Lock()

def get_browser() -> BrowserManager:
    global _manager
    with _manager_lock:
        if _manager is None:
            _manager = BrowserManager()
        return _manager
