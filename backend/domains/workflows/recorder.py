"""
工作流录制引擎 — Playwright 同步 API + JS 事件捕获
"""
import json
import threading
import time
import traceback
from typing import Optional

RECORDER_JS = """
window.__wfEvents = [];
window.__wfRecording = true;

function wfGetSelector(el) {
    if (!el || el === document.body || el === document.documentElement) return 'body';
    if (el.id) return '#' + CSS.escape(el.id);
    if (el.getAttribute('data-testid')) return '[data-testid="' + el.getAttribute('data-testid') + '"]';
    if (el.name) { return el.tagName.toLowerCase() + '[name="' + el.name + '"]'; }
    if (el.className && typeof el.className === 'string') {
        var cls = el.className.trim().split(/\\s+/).filter(function(c){return c && c.indexOf(':')<0;}).slice(0,2).join('.');
        if (cls) return el.tagName.toLowerCase() + '.' + cls;
    }
    var text = (el.textContent || '').trim().substring(0, 30);
    if (text && ['A','BUTTON','SPAN','DIV'].includes(el.tagName)) {
        return el.tagName.toLowerCase() + ':has-text("' + text.replace(/"/g,'\\\\"') + '")';
    }
    var path = [], cur = el;
    for (var d=0; d<3 && cur && cur !== document.body; d++) {
        var t = cur.tagName.toLowerCase();
        if (cur.id) { path.unshift('#'+CSS.escape(cur.id)); break; }
        path.unshift(t); cur = cur.parentElement;
    }
    return path.join(' > ');
}

function wfPush(evt) {
    window.__wfEvents.push(evt);
}

document.addEventListener('click', function(e) {
    if (!window.__wfRecording) return;
    var el = e.target;
    if (!el || el.closest('#__wf_recorder_overlay')) return;
    wfPush({type:'click',selector:wfGetSelector(el),tag:el.tagName.toLowerCase(),text:(el.textContent||'').trim().substring(0,50),url:location.href,time:Date.now()});
}, true);

// 输入监听 — 用 input 事件（实时触发）+ change（兜底）
function wfHandleInput(e) {
    if (!window.__wfRecording) return;
    var el = e.target;
    if (!el || !el.tagName) return;
    var tag = el.tagName.toLowerCase();
    if (tag === 'input' || tag === 'textarea' || tag === 'select') {
        var val = el.value || '';
        if (el.type === 'password') val = '***';
        // 去重：500ms 内同一个输入框只记录最终值
        var now = Date.now();
        var lastKey = '__wf_last_' + wfGetSelector(el);
        var last = window[lastKey];
        if (last && (now - last.time) < 500) {
            last.value = val;
            last.time = now;
            return;
        }
        window[lastKey] = {value: val, time: now, selector: wfGetSelector(el), tag: tag, inputType: el.type||''};
    }
}
document.addEventListener('input', wfHandleInput, true);
document.addEventListener('change', function(e) {
    if (!window.__wfRecording) return;
    var el = e.target;
    if (!el || !el.tagName) return;
    var tag = el.tagName.toLowerCase();
    if (tag === 'input' || tag === 'textarea' || tag === 'select') {
        var val = el.value || '';
        if (el.type === 'password') val = '***';
        // 用最后一次 debounced 值
        var lastKey = '__wf_last_' + wfGetSelector(el);
        var last = window[lastKey];
        if (last) {
            val = last.value;
            delete window[lastKey];
        }
        wfPush({type:'fill',selector:wfGetSelector(el),tag:tag,inputType:el.type||'',value:val.substring(0,200),url:location.href,time:Date.now()});
    }
    if (el.type === 'file') {
        var files = [];
        for (var i=0; i<el.files.length; i++) files.push(el.files[i].name);
        wfPush({type:'upload',selector:wfGetSelector(el),files:files,url:location.href,time:Date.now()});
    }
}, true);

document.addEventListener('submit', function(e) {
    if (!window.__wfRecording) return;
    var el = e.target;
    wfPush({type:'submit',selector:wfGetSelector(el),text:(el.querySelector('button[type=submit],input[type=submit]')||{}).textContent||'',url:location.href,time:Date.now()});
}, true);
"""


