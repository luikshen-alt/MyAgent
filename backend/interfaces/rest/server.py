"""
FastAPI 应用工厂 — Web 服务入口

v2.1 — SPA 多视图前端 + 通讯录管理
"""
import sys
import os

# 确保项目根目录在 Python 路径中
_PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
if _PROJECT_ROOT not in sys.path:
    sys.path.insert(0, _PROJECT_ROOT)

import tempfile
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, Response, JSONResponse

from backend.interfaces.rest.chat_controller import (
    handle_chat, handle_chat_stream, health_check, cancel_process,
    list_processes, reset_session,
)
from backend.interfaces.rest.contact_controller import (
    create_contact, list_contacts, get_contact, update_contact,
    delete_contact as delete_contact_api,
    list_groups, get_group_members,
)


# ----------------------------------------------------------------
# Web UI — SPA 三视图（对话 / 通讯录 / 设置）
# ----------------------------------------------------------------

WEB_UI_HTML = open(os.path.join(os.path.dirname(__file__), "web_ui.html"), "r", encoding="utf-8").read()
_WEB_UI_PLACEHOLDER = r"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0, user-scalable=no">
<title>我的电脑助手</title>
<style>
    * { margin: 0; padding: 0; box-sizing: border-box; }
    body {
        font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", "PingFang SC",
                     "Microsoft YaHei", sans-serif;
        background: #1a1a2e; color: #eee;
        height: 100vh; height: 100dvh;
        display: flex; flex-direction: column;
        overflow: hidden;
    }

    /* ---- 视图容器 ---- */
    .view { display: none; flex-direction: column; height: 100%; overflow: hidden; }
    .view.active { display: flex; }

    /* ---- 顶部标题栏 ---- */
    .view-header {
        background: linear-gradient(135deg, #16213e, #0f3460);
        padding: 14px 20px; text-align: center; flex-shrink: 0;
        box-shadow: 0 2px 10px rgba(0,0,0,.3);
        display: flex; align-items: center; justify-content: space-between;
    }
    .view-header h1 { font-size: 18px; letter-spacing: 1px; }
    .view-header .sub { font-size: 12px; color: #4ecca3; }
    .view-header .sub.offline { color: #e74c3c; }

    /* ---- 对话视图 ---- */
    .chat-area {
        flex: 1; overflow-y: auto; padding: 16px;
        display: flex; flex-direction: column; gap: 12px;
        -webkit-overflow-scrolling: touch;
    }
    .msg {
        max-width: 85%; padding: 12px 16px; border-radius: 16px;
        line-height: 1.6; word-break: break-word;
        animation: fadeIn .3s ease;
    }
    @keyframes fadeIn { from { opacity: 0; transform: translateY(8px); } }
    .msg.user {
        align-self: flex-end; background: #0f3460;
        border-bottom-right-radius: 4px;
    }
    .msg.agent {
        align-self: flex-start; background: #16213e;
        border-bottom-left-radius: 4px; white-space: pre-wrap; font-size: 15px;
    }
    .msg.agent.error { border-left: 3px solid #e74c3c; }
    .msg .time { font-size: 11px; color: #888; margin-top: 6px; }
    .quick-actions {
        padding: 8px 16px; display: flex; gap: 8px;
        flex-wrap: wrap; flex-shrink: 0;
    }
    .quick-actions button {
        background: #0f3460; color: #ccc; border: none;
        padding: 8px 14px; border-radius: 20px; font-size: 13px;
        cursor: pointer; white-space: nowrap;
    }
    .quick-actions button:active { background: #1a508b; }
    .chat-input-area {
        display: flex; gap: 10px; padding: 12px 16px 20px;
        flex-shrink: 0; background: #1a1a2e;
    }
    .chat-input-area textarea {
        flex: 1; padding: 12px 16px; border-radius: 24px;
        border: 1px solid #333; background: #16213e; color: #eee;
        font-size: 16px; outline: none; resize: none;
        font-family: inherit; line-height: 1.5;
        max-height: 120px; overflow-y: auto;
        align-self: center;
    }
    .chat-input-area textarea:focus { border-color: #4ecca3; }
    .chat-input-area textarea:disabled { opacity: 0.5; }
    .chat-input-area button {
        width: 48px; height: 48px; border-radius: 50%; border: none;
        background: #4ecca3; color: #1a1a2e; font-size: 20px;
        cursor: pointer; flex-shrink: 0; transition: all .2s;
        align-self: center;
    }
    .chat-input-area button:active { background: #3db88e; }
    .chat-input-area button:disabled { background: #555; color: #999; }
    .chat-input-area button.stop { background: #e74c3c; color: #fff; }

    /* ---- 通讯录视图 ---- */
    .contacts-toolbar {
        display: flex; gap: 10px; padding: 12px 16px; flex-shrink: 0;
        background: #1a1a2e;
    }
    .contacts-toolbar input {
        flex: 1; padding: 10px 16px; border-radius: 20px;
        border: 1px solid #333; background: #16213e; color: #eee;
        font-size: 15px; outline: none;
    }
    .contacts-toolbar input:focus { border-color: #4ecca3; }
    .contacts-toolbar .search-btn {
        padding: 10px 14px; border-radius: 20px; border: none;
        background: #16213e; color: #888; font-size: 18px;
        cursor: pointer; min-width: 44px; min-height: 44px;
    }
    .contacts-toolbar .search-btn:active { background: #1a508b; color: #4ecca3; }
    .contact-list {
        flex: 1; overflow-y: auto; padding: 0 16px 16px;
        -webkit-overflow-scrolling: touch;
    }
    .contact-card {
        background: #16213e; border-radius: 12px; padding: 14px 16px;
        margin-bottom: 10px; display: flex; align-items: center;
        justify-content: space-between; gap: 12px;
    }
    .contact-card .info { flex: 1; min-width: 0; }
    .contact-card .name { font-size: 16px; font-weight: bold; margin-bottom: 2px; }
    .contact-card .email { font-size: 13px; color: #aaa; margin-bottom: 4px; }
    .contact-card .tags { display: flex; gap: 6px; flex-wrap: wrap; margin-top: 4px; }
    .contact-card .tag {
        background: #0f3460; color: #4ecca3; font-size: 11px;
        padding: 3px 10px; border-radius: 10px;
    }
    .contact-card .actions { display: flex; gap: 6px; flex-shrink: 0; }
    .contact-card .actions button {
        width: 36px; height: 36px; border-radius: 50%; border: none;
        font-size: 16px; cursor: pointer; background: #0f3460; color: #ccc;
        display: flex; align-items: center; justify-content: center;
    }
    .contact-card .actions button:active { background: #1a508b; }
    .contact-card .actions button.del:active { background: #e74c3c; color: #fff; }
    .empty-state {
        text-align: center; padding: 60px 20px; color: #666;
    }
    .empty-state .icon { font-size: 48px; margin-bottom: 16px; }
    .empty-state p { font-size: 15px; line-height: 1.8; }

    /* ---- 模态框 ---- */
    .modal-overlay {
        display: none; position: fixed; inset: 0; z-index: 100;
        background: rgba(0,0,0,.65); justify-content: center;
        align-items: flex-end;
    }
    .modal-overlay.show { display: flex; }
    .modal-panel {
        background: #1a1a2e; border-radius: 20px 20px 0 0;
        padding: 24px 20px 30px; width: 100%; max-width: 500px;
        animation: slideUp .3s ease;
    }
    @keyframes slideUp { from { transform: translateY(100%); } }
    .modal-panel h3 { font-size: 18px; margin-bottom: 20px; text-align: center; }
    .modal-panel input, .modal-panel textarea {
        width: 100%; padding: 12px 16px; margin-bottom: 12px;
        border-radius: 12px; border: 1px solid #333;
        background: #16213e; color: #eee; font-size: 16px;
        outline: none; font-family: inherit;
    }
    .modal-panel input:focus, .modal-panel textarea:focus { border-color: #4ecca3; }
    .modal-panel textarea { resize: none; height: 80px; }
    .modal-panel .btn-row { display: flex; gap: 10px; margin-top: 8px; }
    .modal-panel .btn-row button {
        flex: 1; padding: 14px; border-radius: 12px; border: none;
        font-size: 16px; cursor: pointer; font-weight: bold;
        min-height: 48px;
    }
    .btn-primary { background: #4ecca3; color: #1a1a2e; }
    .btn-primary:active { background: #3db88e; }
    .btn-secondary { background: #333; color: #ccc; }
    .btn-secondary:active { background: #555; }
    .btn-danger { background: #e74c3c; color: #fff; }
    .btn-danger:active { background: #c0392b; }

    /* ---- 设置视图 ---- */
    .settings-content {
        flex: 1; overflow-y: auto; padding: 16px;
        -webkit-overflow-scrolling: touch;
    }
    .settings-group {
        background: #16213e; border-radius: 12px; padding: 16px;
        margin-bottom: 14px;
    }
    .settings-group h3 { font-size: 15px; margin-bottom: 12px; color: #aaa; }
    .settings-group .row {
        display: flex; justify-content: space-between; align-items: center;
        padding: 10px 0; font-size: 15px;
    }
    .settings-group .row .label { color: #ccc; }
    .settings-group .row .value { color: #888; font-size: 13px; }
    .settings-group button {
        width: 100%; padding: 12px; border-radius: 10px; border: none;
        font-size: 15px; cursor: pointer; margin-top: 10px;
        background: #0f3460; color: #ccc;
    }
    .settings-group button:active { background: #1a508b; }
    .settings-group button.warn { background: #5a2d2d; color: #e74c3c; }
    .settings-group button.warn:active { background: #7a3d3d; }

    /* ---- 底部标签栏 ---- */
    .tab-bar {
        display: flex; background: #0f3460; flex-shrink: 0;
        padding-bottom: env(safe-area-inset-bottom, 4px);
        box-shadow: 0 -2px 10px rgba(0,0,0,.3);
    }
    .tab-bar .tab {
        flex: 1; display: flex; flex-direction: column; align-items: center;
        padding: 10px 0 6px; border: none; background: none; color: #888;
        font-size: 12px; cursor: pointer; gap: 4px;
        min-height: 56px; justify-content: center;
    }
    .tab-bar .tab .tab-icon { font-size: 22px; }
    .tab-bar .tab.active { color: #4ecca3; }
    .tab-bar .tab:active { background: rgba(255,255,255,.05); }

    /* ---- Toast 提示 ---- */
    .toast {
        position: fixed; top: 20px; left: 50%; transform: translateX(-50%);
        background: #333; color: #fff; padding: 12px 24px; border-radius: 24px;
        font-size: 14px; z-index: 200; pointer-events: none;
        opacity: 0; transition: opacity .3s;
    }
    .toast.show { opacity: 1; }

    /* ---- 聊天图片 ---- */
    .msg-img {
        margin-top: 8px; border-radius: 12px; max-width: 100%;
        max-height: 300px; cursor: pointer; display: block;
        border: 1px solid #333;
    }
    .msg-img:active { opacity: 0.8; }

    /* ---- 图片灯箱 ---- */
    .lightbox {
        display: none; position: fixed; inset: 0; z-index: 300;
        background: rgba(0,0,0,.9); justify-content: center;
        align-items: center; flex-direction: column;
    }
    .lightbox.show { display: flex; }
    .lightbox img { max-width: 95vw; max-height: 85vh; border-radius: 8px; }
    .lightbox .close-btn {
        position: absolute; top: 16px; right: 20px; width: 44px; height: 44px;
        background: rgba(255,255,255,.2); border: none; border-radius: 50%;
        color: #fff; font-size: 24px; cursor: pointer;
        display: flex; align-items: center; justify-content: center;
    }
    .lightbox .info-text { color: #aaa; margin-top: 12px; font-size: 13px; }

    /* ---- Markdown 富文本 ---- */
    .msg.agent table {
        border-collapse: collapse; width: 100%; margin: 8px 0;
        font-size: 14px;
    }
    .msg.agent th, .msg.agent td {
        border: 1px solid #333; padding: 8px 12px;
        text-align: left;
    }
    .msg.agent th { background: #0f3460; color: #4ecca3; font-weight: bold; }
    .msg.agent td { background: #16213e; }
    .msg.agent code {
        background: #0f3460; padding: 2px 6px; border-radius: 4px;
        font-family: "Consolas", "Courier New", monospace; font-size: 13px;
        color: #4ecca3;
    }
    .msg.agent pre {
        background: #0f3460; padding: 12px 16px; border-radius: 8px;
        overflow-x: auto; margin: 8px 0;
        font-family: "Consolas", "Courier New", monospace; font-size: 13px;
        line-height: 1.5;
    }
    .msg.agent pre code { background: none; padding: 0; color: #eee; }
    .msg.agent ul, .msg.agent ol { padding-left: 20px; margin: 6px 0; }
    .msg.agent li { margin: 3px 0; line-height: 1.6; }
    .msg.agent h2 { font-size: 17px; margin: 12px 0 6px; color: #4ecca3; }
    .msg.agent h3 { font-size: 15px; margin: 10px 0 4px; color: #ccc; }
    .msg.agent strong { color: #fff; font-weight: bold; }
    .msg.agent em { color: #ddd; font-style: italic; }
    .msg.agent a { color: #4ecca3; text-decoration: underline; }
    .msg.agent hr { border: none; border-top: 1px solid #333; margin: 12px 0; }
    .msg.agent blockquote {
        border-left: 3px solid #4ecca3; padding-left: 12px;
        margin: 8px 0; color: #aaa;
    }

    /* ---- 工作流视图 ---- */
    .wf-list { flex:1; overflow-y:auto; padding:12px 16px; -webkit-overflow-scrolling:touch; }
    .wf-card {
        background:#16213e; border-radius:12px; padding:14px 16px;
        margin-bottom:10px; display:flex; align-items:center; justify-content:space-between;
    }
    .wf-card .wf-info { flex:1; min-width:0; }
    .wf-card .wf-name { font-size:16px; font-weight:bold; }
    .wf-card .wf-meta { font-size:12px; color:#888; margin-top:2px; }
    .wf-card .wf-actions { display:flex; gap:8px; flex-shrink:0; }
    .wf-card .wf-actions button {
        padding:8px 14px; border-radius:16px; border:none; font-size:13px; cursor:pointer;
        min-height:36px;
    }
    /* wf-run-btn removed — execution only via chat */
    .wf-del-btn { background:#5a2d2d; color:#e74c3c; }
    .wf-del-btn:active { background:#7a3d3d; }
    .step-editor-item {
        background:#0f3460; border-radius:10px; padding:12px; margin-bottom:8px;
        cursor:grab; display:flex; gap:8px; align-items:flex-start;
    }
    .step-editor-item .drag-handle { color:#555; font-size:18px; cursor:grab; line-height:1; user-select:none; }
    .step-editor-item .step-body { flex:1; }
    .step-editor-item .step-body select, .step-editor-item .step-body input {
        width:100%; padding:8px 10px; margin:3px 0; border-radius:8px;
        border:1px solid #333; background:#16213e; color:#eee; font-size:13px;
        outline:none; font-family:inherit;
    }
    .step-editor-item .step-body select:focus, .step-editor-item .step-body input:focus { border-color:#4ecca3; }
    .step-editor-item .step-body .step-row { display:flex; gap:6px; align-items:center; }
    .step-editor-item .step-body .step-row label { font-size:12px; color:#aaa; white-space:nowrap; min-width:50px; }
    .step-editor-item .step-body .step-row .chk { min-width:auto; width:16px; height:16px; accent-color:#4ecca3; }
    .wf-progress { padding:12px 16px; }
    .wf-progress .wf-step { display:flex; align-items:center; gap:8px; padding:6px 0; font-size:14px; }
    .wf-progress .wf-step.done { color:#4ecca3; }
    .wf-progress .wf-step.running { color:#f39c12; }
    .wf-progress .wf-step.pending { color:#666; }
    .wf-progress .wf-step.failed { color:#e74c3c; }
    .wf-progress .wf-step .step-icon { width:20px; text-align:center; flex-shrink:0; }
</style>
</head>
<body>

<!-- ====== 对话视图 ====== -->
<div id="view-chat" class="view active">
    <div class="view-header">
        <div style="width:40px"></div>
        <div>
            <h1>我的电脑助手</h1>
            <div class="sub" id="status">就绪</div>
        </div>
        <div style="width:40px"></div>
    </div>
    <div class="chat-area" id="chatArea">
        <div class="msg agent">
你好！我是你的私人电脑助手

你可以让我：
- 打开应用程序（Chrome、记事本等）
- 智能搜索文件并发送到邮箱
- 获取系统信息（IP、运行进程）
- 管理通讯录并群发邮件
- 截图确认操作结果

在下方输入你的指令吧
            <div class="time">刚刚</div>
        </div>
    </div>
    <div class="quick-actions" id="quickActions"></div>
    <div class="chat-input-area">
        <textarea id="inputBox" placeholder="输入你的指令..." rows="1"
               autocomplete="off" autofocus></textarea>
        <button id="sendBtn" onclick="sendMessage()">&gt;</button>
    </div>
</div>

<!-- ====== 通讯录视图 ====== -->
<div id="view-contacts" class="view">
    <div class="view-header">
        <div style="width:40px"></div>
        <div>
            <h1>通讯录</h1>
            <div class="sub" id="contactCount">加载中...</div>
        </div>
        <button style="background:none;border:none;color:#4ecca3;font-size:22px;cursor:pointer;width:40px;height:40px"
                onclick="openContactEditor()">+</button>
    </div>
    <div class="contacts-toolbar">
        <input type="text" id="contactSearch" placeholder="搜索姓名、邮箱或分组..."
               oninput="onContactSearch()">
        <button class="search-btn" id="searchBtn" onclick="onContactSearch();pulseSearchBtn()" title="搜索">&#x1F50D;</button>
    </div>
    <div class="contact-list" id="contactList">
        <div class="empty-state">
            <div class="icon">&#x1F4C7;</div>
            <p>暂无联系人</p>
            <p style="font-size:13px;color:#555;">点击右上角 + 添加第一个联系人</p>
        </div>
    </div>
</div>

<!-- ====== 工作流视图 ====== -->
<div id="view-workflows" class="view">
    <div class="view-header">
        <div style="width:40px"></div>
        <div>
            <h1>工作流</h1>
            <div class="sub" id="wfCount">加载中...</div>
        </div>
        <div style="width:40px"></div>
    </div>
    <div class="wf-list" id="wfList">
        <div class="empty-state">
            <div class="icon">&#x1F4CB;</div>
            <p>暂无工作流模板</p>
            <p style="font-size:13px;color:#555;">在对话中说「开始录制工作流」来创建</p>
        </div>
    </div>
</div>

<!-- ====== 设置视图 ====== -->
<div id="view-settings" class="view">
    <div class="view-header">
        <div style="width:40px"></div>
        <h1>设置</h1>
        <div style="width:40px"></div>
    </div>
    <div class="settings-content">
        <div class="settings-group">
            <h3>会话信息</h3>
            <div class="row">
                <span class="label">会话 ID</span>
                <span class="value" id="settingsSessionId">-</span>
            </div>
            <div class="row">
                <span class="label">消息数量</span>
                <span class="value" id="settingsMsgCount">0</span>
            </div>
        </div>
        <div class="settings-group">
            <h3>数据管理</h3>
            <button onclick="clearChat()">清空对话记录</button>
            <button onclick="resetSession()">重置会话</button>
        </div>
        <div class="settings-group">
            <h3>🤖 DeepSeek API</h3>
            <div style="margin-bottom:8px">
                <label style="font-size:12px;color:#aaa;">API Key</label>
                <input type="password" id="settingApiKey" placeholder="sk-..."
                       style="width:100%;padding:10px;border-radius:8px;border:1px solid #333;background:#16213e;color:#eee;font-size:14px;margin-top:4px;">
            </div>
            <div style="margin-bottom:8px">
                <label style="font-size:12px;color:#aaa;">模型</label>
                <select id="settingModel" style="width:100%;padding:10px;border-radius:8px;border:1px solid #333;background:#16213e;color:#eee;font-size:14px;margin-top:4px;">
                    <option value="deepseek-v4-pro">deepseek-v4-pro</option>
                    <option value="deepseek-chat">deepseek-chat</option>
                    <option value="deepseek-reasoner">deepseek-reasoner</option>
                </select>
            </div>
        </div>
        <div class="settings-group">
            <h3>📧 邮箱 SMTP</h3>
            <div style="display:flex;gap:8px;margin-bottom:8px">
                <div style="flex:2">
                    <label style="font-size:12px;color:#aaa;">服务器</label>
                    <input type="text" id="settingSmtpServer" placeholder="smtp.163.com"
                           style="width:100%;padding:10px;border-radius:8px;border:1px solid #333;background:#16213e;color:#eee;font-size:14px;margin-top:4px;">
                </div>
                <div style="flex:1">
                    <label style="font-size:12px;color:#aaa;">端口</label>
                    <input type="number" id="settingSmtpPort" placeholder="465"
                           style="width:100%;padding:10px;border-radius:8px;border:1px solid #333;background:#16213e;color:#eee;font-size:14px;margin-top:4px;">
                </div>
            </div>
            <div style="margin-bottom:8px">
                <label style="font-size:12px;color:#aaa;">发件邮箱</label>
                <input type="email" id="settingSmtpEmail" placeholder="your@email.com"
                       style="width:100%;padding:10px;border-radius:8px;border:1px solid #333;background:#16213e;color:#eee;font-size:14px;margin-top:4px;">
            </div>
            <div style="margin-bottom:8px">
                <label style="font-size:12px;color:#aaa;">SMTP 授权码</label>
                <input type="password" id="settingSmtpPassword" placeholder="授权码（非邮箱密码）"
                       style="width:100%;padding:10px;border-radius:8px;border:1px solid #333;background:#16213e;color:#eee;font-size:14px;margin-top:4px;">
            </div>
            <button onclick="saveUserSettings()" style="width:100%;padding:12px;background:#4ecca3;color:#1a1a2e;border:none;border-radius:10px;font-size:15px;font-weight:bold;cursor:pointer;">💾 保存设置</button>
        </div>
        <div class="settings-group">
            <h3>快捷指令</h3>
            <div id="quickSettingsList"></div>
            <button onclick="openQuickEditor()" style="margin-top:8px;">+ 添加快捷指令</button>
            <button onclick="resetQuickActions()" class="warn">恢复默认</button>
        </div>
        <div class="settings-group">
            <h3>📊 Token 用量</h3>
            <div class="row"><span class="label">当前会话 Token</span><span class="value" id="usageSessionTokens">-</span></div>
            <div class="row"><span class="label">当前会话成本</span><span class="value" id="usageSessionCost">-</span></div>
            <div class="row"><span class="label">全局总 Token</span><span class="value" id="usageTotalTokens">-</span></div>
            <div class="row"><span class="label">全局总成本</span><span class="value" id="usageTotalCost">-</span></div>
            <div class="row"><span class="label">全局工具调用</span><span class="value" id="usageTotalCalls">-</span></div>
            <div class="row"><span class="label">模型</span><span class="value" id="usageModel">deepseek-v4-pro</span></div>
            <div class="row"><span class="label">平均延迟</span><span class="value" id="usageAvgLatency">-</span></div>
            <div class="row"><span class="label">最快/最慢</span><span class="value" id="usageLatencyRange">-</span></div>
            <button onclick="loadUsageStats()" style="width:100%;padding:10px;margin-top:8px;background:#0f3460;color:#ccc;border:none;border-radius:8px;cursor:pointer;">🔄 刷新用量</button>
        </div>
        <div class="settings-group">
            <h3>关于</h3>
            <div class="row">
                <span class="label">版本</span>
                <span class="value">v2.1.0</span>
            </div>
            <div class="row">
                <span class="label">功能</span>
                <span class="value">对话 / 通讯录 / 文件搜索 / 截图</span>
            </div>
        </div>
    </div>
</div>

<!-- ====== 联系人编辑模态框 ====== -->
<div class="modal-overlay" id="contactEditor">
    <div class="modal-panel">
        <h3 id="editorTitle">添加联系人</h3>
        <input type="hidden" id="editContactId">
        <input type="text" id="editName" placeholder="姓名 *">
        <input type="email" id="editEmail" placeholder="邮箱 *">
        <input type="text" id="editGroup" placeholder="分组（如：董事会、同事）">
        <input type="tel" id="editPhone" placeholder="电话（可选）">
        <textarea id="editNotes" placeholder="备注（可选）"></textarea>
        <div class="btn-row">
            <button class="btn-secondary" onclick="closeContactEditor()">取消</button>
            <button class="btn-primary" onclick="saveContact()">保存</button>
        </div>
    </div>
</div>

<!-- ====== 删除确认模态框 ====== -->
<div class="modal-overlay" id="deleteConfirm">
    <div class="modal-panel">
        <h3>确认删除</h3>
        <p style="text-align:center;margin-bottom:20px;color:#e74c3c;" id="deleteMessage">确定要删除此联系人？</p>
        <div class="btn-row">
            <button class="btn-secondary" onclick="closeDeleteConfirm()">取消</button>
            <button class="btn-danger" id="deleteConfirmBtn">删除</button>
        </div>
    </div>
</div>

<!-- ====== 快捷指令编辑模态框 ====== -->
<div class="modal-overlay" id="quickEditor">
    <div class="modal-panel">
        <h3 id="quickEditorTitle">添加快捷指令</h3>
        <input type="text" id="quickEditLabel" placeholder="按钮文字（如：发给王总）">
        <input type="text" id="quickEditCommand" placeholder="Agent 指令（如：帮我把桌面最新文件发给王总）">
        <div class="btn-row">
            <button class="btn-secondary" onclick="closeQuickEditor()">取消</button>
            <button class="btn-primary" onclick="saveQuickAction()">保存</button>
        </div>
    </div>
</div>

<!-- ====== Toast ====== -->
<div class="toast" id="toast"></div>

<!-- ====== 图片灯箱 ====== -->
<div class="lightbox" id="lightbox" onclick="closeLightbox()">
    <button class="close-btn" onclick="closeLightbox()">&times;</button>
    <img id="lightboxImg" src="" alt="截图" onclick="event.stopPropagation()">
    <div class="info-text" id="lightboxInfo"></div>
</div>

<!-- ====== 底部标签栏 ====== -->
<div class="tab-bar">
    <button class="tab active" id="tab-chat" onclick="switchView('chat')">
        <span class="tab-icon">&#x1F4AC;</span>
        <span class="tab-label">对话</span>
    </button>
    <button class="tab" id="tab-contacts" onclick="switchView('contacts')">
        <span class="tab-icon">&#x1F465;</span>
        <span class="tab-label">通讯录</span>
    </button>
    <button class="tab" id="tab-workflows" onclick="switchView('workflows')">
        <span class="tab-icon">&#x1F4CB;</span>
        <span class="tab-label">工作流</span>
    </button>
    <button class="tab" id="tab-settings" onclick="switchView('settings')">
        <span class="tab-icon">&#x2699;&#xFE0F;</span>
        <span class="tab-label">设置</span>
    </button>
</div>

<script>
// ===================================================================
// AppState — 中心化状态管理 + localStorage 持久化
// ===================================================================
const AppState = {
    sessionId: '',
    messages: [],
    contacts: [],
    groups: [],

    _load() {
        try {
            const raw = localStorage.getItem('pc-agent-state');
            if (raw) {
                const data = JSON.parse(raw);
                this.sessionId = data.sessionId || '';
                this.messages = data.messages || [];
            }
        } catch(e) {}
        if (!this.sessionId) {
            this.sessionId = localStorage.getItem('pc-agent-session') || '';
        }
    },

    _save() {
        try {
            localStorage.setItem('pc-agent-state', JSON.stringify({
                sessionId: this.sessionId,
                messages: this.messages.slice(-200),  // 最多保留200条
            }));
        } catch(e) {}
    },

    addMessage(role, text) {
        this.messages.push({ role, text, time: Date.now() });
        this._save();
    },

    clearMessages() {
        this.messages = [];
        this._save();
    }
};

// ===================================================================
// 视图管理
// ===================================================================
const VIEWS = {
    chat:     { id: 'view-chat',     tabId: 'tab-chat' },
    contacts: { id: 'view-contacts', tabId: 'tab-contacts' },
    workflows:{ id: 'view-workflows',tabId: 'tab-workflows' },
    settings: { id: 'view-settings', tabId: 'tab-settings' },
};
let currentView = 'chat';

function switchView(viewName) {
    Object.entries(VIEWS).forEach(([k, v]) => {
        document.getElementById(v.id).style.display = 'none';
        document.getElementById(v.tabId).classList.remove('active');
    });
    document.getElementById(VIEWS[viewName].id).style.display = 'flex';
    document.getElementById(VIEWS[viewName].tabId).classList.add('active');
    currentView = viewName;

    if (viewName === 'contacts') { loadContacts(); }
    if (viewName === 'workflows') { loadWorkflows(); }
    if (viewName === 'settings') { updateSettingsView(); renderQuickSettings(); }
}

// ===================================================================
// Toast 提示
// ===================================================================
let toastTimer;
function showToast(msg) {
    const el = document.getElementById('toast');
    el.textContent = msg;
    el.classList.add('show');
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => el.classList.remove('show'), 2000);
}

// ===================================================================
// 对话功能
// ===================================================================
const chatArea = document.getElementById('chatArea');
const inputBox = document.getElementById('inputBox');
const sendBtn = document.getElementById('sendBtn');
const statusEl = document.getElementById('status');
let currentAbortController = null;
let operationStartTime = 0;
const API_TOKEN = 'myagent-token-change-me';

function apiHeaders() {
    return {'Content-Type': 'application/json', 'X-API-Token': API_TOKEN};
}

inputBox.addEventListener('keydown', e => {
    if (e.key === 'Enter' && !e.shiftKey) {
        e.preventDefault();
        if (!isProcessing) sendMessage();
    }
});
inputBox.addEventListener('input', () => {
    inputBox.style.height = 'auto';
    inputBox.style.height = Math.min(inputBox.scrollHeight, 120) + 'px';
});

function restoreChatMessages() {
    const welcome = chatArea.querySelector('.msg.agent');
    chatArea.innerHTML = '';
    if (welcome) chatArea.appendChild(welcome);

    AppState.messages.forEach(m => {
        const div = document.createElement('div');
        const cls = 'msg ' + (m.role === 'user' ? 'user' : 'agent');
        div.className = cls;

        // Agent 消息渲染 Markdown，用户消息纯文本
        if (m.role === 'agent') {
            div.innerHTML = renderMarkdown(m.text);
        } else {
            div.textContent = m.text;
        }

        // 恢复截图图片
        const ssMatch = m.text.match(/screenshot_\w+_\d+\.png/);
        if (ssMatch && m.role === 'agent') {
            const img = document.createElement('img');
            img.className = 'msg-img';
            img.src = '/api/screenshot/' + ssMatch[0];
            img.alt = '截图';
            img.onclick = function(e) { e.stopPropagation(); openLightbox(img.src); };
            img.onerror = function() { this.style.display = 'none'; };
            div.appendChild(img);
        }

        const timeDiv = document.createElement('div');
        timeDiv.className = 'time';
        timeDiv.textContent = m.time ? new Date(m.time).toLocaleTimeString() : '';
        div.appendChild(timeDiv);
        chatArea.appendChild(div);
    });
    chatArea.scrollTop = chatArea.scrollHeight;
}

// ---- Markdown → HTML 转换 ----
function renderMarkdown(text) {
    // 1. 转义 HTML 防 XSS
    let html = text
        .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');

    // 2. 提取代码块，用占位符保护
    const codeBlocks = [];
    html = html.replace(/```(\w*)\n?([\s\S]*?)```/g, (_, lang, code) => {
        codeBlocks.push('<pre><code>' + code.trim() + '</code></pre>');
        return '<!--CODEBLOCK' + (codeBlocks.length - 1) + '-->';
    });

    // 3. 内联代码 `` `code` ``
    html = html.replace(/`([^`]+)`/g, '<code>$1</code>');

    // 4. 表格 — 连续 | 开头的行组合
    html = html.replace(/((?:^\|.+\|\n?)+)/gm, function(match) {
        const lines = match.trim().split('\n');
        if (lines.length < 2) return match;
        let table = '<table>';
        lines.forEach((line, i) => {
            const cells = line.split('|').filter(c => c.trim() !== '');
            const tag = (i === 0) ? 'th' : 'td';
            table += '<tr>' + cells.map(c => '<' + tag + '>' + c.trim() + '</' + tag + '>').join('') + '</tr>';
            // 跳过分隔行（第二行）
            if (i === 1 && /^[\s\-\|:]+$/.test(line.replace(/\|/g, '').trim())) {
                // 这是分隔行，移除刚才添加的行
                table = table.replace(/<tr><td.*?<\/tr>$/, '');
            }
        });
        table += '</table>';
        return table;
    });

    // 5. 标题 ## ###
    html = html.replace(/^### (.+)$/gm, '<h3>$1</h3>');
    html = html.replace(/^## (.+)$/gm, '<h2>$1</h2>');

    // 6. 粗体 **text**
    html = html.replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>');

    // 7. 斜体 *text*（不匹配列表项）
    html = html.replace(/(?<!\*)\*(?!\s)([^*\n]+?)(?<!\s)\*(?!\*)/g, '<em>$1</em>');

    // 8. 无序列表 - item
    html = html.replace(/^[\-•] (.+)$/gm, '<li>$1</li>');
    // 包裹连续的 <li>
    html = html.replace(/((?:<li>.*<\/li>\n?)+)/g, '<ul>$1</ul>');

    // 9. 有序列表 1. item
    html = html.replace(/^\d+\. (.+)$/gm, '<li>$1</li>');
    html = html.replace(/((?:<li>.*<\/li>\n?)+)/g, function(m) {
        return m.startsWith('<ul>') ? m : '<ol>' + m + '</ol>';
    });

    // 10. 链接 [text](url)
    html = html.replace(/\[([^\]]+)\]\(([^)]+)\)/g, '<a href="$2" target="_blank">$1</a>');

    // 11. 水平线 ---
    html = html.replace(/^---$/gm, '<hr>');

    // 12. 引用 >
    html = html.replace(/^&gt; (.+)$/gm, '<blockquote>$1</blockquote>');

    // 13. 换行保留
    html = html.replace(/\n\n/g, '<br><br>');
    html = html.replace(/\n/g, '<br>');

    // 14. 恢复代码块
    html = html.replace(/<!--CODEBLOCK(\d+)-->/g, (_, i) => codeBlocks[parseInt(i)]);

    // 15. 修复表格中的分隔行残留
    html = html.replace(/<table>[\s\S]*?<\/table>/g, function(t) {
        return t.replace(/<tr><td>[\s\-:\|]+<\/td><\/tr>/g, '');
    });

    return html;
}

function addMsg(text, cls) {
    const div = document.createElement('div');
    div.className = 'msg ' + cls;
    const isAgent = cls.includes('agent') && !cls.includes('user');

    // 检测截图文件路径
    const screenshotMatch = text.match(/screenshot_\w+_\d+\.png/g);
    let screenshotFile = null;
    if (screenshotMatch) {
        screenshotFile = screenshotMatch[0];
        text = text.replace(/文件:.*?screenshot_\w+_\d+\.png/g, '文件: [临时缓存]');
        text = text.replace(/C:\\[^\n]*screenshot_\w+_\d+\.png/g, '[临时缓存]');
    }

    // Agent 消息渲染 Markdown，用户消息用纯文本
    if (isAgent) {
        div.innerHTML = renderMarkdown(text);
    } else {
        div.textContent = text;
    }

    // 截图图片
    if (screenshotFile) {
        const img = document.createElement('img');
        img.className = 'msg-img';
        img.src = '/api/screenshot/' + screenshotFile;
        img.alt = '截图';
        img.onclick = function(e) { e.stopPropagation(); openLightbox(img.src); };
        img.onerror = function() { this.style.display = 'none'; };
        div.appendChild(img);
    }

    const timeDiv = document.createElement('div');
    timeDiv.className = 'time';
    timeDiv.textContent = new Date().toLocaleTimeString();
    div.appendChild(timeDiv);
    chatArea.appendChild(div);
    chatArea.scrollTop = chatArea.scrollHeight;

    const role = cls.includes('user') ? 'user' : 'agent';
    AppState.addMessage(role, text);
    return div;
}

// ---- 图片灯箱 ----
function openLightbox(src) {
    document.getElementById('lightboxImg').src = src;
    document.getElementById('lightboxInfo').textContent = '点击任意处关闭';
    document.getElementById('lightbox').classList.add('show');
}
function closeLightbox() {
    document.getElementById('lightbox').classList.remove('show');
}

async function cancelOperation() {
    if (currentAbortController) currentAbortController.abort();
    currentAbortController = null;
    resetSendMode();
    if (currentAiBubble && currentAiText) {
        currentAiBubble.textContent = currentAiText + '\n[已取消]';
        AppState.addMessage('agent', currentAiText + '\n[已取消]');
    } else {
        addMsg('操作已取消。', 'agent');
    }
    currentAiBubble = null; currentAiText = '';
    inputBox.focus();
}

let isProcessing = false;

async function sendMessage() {
    if (isProcessing) return;  // 处理中禁止发送
    const msg = inputBox.value.trim();
    if (!msg) return;
    isProcessing = true;
    sendQuick(msg).finally(() => { isProcessing = false; });
}

// ---- 流式对话 ----
let currentStatusBubble = null;
let currentAiBubble = null;
let currentAiText = '';

// 切换按钮为停止模式
function setSendingMode() {
    sendBtn.innerHTML = '⏹';
    sendBtn.classList.add('stop');
    sendBtn.onclick = cancelOperation;
    sendBtn.disabled = false;
    inputBox.disabled = true;
    statusEl.textContent = '处理中...';
    statusEl.className = 'sub';
}

function resetSendMode() {
    sendBtn.innerHTML = '&gt;';
    sendBtn.classList.remove('stop');
    sendBtn.onclick = sendMessage;
    sendBtn.disabled = false;
    inputBox.disabled = false;
    statusEl.textContent = '就绪';
    statusEl.className = 'sub';
    isProcessing = false;
}

async function sendQuick(msg) {
    addMsg(msg, 'user');
    inputBox.value = '';
    inputBox.style.height = 'auto';
    setSendingMode();
    operationStartTime = Date.now();
    currentAbortController = new AbortController();
    currentStatusBubble = null;
    currentAiBubble = null;
    currentAiText = '';

    try {
        const resp = await fetch('/api/chat/stream', {
            method: 'POST',
            headers: apiHeaders(),
            body: JSON.stringify({message: msg, session_id: AppState.sessionId}),
            signal: currentAbortController.signal,
        });

        if (!resp.ok) throw new Error('HTTP ' + resp.status);

        const reader = resp.body.getReader();
        const decoder = new TextDecoder();
        let buffer = '';

        while (true) {
            const { done, value } = await reader.read();
            if (done) break;

            buffer += decoder.decode(value, { stream: true });
            const lines = buffer.split('\n');
            buffer = lines.pop(); // 保留未完成的行

            for (const line of lines) {
                if (line.startsWith('data: ')) {
                    try {
                        const event = JSON.parse(line.slice(6));
                        processStreamEvent(event);
                    } catch(e) {}
                }
            }
        }

        // 固化 AI 气泡 — 最终渲染 Markdown
        if (currentAiBubble && currentAiText) {
            currentAiBubble.innerHTML = renderMarkdown(currentAiText);
            const screenshotMatch = currentAiText.match(/screenshot_\w+_\d+\.png/);
            if (screenshotMatch) {
                const img = document.createElement('img');
                img.className = 'msg-img';
                img.src = '/api/screenshot/' + screenshotMatch[0];
                img.alt = '截图';
                img.onclick = function(e) { e.stopPropagation(); openLightbox(img.src); };
                img.onerror = function() { this.style.display = 'none'; };
                currentAiBubble.appendChild(img);
            }
            AppState.addMessage('agent', currentAiText);
        }

        resetSendMode();
    } catch (err) {
        resetSendMode();
        if (err.name !== 'AbortError') {
            addMsg('网络错误 - 请确认智能体服务正在运行', 'agent error');
            statusEl.textContent = '连接失败';
            statusEl.className = 'sub offline';
        }
    }
    sendBtn.disabled = false; inputBox.disabled = false;
    currentAbortController = null;
    currentStatusBubble = null;
    currentAiBubble = null;
    inputBox.focus();
}

function processStreamEvent(event) {
    switch (event.type) {
        case 'thinking':
            currentStatusBubble = addStatusMsg(event.text);
            break;
        case 'tool_start':
            updateStatusBubble('start', event);
            break;
        case 'tool_end':
            updateStatusBubble('end', event);
            break;
        case 'token':
            if (!currentAiBubble) {
                currentAiBubble = createAiBubble();
            }
            currentAiText += event.text;
            currentAiBubble.innerHTML = renderMarkdown(currentAiText);
            chatArea.scrollTop = chatArea.scrollHeight;
            break;
        case 'done':
            if (event.cancelled) {
                if (currentAiBubble && currentAiText) {
                    currentAiBubble.textContent = currentAiText + '\n[已取消]';
                }
                sendBtn.disabled = false; inputBox.disabled = false;
                isProcessing = false;
                break;
            }
            if (event.session_id) {
                AppState.sessionId = event.session_id;
                localStorage.setItem('pc-agent-session', AppState.sessionId);
                AppState._save();
            }
            if (currentStatusBubble) {
                const timeDiv = document.createElement('div');
                timeDiv.className = 'time';
                timeDiv.textContent = new Date().toLocaleTimeString();
                currentStatusBubble.appendChild(timeDiv);
            }
            break;
        case 'error':
            updateStatusBubble('error', event);
            addMsg(event.message, 'agent error');
            break;
    }
}

function createAiBubble() {
    const div = document.createElement('div');
    div.className = 'msg agent';
    div.style.whiteSpace = 'pre-wrap';
    chatArea.appendChild(div);
    chatArea.scrollTop = chatArea.scrollHeight;
    return div;
}

const TOOL_ICONS = {
    search_files: '🔍', run_system_command: '⚙️', send_email_with_attachment: '📧',
    capture_screen: '📸', cleanup_screenshots: '🧹',
    add_contact: '👤', find_contact: '🔎', list_contacts: '📋',
    delete_contact: '🗑️', update_contact: '✏️', list_contact_groups: '📂', get_group_members: '👥'
};
const TOOL_LABELS = {
    search_files: '搜索文件', run_system_command: '执行命令', send_email_with_attachment: '发送邮件',
    capture_screen: '正在截图', cleanup_screenshots: '清理截图',
    add_contact: '添加联系人', find_contact: '查找联系人', list_contacts: '列出联系人',
    delete_contact: '删除联系人', update_contact: '更新联系人',
    list_contact_groups: '查看分组', get_group_members: '获取分组成员'
};

function addStatusMsg(text) {
    const div = document.createElement('div');
    div.className = 'msg agent status-msg';
    div.style.whiteSpace = 'pre-wrap';
    div.style.fontSize = '13px';
    div.style.color = '#aaa';
    div.style.borderLeft = '3px solid #4ecca3';
    div.textContent = text;
    chatArea.appendChild(div);
    chatArea.scrollTop = chatArea.scrollHeight;
    return div;
}

function updateStatusBubble(phase, event) {
    if (!currentStatusBubble) {
        currentStatusBubble = addStatusMsg('');
    }
    const lines = currentStatusBubble.textContent.split('\n').filter(l => l.trim());
    const icon = TOOL_ICONS[event.name] || '🔧';
    const label = TOOL_LABELS[event.name] || event.name;

    if (phase === 'start') {
        lines.push(icon + ' 正在' + label + '...');
    } else if (phase === 'end') {
        // 替换最后一行中的 "..." 为完成状态
        for (let i = lines.length - 1; i >= 0; i--) {
            if (lines[i].includes(label)) {
                const resultPreview = event.result ? (event.result.length > 80 ? event.result.substring(0, 80) + '...' : event.result) : '完成';
                lines[i] = '✅ ' + label + '完成';
                break;
            }
        }
    } else if (phase === 'error') {
        lines.push('❌ ' + event.message);
    }

    currentStatusBubble.textContent = lines.join('\n');
    chatArea.scrollTop = chatArea.scrollHeight;
}

// ===================================================================
// 通讯录功能
// ===================================================================
async function loadContacts() {
    try {
        const resp = await fetch('/api/contacts');
        const data = await resp.json();
        if (data.success) {
            AppState.contacts = data.contacts || [];
            AppState.groups = [];
            AppState.contacts.forEach(c => {
                if (c.group && !AppState.groups.includes(c.group)) AppState.groups.push(c.group);
                (c.groups || []).forEach(g => { if (!AppState.groups.includes(g)) AppState.groups.push(g); });
            });
            renderContactList(AppState.contacts);
            document.getElementById('contactCount').textContent = AppState.contacts.length + ' 位联系人';
        }
    } catch(e) {
        document.getElementById('contactCount').textContent = '加载失败';
    }
}

function renderContactList(contacts) {
    const list = document.getElementById('contactList');
    if (!contacts.length) {
        list.innerHTML = '<div class="empty-state"><div class="icon">&#x1F4C7;</div><p>暂无联系人</p><p style="font-size:13px;color:#555;">点击右上角 + 或告诉 Agent 添加联系人</p></div>';
        return;
    }
    list.innerHTML = contacts.map(c => {
        const allGroups = c.groups || [];
        if (c.group && !allGroups.includes(c.group)) allGroups.unshift(c.group);
        const tags = allGroups.map(g => '<span class="tag">' + escHtml(g) + '</span>').join('');
        return '<div class="contact-card">' +
            '<div class="info">' +
                '<div class="name">' + escHtml(c.name) + '</div>' +
                '<div class="email">' + escHtml(c.email) + '</div>' +
                (tags ? '<div class="tags">' + tags + '</div>' : '') +
            '</div>' +
            '<div class="actions">' +
                '<button onclick="openContactEditor(\'' + c.id + '\')" title="编辑">&#x270F;</button>' +
                '<button class="del" onclick="confirmDelete(\'' + c.id + '\',\'' + escHtml(c.name).replace(/'/g, "\\'") + '\')" title="删除">&#x2715;</button>' +
            '</div>' +
        '</div>';
    }).join('');
}

function escHtml(s) {
    const d = document.createElement('div');
    d.textContent = s;
    return d.innerHTML;
}

function onContactSearch() {
    document.getElementById('contactSearch').focus();
    const q = document.getElementById('contactSearch').value.trim().toLowerCase();
    if (!q) { renderContactList(AppState.contacts); return; }
    const filtered = AppState.contacts.filter(c =>
        c.name.toLowerCase().includes(q) ||
        c.email.toLowerCase().includes(q) ||
        (c.group || '').toLowerCase().includes(q) ||
        (c.phone || '').includes(q)
    );
    renderContactList(filtered);
}

function pulseSearchBtn() {
    const btn = document.getElementById('searchBtn');
    if (!btn) return;
    btn.style.background = '#4ecca3';
    btn.style.color = '#1a1a2e';
    setTimeout(() => {
        btn.style.background = '';
        btn.style.color = '';
    }, 300);
}

function openContactEditor(contactId) {
    const editor = document.getElementById('contactEditor');
    if (contactId) {
        const c = AppState.contacts.find(x => x.id === contactId);
        if (!c) return;
        document.getElementById('editorTitle').textContent = '编辑联系人';
        document.getElementById('editContactId').value = c.id;
        document.getElementById('editName').value = c.name;
        document.getElementById('editEmail').value = c.email;
        document.getElementById('editGroup').value = c.group || '';
        document.getElementById('editPhone').value = c.phone || '';
        document.getElementById('editNotes').value = c.notes || '';
    } else {
        document.getElementById('editorTitle').textContent = '添加联系人';
        document.getElementById('editContactId').value = '';
        document.getElementById('editName').value = '';
        document.getElementById('editEmail').value = '';
        document.getElementById('editGroup').value = '';
        document.getElementById('editPhone').value = '';
        document.getElementById('editNotes').value = '';
    }
    editor.classList.add('show');
    document.getElementById('editName').focus();
}

function closeContactEditor() {
    document.getElementById('contactEditor').classList.remove('show');
}

async function saveContact() {
    const cid = document.getElementById('editContactId').value;
    const name = document.getElementById('editName').value.trim();
    const email = document.getElementById('editEmail').value.trim();
    const group = document.getElementById('editGroup').value.trim();
    const phone = document.getElementById('editPhone').value.trim();
    const notes = document.getElementById('editNotes').value.trim();

    if (!name) { showToast('请填写姓名'); return; }
    if (!email) { showToast('请填写邮箱'); return; }

    try {
        let resp;
        if (cid) {
            resp = await fetch('/api/contacts/' + cid, {
                method: 'PUT',
                headers: apiHeaders(),
                body: JSON.stringify({name, email, group, phone, notes}),
            });
        } else {
            resp = await fetch('/api/contacts', {
                method: 'POST',
                headers: apiHeaders(),
                body: JSON.stringify({name, email, group, phone, notes}),
            });
        }
        const data = await resp.json();
        if (data.success) {
            closeContactEditor();
            showToast(cid ? '联系人已更新' : '联系人已添加');
            loadContacts();
        } else {
            showToast(data.message || '操作失败');
        }
    } catch(e) {
        showToast('网络错误，请重试');
    }
}

function confirmDelete(cid, name) {
    document.getElementById('deleteMessage').textContent = '确定要删除「' + name + '」？';
    document.getElementById('deleteConfirmBtn').onclick = function() { executeDelete(cid); };
    document.getElementById('deleteConfirm').classList.add('show');
}

function closeDeleteConfirm() {
    document.getElementById('deleteConfirm').classList.remove('show');
}

async function executeDelete(cid) {
    try {
        const resp = await fetch('/api/contacts/' + cid, { method: 'DELETE' });
        const data = await resp.json();
        if (data.success) {
            closeDeleteConfirm();
            showToast('联系人已删除');
            loadContacts();
        } else {
            showToast(data.message || '删除失败');
        }
    } catch(e) {
        showToast('网络错误，请重试');
    }
}

// 关闭模态框（点击遮罩）
document.getElementById('contactEditor').addEventListener('click', function(e) {
    if (e.target === this) closeContactEditor();
});
document.getElementById('deleteConfirm').addEventListener('click', function(e) {
    if (e.target === this) closeDeleteConfirm();
});
document.getElementById('quickEditor').addEventListener('click', function(e) {
    if (e.target === this) closeQuickEditor();
});

// ===================================================================
// 设置功能
// ===================================================================
async function loadUserSettings() {
    try {
        const resp = await fetch('/api/settings');
        const data = await resp.json();
        if (data.success) {
            if (data.llm) {
                document.getElementById('settingApiKey').value = data.llm.api_key || '';
                document.getElementById('settingModel').value = data.llm.model || 'deepseek-v4-pro';
            }
            if (data.smtp) {
                document.getElementById('settingSmtpServer').value = data.smtp.server || '';
                document.getElementById('settingSmtpPort').value = data.smtp.port || 465;
                document.getElementById('settingSmtpEmail').value = data.smtp.email || '';
                document.getElementById('settingSmtpPassword').value = data.smtp.password || '';
            }
        }
    } catch(e) {}
}

async function saveUserSettings() {
    const body = {
        llm: {
            api_key: document.getElementById('settingApiKey').value.trim(),
            model: document.getElementById('settingModel').value,
        },
        smtp: {
            server: document.getElementById('settingSmtpServer').value.trim(),
            port: parseInt(document.getElementById('settingSmtpPort').value) || 465,
            email: document.getElementById('settingSmtpEmail').value.trim(),
            password: document.getElementById('settingSmtpPassword').value.trim(),
        },
    };
    try {
        const resp = await fetch('/api/settings', {
            method: 'PUT',
            headers: apiHeaders(),
            body: JSON.stringify(body),
        });
        const data = await resp.json();
        showToast(data.message || '已保存');
    } catch(e) {
        showToast('保存失败');
    }
}

async function loadUsageStats() {
    try {
        const [r1, r2] = await Promise.all([
            fetch('/api/usage?session_id=' + (AppState.sessionId || '')),
            fetch('/api/usage'),
        ]);
        const d1 = await r1.json(); const d2 = await r2.json();
        if (d1.success) {
            const u = d1.usage;
            document.getElementById('usageSessionTokens').textContent = (u.total_tokens||0).toLocaleString();
            document.getElementById('usageSessionCost').textContent = '¥' + (u.total_cost||0).toFixed(4);
        }
        if (d2.success) {
            const u = d2.usage;
            document.getElementById('usageTotalTokens').textContent = (u.total_tokens||0).toLocaleString();
            document.getElementById('usageTotalCost').textContent = '¥' + (u.total_cost||0).toFixed(4);
            document.getElementById('usageTotalCalls').textContent = (u.total_tool_calls||0).toLocaleString();
            document.getElementById('usageModel').textContent = u.model || 'deepseek-v4-pro';
            document.getElementById('usageAvgLatency').textContent = (u.avg_latency_ms||0) + 'ms';
            document.getElementById('usageLatencyRange').textContent = (u.min_latency_ms||0) + 'ms / ' + (u.max_latency_ms||0) + 'ms';
        }
    } catch(e) {}
}

function updateSettingsView() {
    document.getElementById('settingsSessionId').textContent = AppState.sessionId || '(未创建)';
    document.getElementById('settingsMsgCount').textContent = AppState.messages.length;
    loadUserSettings();
    loadUsageStats();
}

async function clearChat() {
    AppState.clearMessages();
    const welcome = chatArea.querySelector('.msg.agent');
    chatArea.innerHTML = '';
    if (welcome) chatArea.appendChild(welcome);
    showToast('对话记录已清空');
    updateSettingsView();
}

async function resetSession() {
    try {
        await fetch('/api/reset', {
            method: 'POST',
            headers: apiHeaders(),
            body: JSON.stringify({session_id: AppState.sessionId}),
        });
        AppState.sessionId = '';
        localStorage.removeItem('pc-agent-session');
        AppState.clearMessages();
        chatArea.innerHTML = '';
        // 恢复欢迎消息
        const welcomeMsg = document.createElement('div');
        welcomeMsg.className = 'msg agent';
        welcomeMsg.textContent = '会话已重置。你好！我是你的私人电脑助手，有什么可以帮你的？';
        const timeDiv = document.createElement('div');
        timeDiv.className = 'time';
        timeDiv.textContent = new Date().toLocaleTimeString();
        welcomeMsg.appendChild(timeDiv);
        chatArea.appendChild(welcomeMsg);
        showToast('会话已重置');
        updateSettingsView();
    } catch(e) {
        showToast('重置失败');
    }
}

// ===================================================================
// 工作流管理
// ===================================================================
// STEP_TYPES and EVENT_TYPE_MAP removed — workflow editing now done via chat
const _wf_dummy_removed_ = null; // placeholder
const _wf_dummy2_ = null; // placeholder
const STEP_TYPES_DEPRECATED = [
    {value:'command', label:'🖥️ 执行系统命令', fields:['command','描述','值']},
    {value:'search',  label:'🔍 搜索文件',     fields:['搜索关键词','描述','目录']},
    {value:'email',   label:'📧 发送邮件',     fields:['收件人|主题|正文|附件路径','描述']},
    {value:'capture', label:'📸 截图',         fields:['模式(full/active_window)','描述']},
    {value:'navigate',label:'🌐 打开网页',     fields:['URL','描述']},
    {value:'click',   label:'🖱️ 点击元素',    fields:['选择器','描述']},
    {value:'fill',    label:'✏️ 填写输入框',  fields:['选择器','描述']},
    {value:'upload',  label:'📎 选择文件',    fields:['选择器','描述']},
    {value:'wait',    label:'⏳ 等待加载',    fields:['选择器','描述']},
];
const EVENT_TYPE_MAP = { navigate:'navigate', click:'click', fill:'fill', upload:'upload', submit:'click', command:'command', search:'search', email:'email', capture:'capture', wait:'wait' };
let wfCurrentRunId = null;

function isPC() {
    return !(/Android|iPhone|iPad|Mobile/i.test(navigator.userAgent)) && window.innerWidth >= 768;
}

async function loadWorkflows() {
    try {
        const resp = await fetch('/api/workflows');
        const data = await resp.json();
        if (data.success) {
            renderWorkflowList(data.workflows || []);
            document.getElementById('wfCount').textContent = (data.workflows||[]).length + ' 个模板';
        }
    } catch(e) {
        document.getElementById('wfCount').textContent = '加载失败';
    }
}

function renderWorkflowList(workflows) {
    const list = document.getElementById('wfList');
    if (!workflows.length) {
        list.innerHTML = '<div class="empty-state"><div class="icon">&#x1F4CB;</div><p>暂无工作流模板</p><p style="font-size:13px;color:#555;">在对话中说「开始录制工作流」来创建</p></div>';
        return;
    }
    list.innerHTML = workflows.map(w =>
        '<div class="wf-card">' +
            '<div class="wf-info">' +
                '<div class="wf-name">'+escHtml(w.name)+'</div>' +
                '<div class="wf-meta">'+(w.steps||[]).length+' 步 · '+new Date(w.updated_at*1000).toLocaleDateString()+'</div>' +
            '</div>' +
            '<div class="wf-actions">' +
                '<button class="wf-del-btn" onclick="deleteWorkflowById(\''+w.id+'\',\''+escAttr(w.name)+'\')">✕ 删除</button>' +
            '</div>' +
        '</div>'
    ).join('');
}

let wfRecordingId = null;


function showRecordingBanner(name) {
    // 在视图顶部显示录制状态
    const banner = document.createElement('div');
    banner.id = 'recordingBanner';
    banner.style.cssText = 'position:fixed;top:0;left:0;right:0;z-index:500;background:#e74c3c;color:#fff;padding:8px 16px;display:flex;align-items:center;justify-content:space-between;font-size:14px;';
    banner.innerHTML =
        '<span>● 录制中: ' + escHtml(name) + ' — 请在浏览器窗口中操作</span>' +
        '<button onclick="stopRecording()" style="background:#fff;color:#e74c3c;border:none;padding:6px 16px;border-radius:16px;font-weight:bold;cursor:pointer;">■ 停止录制</button>';
    document.body.appendChild(banner);
}

async function stopRecording() {
    if (!wfRecordingId) return;
    const banner = document.getElementById('recordingBanner');
    if (banner) banner.innerHTML = '<span>正在分析录制内容...</span>';

    try {
        const resp = await fetch('/api/workflows/record/stop', {
            method: 'POST',
            headers: apiHeaders(),
            body: JSON.stringify({recording_id: wfRecordingId}),
        });
        const data = await resp.json();
        if (banner) banner.remove();

        if (data.success) {
            // 用 AI 分析结果填充编辑器
            showRecordedResult(data);
        } else {
            showToast(data.message || '停止录制失败');
        }
    } catch(e) { showToast('停止录制失败'); }
    wfRecordingId = null;
}

async function showRecordedResult(data) {
    const analysis = data.analysis || {};
    const steps = analysis.steps || [];
    const suggestedName = analysis.suggested_name || '录制的操作';
    if (!steps.length && data.events) {
        // AI 无分析结果时，直接用原始事件
        data.events.forEach((evt, i) => {
            steps.push({
                order: i, type: EVENT_TYPE_MAP[evt.type] || 'command',
                description: evt.description || ('步骤 '+(i+1)),
                value: evt.url || evt.value || '',
                variable: false,
            });
        });
    }
    // 自动保存（不弹编辑器，Agent 后续可学习改进）
    try {
        await fetch('/api/workflows', {
            method: 'POST',
            headers: apiHeaders(),
            body: JSON.stringify({name: suggestedName, steps: steps}),
        });
        showToast('工作流「' + suggestedName + '」已保存');
        loadWorkflows();
    } catch(e) { showToast('保存失败'); }
}

function closeWorkflowEditor() {
    document.getElementById('wfEditor').classList.remove('show');
}

function addWfStep() {
    const container = document.getElementById('wfStepsContainer');
    const idx = container.children.length;
    const div = document.createElement('div');
    div.className = 'step-editor-item';
    div.draggable = true;
    div.dataset.idx = idx;
    div.innerHTML =
        '<span class="drag-handle">⠿</span>' +
        '<div class="step-body">' +
            '<select onchange="onStepTypeChange(this)" data-idx="'+idx+'">' +
                STEP_TYPES.map(t => '<option value="'+t.value+'">'+t.label+'</option>').join('') +
            '</select>' +
            '<input type="text" placeholder="步骤描述（如：填写学号）" data-idx="'+idx+'" data-field="desc">' +
            '<input type="text" placeholder="参数值" data-idx="'+idx+'" data-field="value">' +
            '<div class="step-row">' +
                '<label><input type="checkbox" class="chk" data-idx="'+idx+'" data-field="var"> 变量</label>' +
                '<input type="text" placeholder="变量名" style="flex:1;display:none;" data-idx="'+idx+'" data-field="varName">' +
                '<input type="text" placeholder="默认值" style="flex:1;display:none;" data-idx="'+idx+'" data-field="varDefault">' +
            '</div>' +
            '<div class="step-row">' +
                '<label><input type="checkbox" class="chk" data-idx="'+idx+'" data-field="confirm"> 执行前确认</label>' +
                '<label><input type="checkbox" class="chk" data-idx="'+idx+'" data-field="output"> 结果输出到对话</label>' +
            '</div>' +
            '<button onclick="this.parentElement.parentElement.remove()" style="background:#5a2d2d;color:#e74c3c;border:none;border-radius:6px;padding:4px 10px;font-size:12px;cursor:pointer;">删除此步</button>' +
        '</div>';
    container.appendChild(div);

    // 变量复选框联动
    const varChk = div.querySelector('[data-field="var"]');
    const varInputs = div.querySelectorAll('[data-field="varName"],[data-field="varDefault"]');
    varChk.onchange = function() {
        varInputs.forEach(el => el.style.display = this.checked ? '' : 'none');
    };
}

function onStepTypeChange(sel) { /* 预留：不同类型切换不同参数表单 */ }

function collectSteps() {
    const items = document.querySelectorAll('#wfStepsContainer .step-editor-item');
    const steps = [];
    items.forEach((item, i) => {
        const sel = item.querySelector('select');
        const desc = item.querySelector('[data-field="desc"]');
        const val = item.querySelector('[data-field="value"]');
        const varChk = item.querySelector('[data-field="var"]');
        const varName = item.querySelector('[data-field="varName"]');
        const varDefault = item.querySelector('[data-field="varDefault"]');
        const confirmChk = item.querySelector('[data-field="confirm"]');
        const outputChk = item.querySelector('[data-field="output"]');
        steps.push({
            id: 's'+Date.now()+'_'+i,
            order: i,
            type: sel ? sel.value : 'command',
            description: desc ? desc.value.trim() : '',
            value: val ? val.value.trim() : '',
            variable: varChk ? varChk.checked : false,
            variable_name: varName ? varName.value.trim() : '',
            default_value: varDefault ? varDefault.value.trim() : '',
            ask_each_time: false,
            require_confirm: confirmChk ? confirmChk.checked : false,
            output: outputChk ? outputChk.checked : false,
            retry_count: 3,
            timeout: 30,
        });
    });
    return steps;
}

function populateSteps(steps) {
    const container = document.getElementById('wfStepsContainer');
    container.innerHTML = '';
    steps.forEach((s, i) => {
        addWfStep();
        const item = container.children[i];
        if (!item) return;
        const sel = item.querySelector('select');
        const desc = item.querySelector('[data-field="desc"]');
        const val = item.querySelector('[data-field="value"]');
        const varChk = item.querySelector('[data-field="var"]');
        const varName = item.querySelector('[data-field="varName"]');
        const varDefault = item.querySelector('[data-field="varDefault"]');
        const confirmChk = item.querySelector('[data-field="confirm"]');
        const outputChk = item.querySelector('[data-field="output"]');
        if (sel) sel.value = EVENT_TYPE_MAP[s.type] || s.type || 'command';
        if (desc) desc.value = s.description || '';
        if (val) val.value = s.value || '';
        if (varChk) { varChk.checked = s.variable || false; varChk.onchange(); }
        if (varName) { varName.value = s.variable_name || ''; varName.style.display = s.variable ? '' : 'none'; }
        if (varDefault) { varDefault.value = s.default_value || ''; varDefault.style.display = s.variable ? '' : 'none'; }
        if (confirmChk) confirmChk.checked = s.require_confirm || false;
        if (outputChk) outputChk.checked = s.output || false;
    });
}

async function saveWorkflow() {
    const name = document.getElementById('wfEditName').value.trim();
    if (!name) { showToast('请填写工作流名称'); return; }
    const steps = collectSteps();
    if (!steps.length) { showToast('请至少添加一个步骤'); return; }
    const wid = document.getElementById('wfEditId').value;

    try {
        const body = { name, steps };
        if (wid) body.id = wid;
        const resp = await fetch('/api/workflows', {
            method: 'POST',
            headers: {'Content-Type':'application/json'},
            body: JSON.stringify(body),
        });
        const data = await resp.json();
        if (data.success) {
            closeWorkflowEditor();
            showToast('工作流已保存');
            loadWorkflows();
        } else {
            showToast(data.message || '保存失败');
        }
    } catch(e) { showToast('网络错误'); }
}

async function editWorkflow(id) {
    if (!isPC()) { showToast('只支持在电脑编辑工作流哦~'); return; }
    try {
        const resp = await fetch('/api/workflows/' + id);
        const data = await resp.json();
        if (data.success) {
            const w = data.workflow;
            document.getElementById('wfEditorTitle').textContent = '编辑工作流';
            document.getElementById('wfEditId').value = w.id;
            document.getElementById('wfEditName').value = w.name;
            populateSteps(w.steps || []);
            document.getElementById('wfEditor').classList.add('show');
        }
    } catch(e) { showToast('加载失败'); }
}

async function deleteWorkflowById(id, name) {
    if (!confirm('确定删除「'+name+'」？')) return;
    try {
        await fetch('/api/workflows/' + id, { method: 'DELETE' });
        showToast('已删除');
        loadWorkflows();
    } catch(e) { showToast('删除失败'); }
}

// ---- 执行 ----
let wfRunData = null;

function openRunConfirm(wfId, wfName) {
    wfRunData = { id: wfId, name: wfName };
    // 加载工作流详情获取变量
    fetch('/api/workflows/' + wfId).then(r => r.json()).then(d => {
        if (!d.success) return;
        const vars = [];
        (d.workflow.steps||[]).forEach(s => {
            if (s.variable && !vars.find(v => v.name === s.variable_name)) {
                vars.push({name:s.variable_name, default:s.default_value||'', ask:s.ask_each_time});
            }
        });
        document.getElementById('wfRunTitle').textContent = '执行: '+wfName;
        const varsDiv = document.getElementById('wfRunVars');
        if (!vars.length) {
            varsDiv.innerHTML = '<p style="color:#888;text-align:center;">此工作流无需额外变量</p>';
        } else {
            varsDiv.innerHTML = vars.map(v =>
                '<div style="margin-bottom:8px;">' +
                    '<label style="font-size:13px;color:#aaa;">'+v.name+(v.default?' (默认:'+v.default+')':'')+'</label>' +
                    '<input type="text" data-var="'+v.name+'" placeholder="'+v.default+'" style="width:100%;padding:10px;border-radius:8px;border:1px solid #333;background:#16213e;color:#eee;font-size:14px;">' +
                '</div>'
            ).join('');
        }
        document.getElementById('wfRunConfirm').classList.add('show');
    });
}

function closeWfRunConfirm() {
    document.getElementById('wfRunConfirm').classList.remove('show');
}

async function confirmRunWorkflow() {
    if (!wfRunData) return;
    const vars = {};
    document.querySelectorAll('#wfRunVars [data-var]').forEach(el => {
        if (el.value.trim()) vars[el.dataset.var] = el.value.trim();
    });
    closeWfRunConfirm();

    // 显示进度面板
    const prog = document.getElementById('wfProgress');
    prog.style.display = 'block';
    prog.innerHTML = '<div style="color:#f39c12;">⏳ 正在启动工作流...</div>';
    wfCurrentRunId = null;

    try {
        const resp = await fetch('/api/workflows/' + wfRunData.id + '/run', {
            method: 'POST',
            headers: {'Content-Type':'application/json'},
            body: JSON.stringify({variables: vars, session_id: AppState.sessionId}),
        });
        const reader = resp.body.getReader();
        const decoder = new TextDecoder();
        let buffer = '';

        while (true) {
            const { done, value } = await reader.read();
            if (done) break;
            buffer += decoder.decode(value, {stream:true});
            const lines = buffer.split('\n');
            buffer = lines.pop();
            for (const line of lines) {
                if (line.startsWith('data: ')) {
                    try {
                        handleWfEvent(JSON.parse(line.slice(6)));
                    } catch(e) {}
                }
            }
        }
    } catch(e) {
        prog.innerHTML += '<div style="color:#e74c3c;">连接中断: '+e.message+'</div>';
    }
}

function handleWfEvent(evt) {
    const prog = document.getElementById('wfProgress');
    switch (evt.type) {
        case 'wf_start':
            wfCurrentRunId = evt.run_id;
            prog.innerHTML = '<div style="font-weight:bold;margin-bottom:8px;">'+evt.workflow_name+' ('+evt.total_steps+' 步)</div>';
            break;
        case 'step_start':
            prog.innerHTML += '<div class="wf-step running"><span class="step-icon">→</span> 步骤 '+(evt.step+1)+': '+evt.description+'</div>';
            prog.scrollIntoView({behavior:'smooth'});
            break;
        case 'step_done':
            prog.innerHTML = prog.innerHTML.replace(/class="wf-step running".*?<\/div>/, function(m) {
                var icon = evt.output ? '📤' : '✅';
                return m.replace('running','done').replace('→',icon);
            });
            if (evt.output && evt.result) {
                prog.innerHTML += '<div style="background:#0f3460;border-left:3px solid #4ecca3;padding:8px 12px;margin:4px 0 8px 28px;border-radius:6px;font-size:13px;white-space:pre-wrap;">'+escHtml(evt.result)+'</div>';
            }
            break;
        case 'step_error':
            prog.innerHTML = prog.innerHTML.replace(/class="wf-step running".*?<\/div>/, function(m) {
                return m.replace('running','failed').replace('→','❌') + '<div style="color:#e74c3c;font-size:12px;margin-left:28px;">'+escHtml(evt.error||'')+'</div>';
            });
            break;
        case 'wf_paused':
            prog.innerHTML += '<div style="color:#f39c12;margin-top:8px;">⚠️ '+evt.message+'</div>';
            prog.innerHTML += '<div style="margin:8px 0;display:flex;gap:8px;">' +
                '<button onclick="wfDecision(\''+(evt.run_id||wfCurrentRunId)+'\',\'retry\')" style="background:#4ecca3;color:#1a1a2e;border:none;padding:8px 16px;border-radius:16px;cursor:pointer;">重试</button>' +
                '<button onclick="wfDecision(\''+(evt.run_id||wfCurrentRunId)+'\',\'skip\')" style="background:#333;color:#ccc;border:none;padding:8px 16px;border-radius:16px;cursor:pointer;">跳过</button>' +
                '<button onclick="wfDecision(\''+(evt.run_id||wfCurrentRunId)+'\',\'stop\')" style="background:#5a2d2d;color:#e74c3c;border:none;padding:8px 16px;border-radius:16px;cursor:pointer;">终止</button>' +
            '</div>';
            break;
        case 'wf_done':
            prog.innerHTML += '<div style="color:#4ecca3;font-weight:bold;margin-top:8px;">✅ 全部完成!</div>';
            break;
        case 'wf_cancelled':
            prog.innerHTML += '<div style="color:#e74c3c;margin-top:8px;">⏹ 已终止</div>';
            break;
        case 'error':
            prog.innerHTML += '<div style="color:#e74c3c;">'+escHtml(evt.message)+'</div>';
            break;
    }
}

async function wfDecision(runId, decision) {
    const prog = document.getElementById('wfProgress');
    prog.innerHTML += '<div style="color:#888;">等待响应...</div>';
    try {
        const resp = await fetch('/api/workflows/run/' + runId + '/continue', {
            method: 'POST',
            headers: {'Content-Type':'application/json'},
            body: JSON.stringify({decision: decision}),
        });
        const reader = resp.body.getReader();
        const decoder = new TextDecoder();
        let buffer = '';
        while (true) {
            const { done, value } = await reader.read();
            if (done) break;
            buffer += decoder.decode(value, {stream:true});
            const lines = buffer.split('\n');
            buffer = lines.pop();
            for (const line of lines) {
                if (line.startsWith('data: ')) {
                    try { handleWfEvent(JSON.parse(line.slice(6))); } catch(e) {}
                }
            }
        }
    } catch(e) {
        prog.innerHTML += '<div style="color:#e74c3c;">连接中断</div>';
    }
}

document.getElementById('wfEditor').addEventListener('click', function(e) {
    if (e.target === this) closeWorkflowEditor();
});
document.getElementById('wfRunConfirm').addEventListener('click', function(e) {
    if (e.target === this) closeWfRunConfirm();
});

// ===================================================================
// 自定义快捷指令
// ===================================================================
const DEFAULT_QUICK_ACTIONS = [
    {id:'_1',label:'打开Chrome',command:'打开Chrome浏览器'},
    {id:'_2',label:'桌面文件',command:'查看桌面文件列表'},
    {id:'_3',label:'查看IP',command:'查看当前网络IP'},
    {id:'_4',label:'截图',command:'帮我截一张全屏截图'},
    {id:'_5',label:'通讯录',command:'通讯录里有哪些人'},
];

function loadQuickActions() {
    try {
        const raw = localStorage.getItem('pc-agent-quick-actions');
        return raw ? JSON.parse(raw) : [...DEFAULT_QUICK_ACTIONS];
    } catch(e) { return [...DEFAULT_QUICK_ACTIONS]; }
}

function saveQuickActions(actions) {
    localStorage.setItem('pc-agent-quick-actions', JSON.stringify(actions));
}

function renderQuickActions() {
    const container = document.getElementById('quickActions');
    if (!container) return;
    const actions = loadQuickActions();
    container.innerHTML = actions.slice(0, 6).map(a =>
        '<button onclick="sendQuick(\'' + escAttr(a.command) + '\')">' + escHtml(a.label) + '</button>'
    ).join('');
}

function escAttr(s) {
    return s.replace(/&/g,'&amp;').replace(/"/g,'&quot;').replace(/'/g,'&#39;').replace(/</g,'&lt;').replace(/>/g,'&gt;');
}

// ---- 快捷指令管理 UI（在设置视图中） ----
let editingQuickId = null;

function renderQuickSettings() {
    const list = document.getElementById('quickSettingsList');
    if (!list) return;
    const actions = loadQuickActions();
    list.innerHTML = actions.map((a, i) =>
        '<div class="contact-card" style="flex-direction:column;align-items:stretch;gap:4px;">' +
            '<div style="display:flex;justify-content:space-between;align-items:center;">' +
                '<strong>' + escHtml(a.label) + '</strong>' +
                '<div class="actions">' +
                    '<button onclick="editQuickAction(\'' + a.id + '\')" title="编辑">✏</button>' +
                    '<button class="del" onclick="deleteQuickAction(\'' + a.id + '\')" title="删除">✕</button>' +
                '</div>' +
            '</div>' +
            '<div style="font-size:12px;color:#888;">' + escHtml(a.command) + '</div>' +
        '</div>'
    ).join('');
    if (!actions.length) {
        list.innerHTML = '<div class="empty-state"><p>暂无快捷指令</p></div>';
    }
}

function openQuickEditor(id) {
    editingQuickId = id || null;
    const actions = loadQuickActions();
    const existing = id ? actions.find(a => a.id === id) : null;
    document.getElementById('quickEditLabel').value = existing ? existing.label : '';
    document.getElementById('quickEditCommand').value = existing ? existing.command : '';
    document.getElementById('quickEditorTitle').textContent = existing ? '编辑快捷指令' : '添加快捷指令';
    document.getElementById('quickEditor').classList.add('show');
    document.getElementById('quickEditLabel').focus();
}

function closeQuickEditor() {
    document.getElementById('quickEditor').classList.remove('show');
}

function saveQuickAction() {
    const label = document.getElementById('quickEditLabel').value.trim();
    const command = document.getElementById('quickEditCommand').value.trim();
    if (!label) { showToast('请填写按钮文字'); return; }
    if (!command) { showToast('请填写Agent指令'); return; }

    const actions = loadQuickActions();
    if (editingQuickId) {
        const idx = actions.findIndex(a => a.id === editingQuickId);
        if (idx >= 0) {
            actions[idx].label = label;
            actions[idx].command = command;
        }
    } else {
        actions.push({ id: 'q_' + Date.now(), label: label, command: command });
    }
    saveQuickActions(actions);
    closeQuickEditor();
    renderQuickSettings();
    renderQuickActions();
    showToast('快捷指令已保存');
}

function editQuickAction(id) { openQuickEditor(id); }

function deleteQuickAction(id) {
    let actions = loadQuickActions();
    actions = actions.filter(a => a.id !== id);
    saveQuickActions(actions);
    renderQuickSettings();
    renderQuickActions();
    showToast('快捷指令已删除');
}

function resetQuickActions() {
    saveQuickActions([...DEFAULT_QUICK_ACTIONS]);
    renderQuickSettings();
    renderQuickActions();
    showToast('已恢复默认快捷指令');
}

// ===================================================================
// 初始化
// ===================================================================
function init() {
    AppState._load();
    restoreChatMessages();
    renderQuickActions();
    updateSettingsView();
    document.getElementById('view-chat').style.display = 'flex';
}

init();
</script>
</body>
</html>"""


# ----------------------------------------------------------------
# App 工厂
# ----------------------------------------------------------------

def create_app() -> FastAPI:
    """创建并配置 FastAPI 应用。"""
    app = FastAPI(
        title="Personal PC Remote Control Agent",
        description="Your private PC assistant — control your computer from your phone",
        version="2.1.0",
    )

    # ---- 认证中间件 ----
    from backend.interfaces.rest.auth_middleware import AuthMiddleware, get_api_token
    app.add_middleware(AuthMiddleware)

    # ---- 对话 / 系统路由 ----
    app.get("/api/health")(health_check)
    app.post("/api/chat")(handle_chat)
    app.post("/api/chat/stream")(handle_chat_stream)
    app.post("/api/cancel")(cancel_process)
    app.get("/api/processes")(list_processes)
    app.post("/api/reset")(reset_session)

    # ---- 通讯录路由 ----
    app.post("/api/contacts")(create_contact)
    app.get("/api/contacts")(list_contacts)
    app.get("/api/contacts/{contact_id}")(get_contact)
    app.put("/api/contacts/{contact_id}")(update_contact)
    app.delete("/api/contacts/{contact_id}")(delete_contact_api)
    app.get("/api/groups")(list_groups)
    app.get("/api/groups/{name}/members")(get_group_members)

    # ---- 工作流路由 ----
    from backend.interfaces.rest.workflow_controller import (
        list_all_workflows, get_workflow_detail, create_or_update_workflow,
        delete_workflow_api, run_workflow_api, continue_workflow_api, list_runs,
        start_recording, stop_recording, get_recording_status,
    )
    app.get("/api/workflows")(list_all_workflows)
    app.get("/api/workflows/runs")(list_runs)
    app.get("/api/workflows/record/status")(get_recording_status)
    app.get("/api/workflows/{workflow_id}")(get_workflow_detail)
    app.post("/api/workflows")(create_or_update_workflow)
    app.post("/api/workflows/record/start")(start_recording)
    app.post("/api/workflows/record/stop")(stop_recording)
    app.delete("/api/workflows/{workflow_id}")(delete_workflow_api)
    app.post("/api/workflows/{workflow_id}/run")(run_workflow_api)
    app.post("/api/workflows/run/{run_id}/continue")(continue_workflow_api)

    # ---- A2A Agent Card ----
    @app.get("/.well-known/agent-card.json")
    async def agent_card():
        return {
            "name": "MyAgent",
            "description": "Personal PC Remote Control Agent — 私人电脑远程操控智能体",
            "version": "2.1.0",
            "capabilities": {
                "tools": 37,
                "streaming": True,
                "browser_automation": True,
                "workflow_skills": True,
                "mcp_compatible": True,
            },
            "endpoints": {
                "chat": "/api/chat",
                "chat_stream": "/api/chat/stream",
                "tools_list": "/api/mcp/list",
                "tools_call": "/api/mcp/call",
                "health": "/api/health",
            },
            "authentication": {"type": "X-API-Token", "header": "X-API-Token"},
            "url": "http://localhost:8000",
        }

    # ---- MCP 工具发现与调用 ----
    @app.post("/api/mcp/list")
    async def mcp_list_tools():
        from backend.infrastructure.mcp import get_mcp_registry
        tools = get_mcp_registry().list_tools()
        return {"success": True, "tools": tools, "count": len(tools)}

    @app.post("/api/mcp/call")
    async def mcp_call_tool(request: Request):
        try:
            body = await request.json()
        except Exception:
            return JSONResponse({"success": False, "message": "请求格式错误"}, status_code=400)
        name = body.get("name", "")
        arguments = body.get("arguments", {})
        from backend.infrastructure.mcp import get_mcp_registry
        result = get_mcp_registry().call_tool(name, arguments)
        return {
            "success": result.success,
            "output": result.output,
            "error": result.error,
            "metadata": result.metadata,
        }

    # ---- 用户设置 ----
    from backend.interfaces.rest.settings_controller import get_settings, update_settings
    app.get("/api/settings")(get_settings)
    app.put("/api/settings")(update_settings)

    # ---- Token 用量 ----
    @app.get("/api/usage")
    async def get_token_usage(session_id: str = ""):
        from backend.observability.token_tracker import TokenTracker
        t = TokenTracker.get()
        if session_id:
            return {"success": True, "usage": t.get_session_stats(session_id)}
        return {"success": True, "usage": t.get_global_stats()}

    # ---- 截图服务（读 → 返回 → 即删） ----
    @app.get("/api/screenshot/{filename}")
    async def serve_screenshot(filename: str):
        screenshot_dir = Path(tempfile.gettempdir()) / "MyAgent" / "screenshots"
        filepath = screenshot_dir / filename
        if not filepath.exists():
            return JSONResponse({"success": False, "message": "文件不存在或已被清理"}, status_code=404)
        # 安全检查：只允许访问截图目录中的 PNG 文件
        if not filename.endswith(".png") or ".." in filename or "/" in filename or "\\" in filename:
            return JSONResponse({"success": False, "message": "无效的文件名"}, status_code=400)
        with open(filepath, "rb") as f:
            data = f.read()
        filepath.unlink(missing_ok=True)
        return Response(content=data, media_type="image/png")

    @app.get("/", response_class=HTMLResponse)
    async def web_ui():
        return HTMLResponse(content=WEB_UI_HTML)

    return app


# ----------------------------------------------------------------
# 模块级 app（供 uvicorn 引用: server:app）
# ----------------------------------------------------------------

app = create_app()


# ----------------------------------------------------------------
# 启动入口
# ----------------------------------------------------------------

if __name__ == "__main__":
    import uvicorn

    banner = """
========================================================
  Personal PC Remote Control Agent  v2.1
  Web UI:  http://<your-ip>:8000
  Chat:    http://<your-ip>:8000/api/chat
  Contacts:http://<your-ip>:8000/api/contacts
  Health:  http://<your-ip>:8000/api/health
========================================================
"""
    print(banner.strip())

    uvicorn.run(
        "backend.interfaces.rest.server:app",
        host="0.0.0.0",
        port=8000,
        log_level="info",
    )
