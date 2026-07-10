"""
邮件发送工具

从原 tools.py 迁移，实现 ToolInterface 接口。
通过 SMTP 发送带附件的邮件。
"""
import os
import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from email.mime.base import MIMEBase
from email import encoders
from email.header import Header
from typing import Optional

from langchain_core.tools import tool as langchain_tool

from backend.core.executor.base import ToolInterface, ToolResult
from backend.config.settings import Settings


class EmailSenderTool(ToolInterface):
    """
    SMTP 邮件发送工具。

    支持:
    - 纯文本邮件
    - 带附件的邮件（自动 Base64 编码）
    - QQ/163/Gmail 等主流邮箱
    """

    def __init__(self):
        settings = Settings.get_instance()
        self.smtp_server = settings.smtp.server
        self.smtp_port = settings.smtp.port
        self.sender_email = settings.smtp.email
        self.sender_password = settings.smtp.password

    # ----- ToolInterface 实现 -----

    def get_name(self) -> str:
        return "send_email_with_attachment"

    def get_description(self) -> str:
        return (
            "发送一封电子邮件，可选择附带一个文件作为附件。\n"
            "使用场景：用户要求把某个文件发送到邮箱时，先找到文件路径，"
            "再用此工具发送。也可以发送纯文字邮件。"
        )

    def get_parameters_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "to_email": {
                    "type": "string",
                    "description": "收件人邮箱地址",
                },
                "subject": {
                    "type": "string",
                    "description": "邮件主题",
                },
                "body": {
                    "type": "string",
                    "description": "邮件正文内容",
                },
                "attachment_path": {
                    "type": "string",
                    "description": "附件文件的完整绝对路径（可选）",
                },
            },
            "required": ["to_email", "subject", "body"],
        }

    def execute(
        self,
        to_email: str,
        subject: str,
        body: str,
        attachment_path: Optional[str] = None,
    ) -> ToolResult:
        """发送邮件（ToolInterface 方式）"""
        # 校验配置
        if not self.sender_email or not self.sender_password:
            return ToolResult(
                success=False,
                output="",
                error="未配置发件邮箱。请在 .env 文件中设置 SENDER_EMAIL 和 SENDER_PASSWORD",
            )

        # 校验附件
        if attachment_path and not os.path.isfile(attachment_path):
            return ToolResult(
                success=False,
                output="",
                error=f"附件文件不存在: {attachment_path}",
            )

        try:
            # 构建邮件
            msg = MIMEMultipart()
            msg["From"] = self.sender_email
            msg["To"] = to_email
            msg["Subject"] = Header(subject, "utf-8")
            msg.attach(MIMEText(body, "plain", "utf-8"))

            # 添加附件
            if attachment_path:
                filename = os.path.basename(attachment_path)
                with open(attachment_path, "rb") as f:
                    part = MIMEBase("application", "octet-stream")
                    part.set_payload(f.read())
                encoders.encode_base64(part)
                part.add_header(
                    "Content-Disposition",
                    "attachment",
                    filename=("utf-8", "", filename),
                )
                msg.attach(part)

            # 发送
            if self.smtp_port == 465:
                with smtplib.SMTP_SSL(self.smtp_server, self.smtp_port, timeout=30) as server:
                    server.login(self.sender_email, self.sender_password)
                    server.sendmail(self.sender_email, to_email, msg.as_string().encode("utf-8"))
            else:
                with smtplib.SMTP(self.smtp_server, self.smtp_port, timeout=30) as server:
                    server.starttls()
                    server.login(self.sender_email, self.sender_password)
                    server.sendmail(self.sender_email, to_email, msg.as_string().encode("utf-8"))

            result_text = f"✅ 邮件发送成功!\n  收件人: {to_email}\n  主题: {subject}"
            if attachment_path:
                size_kb = os.path.getsize(attachment_path) / 1024
                result_text += f"\n  附件: {os.path.basename(attachment_path)} ({size_kb:.1f} KB)"

            return ToolResult(success=True, output=result_text)

        except smtplib.SMTPAuthenticationError:
            return ToolResult(
                success=False, output="",
                error="SMTP 认证失败，请检查邮箱地址和 SMTP 授权码",
            )
        except smtplib.SMTPConnectError:
            return ToolResult(
                success=False, output="",
                error=f"无法连接 SMTP 服务器 {self.smtp_server}:{self.smtp_port}",
            )
        except Exception as e:
            return ToolResult(success=False, output="", error=f"{type(e).__name__}: {str(e)}")


# ----------------------------------------------------------------
# LangChain @tool 兼容函数
# ----------------------------------------------------------------

_tool_instance = EmailSenderTool()


@langchain_tool
def send_email_with_attachment(
    to_email: str,
    subject: str,
    body: str,
    attachment_path: Optional[str] = None,
) -> str:
    """
    发送一封电子邮件，可选择附带一个文件作为附件。

    使用场景：
    - 用户说"把我桌面上的报告.pdf发到我的邮箱" → 先找到文件路径，再发送
    - 用户说"把这段文字发邮件给我" → 直接发送文字邮件

    参数:
        to_email: 收件人邮箱地址
        subject: 邮件主题
        body: 邮件正文内容
        attachment_path: 附件文件的完整绝对路径（可选）
    """
    result = _tool_instance.execute(
        to_email=to_email,
        subject=subject,
        body=body,
        attachment_path=attachment_path,
    )
    if result.success:
        return result.output
    return f"❌ 邮件发送失败: {result.error}"