class WorkflowRecorder:
    def __init__(self):
        self._playwright = None
        self._browser = None
        self._context = None
        self._page = None
        self._events: list[dict] = []
        self._recording = False
        self._recording_id: Optional[str] = None
        self._error: Optional[str] = None
        self._lock = threading.Lock()
        self._thread: Optional[threading.Thread] = None

    @property
    def is_recording(self) -> bool:
        return self._recording

    @property
    def recording_id(self) -> Optional[str]:
        return self._recording_id

    def start(self, recording_id: str) -> dict:
        if self._recording:
            return {"success": False, "message": "已有录制正在进行中"}

        self._recording_id = recording_id
        self._events = []
        self._recording = True
        self._error = None

        thread = threading.Thread(target=self._run, daemon=False)
        thread.start()

        for _ in range(30):
            time.sleep(0.2)
            if self._browser is not None:
                return {"success": True, "recording_id": recording_id, "message": "录制已开始，浏览器窗口已打开"}
            if self._error:
                self._recording = False
                return {"success": False, "message": f"浏览器启动失败: {self._error}"}

        self._recording = False
        return {"success": False, "message": "浏览器启动超时"}

    def _run(self):
        """在后台线程中运行同步 Playwright"""
        try:
            from playwright.sync_api import sync_playwright

            pw = sync_playwright().start()
            self._playwright = pw
            self._browser = pw.chromium.launch(headless=False)
            self._context = self._browser.new_context(viewport={"width": 1280, "height": 900})

            # 每个页面加载前注入 JS
            self._context.add_init_script(RECORDER_JS)

            self._page = self._context.new_page()
            self._page.on("framenavigated", self._on_navigate)
            self._context.on("page", self._on_new_page)

            self._page.goto("about:blank")

            # ★ 自检：确保 JS 能正确注入
            time.sleep(0.5)
            test_ok = self._page.evaluate("typeof window.__wfEvents === 'object'")
            if not test_ok:
                # 手动注入
                self._page.evaluate(RECORDER_JS)
            print(f"[Recorder] JS injected: {test_ok}")

            # ★ 保持线程存活，等待录制结束
            while self._recording:
                time.sleep(0.5)
                self._drain_page_events()

        except Exception as e:
            self._error = str(e)
            traceback.print_exc()
            self._recording = False

    def _drain_page_events(self):
        """从当前页面提取事件到内存"""
        try:
            if self._page and not self._page.is_closed():
                # 检查 JS 是否正确注入
                check = self._page.evaluate("typeof window.__wfEvents")
                if check != "object":
                    # JS 未正确注入，尝试重新注入
                    self._page.evaluate(RECORDER_JS)
                    return

                events_json = self._page.evaluate("""
                    (function() {
                        var events = window.__wfEvents || [];
                        window.__wfEvents = [];
                        return JSON.stringify(events);
                    })()
                """)
                if events_json and events_json != "[]":
                    events = json.loads(events_json)
                    if events:
                        with self._lock:
                            self._events.extend(events)
        except Exception as e:
            pass

    def _on_new_page(self, page):
        self._page = page
        page.on("framenavigated", self._on_navigate)

    def _on_navigate(self, frame):
        if not self._recording or frame != self._page.main_frame:
            return
        try:
            url = frame.url
        except Exception:
            return
        if not url or "about:blank" in url:
            return
        # 导航前先提取旧页面事件
        self._drain_page_events()
        with self._lock:
            self._events.append({
                "type": "navigate", "url": url,
                "description": f"打开网页: {url}", "time": time.time(),
            })

    def stop(self) -> dict:
        if not self._recording:
            return {"success": False, "message": "没有正在进行的录制"}

        self._recording = False

        # 最后一次提取事件
        time.sleep(0.3)
        self._drain_page_events()

        # 关闭浏览器
        try:
            if self._browser:
                self._browser.close()
            if self._playwright:
                self._playwright.stop()
        except Exception:
            pass
        self._browser = None
        self._playwright = None
        self._page = None
        self._context = None

        events = self._dedup_and_sort(self._events)
        return {
            "success": True, "recording_id": self._recording_id,
            "events": events, "event_count": len(events),
        }

    def _dedup_and_sort(self, events: list) -> list:
        if not events:
            return []
        events.sort(key=lambda e: e.get("time", 0))
        seen_click = set()
        processed = []
        for evt in events:
            if evt.get("type") == "error":
                continue
            if evt["type"] == "navigate" and processed:
                last = processed[-1]
                if last["type"] == "navigate" and last.get("url") == evt.get("url"):
                    continue
            # 去重短时间内相同的 click
            if evt["type"] == "click":
                key = f"{evt.get('selector','')}_{evt.get('text','')}"
                if key in seen_click:
                    continue
                seen_click.add(key)
            if not evt.get("description"):
                t = evt["type"]
                if t == "navigate":
                    evt["description"] = f"打开网页: {evt.get('url','')}"
                elif t == "click":
                    evt["description"] = f"点击 {evt.get('text','') or evt.get('tag','元素')}"
                elif t == "fill":
                    val = evt.get("value", "")
                    evt["description"] = f"输入: {val[:30]}"
                elif t == "upload":
                    files = evt.get("files", [])
                    evt["description"] = f"选择文件: {', '.join(files)}"
                elif t == "submit":
                    evt["description"] = "提交表单"
            processed.append(evt)
        return processed


_recorder: Optional[WorkflowRecorder] = None
_recorder_lock = threading.Lock()


def get_recorder() -> WorkflowRecorder:
    global _recorder
    with _recorder_lock:
        if _recorder is None:
            _recorder = WorkflowRecorder()
        return _recorder
