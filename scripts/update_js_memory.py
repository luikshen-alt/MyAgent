"""Add session_id management to web UI JS"""
import sys

server_path = "backend/interfaces/rest/server.py"

with open(server_path, "r", encoding="utf-8") as f:
    content = f.read()

# Find and replace key JS sections
# 1. Add session_id variable declaration after the existing variable declarations
old_line = "    let currentAbortController = null;\n    let cancelTimer = null;\n    let operationStartTime = 0;"
new_line = "    let currentAbortController = null;\n    let cancelTimer = null;\n    let operationStartTime = 0;\n    let sessionId = localStorage.getItem('pc-agent-session') || '';"

if old_line in content:
    content = content.replace(old_line, new_line)
    print("1. Added sessionId variable")
else:
    print("1. WARNING: Could not find variable declarations")

# 2. Update sendQuick to include session_id in the request body
old_fetch = """                body: JSON.stringify({message: msg}),
                signal: currentAbortController.signal,"""
new_fetch = """                body: JSON.stringify({message: msg, session_id: sessionId}),
                signal: currentAbortController.signal,"""

if old_fetch in content:
    content = content.replace(old_fetch, new_fetch)
    print("2. Updated fetch body with session_id")
else:
    print("2. WARNING: Could not find fetch body")

# 3. After successful response, save session_id
old_success = """            clearTimeout(showTimer);
            hideCancel();
            if (data.success) {
                addMsg(data.reply, 'agent');
            } else {"""
new_success = """            clearTimeout(showTimer);
            hideCancel();
            if (data.success) {
                if (data.session_id) {
                    sessionId = data.session_id;
                    localStorage.setItem('pc-agent-session', sessionId);
                }
                addMsg(data.reply, 'agent');
            } else {"""

if old_success in content:
    content = content.replace(old_success, new_success)
    print("3. Added session_id save on success")
else:
    print("3. WARNING: Could not find success handler")

with open(server_path, "w", encoding="utf-8") as f:
    f.write(content)

print("SUCCESS: Memory-aware JS updated")
