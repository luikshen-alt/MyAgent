"""Update the JavaScript block in server.py"""
import sys

server_path = "backend/interfaces/rest/server.py"

with open(server_path, "r", encoding="utf-8") as f:
    content = f.read()

# Find script boundaries by key identifiers
idx_start = content.find("function addMsg(text, cls)")
if idx_start < 0:
    print("ERROR: Could not find addMsg function")
    sys.exit(1)

# Find <script> before addMsg
script_open = content.rfind("<script>", 0, idx_start)
script_close = content.find("</script>", idx_start)

if script_open < 0 or script_close < 0:
    print(f"ERROR: script tags not found (open={script_open}, close={script_close})")
    sys.exit(1)

print(f"Found script block: {script_open} to {script_close}")

new_js = r"""    const chatArea = document.getElementById('chatArea');
    const inputBox = document.getElementById('inputBox');
    const sendBtn = document.getElementById('sendBtn');
    const statusEl = document.getElementById('status');
    const cancelArea = document.getElementById('cancelArea');
    const waitText = document.getElementById('waitText');

    let currentAbortController = null;
    let cancelTimer = null;
    let operationStartTime = 0;

    inputBox.addEventListener('keydown', e => {
        if (e.key === 'Enter') sendMessage();
    });

    function addMsg(text, cls) {
        const div = document.createElement('div');
        div.className = 'msg ' + cls;
        div.textContent = text;
        const time = document.createElement('div');
        time.className = 'time';
        time.textContent = new Date().toLocaleTimeString();
        div.appendChild(time);
        chatArea.appendChild(div);
        chatArea.scrollTop = chatArea.scrollHeight;
        return div;
    }

    function hideCancel() {
        cancelArea.classList.remove('show');
        if (cancelTimer) clearInterval(cancelTimer);
        cancelTimer = null;
    }

    function showCancel() {
        cancelArea.classList.add('show');
        waitText.textContent = '操作进行中...';
        cancelTimer = setInterval(() => {
            const elapsed = Math.floor((Date.now() - operationStartTime) / 1000);
            waitText.textContent = '已等待 ' + elapsed + ' 秒，可点击取消';
        }, 1000);
    }

    async function cancelOperation() {
        hideCancel();
        if (currentAbortController) {
            currentAbortController.abort();
        }
        statusEl.textContent = '就绪';
        statusEl.className = 'status';
        sendBtn.disabled = false;
        inputBox.focus();
        addMsg('操作已取消', 'agent');
    }

    async function sendMessage() {
        const msg = inputBox.value.trim();
        if (!msg) return;
        sendQuick(msg);
    }

    async function sendQuick(msg) {
        addMsg(msg, 'user');
        inputBox.value = '';
        sendBtn.disabled = true;
        statusEl.textContent = '处理中...';
        statusEl.className = 'status';
        operationStartTime = Date.now();

        const showTimer = setTimeout(() => showCancel(), 3000);
        currentAbortController = new AbortController();

        try {
            const resp = await fetch('/api/chat', {
                method: 'POST',
                headers: {'Content-Type': 'application/json'},
                body: JSON.stringify({message: msg}),
                signal: currentAbortController.signal,
            });
            const data = await resp.json();
            clearTimeout(showTimer);
            hideCancel();
            if (data.success) {
                addMsg(data.reply, 'agent');
            } else {
                addMsg(data.reply, 'agent error');
            }
            statusEl.textContent = '就绪';
            statusEl.className = 'status';
        } catch (err) {
            clearTimeout(showTimer);
            hideCancel();
            if (err.name !== 'AbortError') {
                addMsg('网络错误 - 请确认智能体服务正在运行', 'agent error');
                statusEl.textContent = '连接失败';
                statusEl.className = 'status offline';
            }
        }
        sendBtn.disabled = false;
        currentAbortController = null;
        inputBox.focus();
    }
"""

# Replace content between <script> and </script>
script_content_start = script_open + len("<script>")
new_content = content[:script_content_start] + "\n" + new_js + "\n" + content[script_close:]

with open(server_path, "w", encoding="utf-8") as f:
    f.write(new_content)

print("SUCCESS: JavaScript updated")
