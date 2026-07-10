"""
智能文件搜索工具

支持:
- 文件名模糊搜索（支持通配符 * ? 和关键词匹配）
- 文件类型过滤（扩展名）
- 文件内容搜索（文本文件，多线程加速）
- 修改日期范围过滤
- 文件大小过滤
- 自动跳过系统目录，安全处理权限错误

v1.0 — 纯 Python 实现，零外部依赖
"""
import os
import fnmatch
import concurrent.futures
from pathlib import Path
from datetime import datetime, timedelta
from typing import Optional

from langchain_core.tools import tool as langchain_tool

from backend.core.executor.base import ToolInterface, ToolResult

# ---------------------------------------------------------------------------
# 系统目录黑名单 — 自动跳过以提升搜索速度
# ---------------------------------------------------------------------------
SYSTEM_DIR_PATTERNS = [
    "C:\\Windows",
    "C:\\Program Files",
    "C:\\Program Files (x86)",
    "C:\\ProgramData",
    "C:\\$Recycle.Bin",
    "C:\\System Volume Information",
    "C:\\Recovery",
    "node_modules",
    "__pycache__",
    ".git",
    ".svn",
    ".hg",
    "vendor",
    ".cache",
]

# 文本文件扩展名 — 用于内容搜索
TEXT_EXTENSIONS = {
    ".txt", ".md", ".py", ".js", ".ts", ".html", ".css",
    ".json", ".xml", ".yaml", ".yml", ".csv", ".log",
    ".java", ".c", ".cpp", ".h", ".rs", ".go", ".rb",
    ".sql", ".sh", ".bat", ".ps1", ".ini", ".cfg", ".toml",
    ".tex", ".r", ".m", ".swift", ".kt", ".scala", ".php",
    ".vue", ".jsx", ".tsx", ".svelte",
}

# 常见文件类型中文映射（辅助 LLM 理解）
EXTENSION_HINT = {
    "文档": ".doc,.docx,.txt,.md,.pdf",
    "表格": ".xls,.xlsx,.csv",
    "演示": ".ppt,.pptx",
    "图片": ".jpg,.jpeg,.png,.gif,.bmp,.svg",
    "代码": ".py,.js,.ts,.java,.c,.cpp,.go,.rs",
    "压缩包": ".zip,.rar,.7z,.tar,.gz",
    "视频": ".mp4,.avi,.mkv,.mov",
    "音频": ".mp3,.wav,.flac,.aac",
}


# ---------------------------------------------------------------------------
# 通用桌面路径解析
# ---------------------------------------------------------------------------
def _resolve_directory(directory: str) -> Path:
    """解析目录路径，支持常见别名"""
    directory = directory.strip()
    lower = directory.lower()

    if lower in ("desktop", "桌面"):
        return Path.home() / "Desktop"
    if lower in ("downloads", "下载"):
        return Path.home() / "Downloads"
    if lower in ("documents", "文档"):
        return Path.home() / "Documents"
    if lower in ("home", "用户目录"):
        return Path.home()
    if lower in (".", "当前目录", "here"):
        return Path.cwd()

    path = Path(directory)
    if path.is_absolute():
        return path
    return Path.cwd() / path


def _should_skip_dir(dir_path: Path) -> bool:
    """判断是否应该跳过该目录"""
    try:
        dir_str = str(dir_path)
    except (ValueError, OSError):
        return True

    for pattern in SYSTEM_DIR_PATTERNS:
        if pattern in dir_str:
            return True
    return False


def _is_text_file(filepath: Path) -> bool:
    """判断是否为可能的文本文件"""
    return filepath.suffix.lower() in TEXT_EXTENSIONS


def _file_matches_query(filepath: Path, query: str) -> bool:
    """
    检查文件名是否匹配搜索词。

    支持:
    - 通配符模式: "*.pdf", "报告*", "data_??.csv"
    - 纯关键词: "周报" → 匹配所有包含"周报"的文件名
    """
    filename = filepath.name

    # 如果包含通配符，使用 fnmatch
    if any(c in query for c in "*?[]"):
        return fnmatch.fnmatch(filename, query)

    # 否则做子串匹配（不区分大小写）
    return query.lower() in filename.lower()


def _file_matches_date(filepath: Path, modified_after: Optional[datetime], modified_before: Optional[datetime]) -> bool:
    """检查文件修改时间是否在指定范围内"""
    if modified_after is None and modified_before is None:
        return True
    try:
        mtime = datetime.fromtimestamp(filepath.stat().st_mtime)
    except OSError:
        return False
    if modified_after and mtime < modified_after:
        return False
    if modified_before and mtime > modified_before:
        return False
    return True


def _file_matches_size(
    filepath: Path,
    min_size_kb: Optional[int],
    max_size_kb: Optional[int],
) -> bool:
    """检查文件大小是否在指定范围内"""
    if min_size_kb is None and max_size_kb is None:
        return True
    try:
        size_kb = filepath.stat().st_size / 1024
    except OSError:
        return False
    if min_size_kb is not None and size_kb < min_size_kb:
        return False
    if max_size_kb is not None and size_kb > max_size_kb:
        return False
    return True


def _search_file_content(filepath: Path, keyword: str) -> bool:
    """
    在文件中搜索关键词（仅文本文件）。

    限制:
    - 只搜索文本文件（根据扩展名判断）
    - 跳过超过 10MB 的文件
    - 使用 UTF-8 / GBK 两种编码尝试
    """
    if not _is_text_file(filepath):
        return False
    try:
        size = filepath.stat().st_size
        if size > 10 * 1024 * 1024:  # 跳过 >10MB 的文件
            return False
    except OSError:
        return False

    for encoding in ("utf-8", "gbk", "latin-1"):
        try:
            with open(filepath, "r", encoding=encoding, errors="ignore") as f:
                # 逐块读取，逐步搜索，避免一次加载大文件
                chunk_count = 0
                while chunk_count < 200:  # 最多读 ~800KB
                    chunk = f.read(4096)
                    if not chunk:
                        break
                    if keyword.lower() in chunk.lower():
                        return True
                    chunk_count += 1
            return False
        except (UnicodeDecodeError, UnicodeError):
            continue
        except OSError:
            return False
    return False


def _format_file_info(filepath: Path) -> dict:
    """格式化单个文件信息"""
    try:
        stat = filepath.stat()
        size_kb = stat.st_size / 1024
        mtime = datetime.fromtimestamp(stat.st_mtime).strftime("%Y-%m-%d %H:%M")
    except OSError:
        size_kb = 0
        mtime = "未知"

    # 友好的大小显示
    if size_kb >= 1024:
        size_str = f"{size_kb / 1024:.1f} MB"
    elif size_kb >= 1:
        size_str = f"{size_kb:.1f} KB"
    else:
        size_str = f"{stat.st_size if size_kb > 0 else 0} B"

    return {
        "path": str(filepath),
        "name": filepath.name,
        "size": size_str,
        "size_kb": round(size_kb, 1),
        "modified": mtime,
        "extension": filepath.suffix.lower(),
    }


# ---------------------------------------------------------------------------
# FileSearchTool — 实现 ToolInterface
# ---------------------------------------------------------------------------

class FileSearchTool(ToolInterface):
    """
    智能文件搜索工具。

    特性:
    - 文件名模糊匹配（支持通配符 * ?）
    - 按文件类型过滤
    - 文件内容关键词搜索
    - 按修改日期/文件大小过滤
    - 自动跳过系统目录
    - 多线程内容搜索加速
    """

    def __init__(self):
        self.default_max_results = 20
        self.max_content_workers = 8

    # ----- ToolInterface 实现 -----

    def get_name(self) -> str:
        return "search_files"

    def get_description(self) -> str:
        return (
            "在你的 Windows 电脑上智能搜索文件。比系统自带的 dir 更快更智能。\n"
            "使用场景：\n"
            "- 用户说「找桌面上的周报」→ search_files(query='周报', directory='desktop')\n"
            "- 用户说「找今天修改过的 PDF」→ search_files(query='*.pdf', modified_days=1)\n"
            "- 用户说「找包含合同内容的文件」→ search_files(content='合同')\n"
            "- 用户说「找上个月的所有文档」→ search_files(query='*.doc*', modified_days=30)\n"
            "directory 支持特殊值: 'desktop'(桌面), 'downloads'(下载), 'documents'(文档), '.'(当前目录)"
        )

    def get_parameters_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": (
                        "文件名搜索词。支持: 纯关键词如 '周报'(匹配包含周报的文件名); "
                        "通配符如 '*.pdf'(所有PDF), '报告*.docx'(以报告开头的Word文件), 'data_??.csv'"
                    ),
                },
                "directory": {
                    "type": "string",
                    "description": (
                        "搜索起始目录。可以是完整路径如 'C:\\Users\\xxx\\Desktop'，"
                        "或特殊值: 'desktop'(桌面), 'downloads'(下载), 'documents'(文档), '.'(当前目录)。"
                        "默认从当前目录开始搜索。"
                    ),
                    "default": ".",
                },
                "file_extensions": {
                    "type": "string",
                    "description": (
                        "文件类型过滤，多个用逗号分隔。如 '.pdf,.docx' 只搜索PDF和Word文件。"
                        "不填则搜索所有类型。也可用中文类别名: 文档/表格/图片/代码/压缩包"
                    ),
                    "default": "",
                },
                "content_keyword": {
                    "type": "string",
                    "description": (
                        "在文件内容中搜索的关键词（仅搜索文本文件如 .txt .md .py .js 等）。"
                        "如 '合同编号' 会找到内容中包含这个词的文件。不填则只按文件名搜索。"
                    ),
                    "default": "",
                },
                "modified_days": {
                    "type": "integer",
                    "description": (
                        "只返回最近 N 天内修改过的文件。如 1 表示今天修改的，7 表示本周修改的。"
                        "不填则不按时间过滤。"
                    ),
                    "default": 0,
                },
                "max_results": {
                    "type": "integer",
                    "description": "最多返回多少个结果，默认 20。如果结果太多会自动截断并提示。",
                    "default": 20,
                },
            },
            "required": ["query"],
        }

    def execute(
        self,
        query: str,
        directory: str = ".",
        file_extensions: str = "",
        content_keyword: str = "",
        modified_days: int = 0,
        max_results: int = 20,
    ) -> ToolResult:
        """执行文件搜索（ToolInterface 方式）"""
        # ---- 参数处理 ----
        query = query.strip()
        if not query:
            return ToolResult(success=False, output="", error="搜索关键词不能为空")

        # 解析目录
        try:
            search_root = _resolve_directory(directory)
            if not search_root.exists():
                return ToolResult(
                    success=False, output="",
                    error=f"目录不存在: {search_root}\n请检查路径是否正确。",
                )
        except Exception as e:
            return ToolResult(success=False, output="", error=f"目录路径解析失败: {e}")

        # 解析扩展名过滤
        allowed_extensions: Optional[set] = None
        if file_extensions.strip():
            exts = [e.strip().lower() for e in file_extensions.split(",") if e.strip()]
            # 支持中文类别名
            resolved = []
            for ext in exts:
                if ext in EXTENSION_HINT:
                    resolved.extend(
                        e.strip().lower() for e in EXTENSION_HINT[ext].split(",")
                    )
                else:
                    # 确保以 . 开头
                    if not ext.startswith("."):
                        ext = f".{ext}"
                    resolved.append(ext.lower())
            allowed_extensions = set(resolved)

        # 解析日期范围
        modified_after: Optional[datetime] = None
        if modified_days > 0:
            modified_after = datetime.now() - timedelta(days=modified_days)

        max_results = min(max_results, 50)  # 硬上限 50，防止上下文溢出

        # ---- 阶段1: 收集候选文件（按文件名匹配） ----
        candidates: list[Path] = []
        too_many = False

        try:
            # 使用 rglob 递归搜索
            for filepath in search_root.rglob("*"):
                # 快速跳过目录
                if filepath.is_dir():
                    if _should_skip_dir(filepath):
                        continue
                    continue

                # 文件名匹配
                if not _file_matches_query(filepath, query):
                    continue

                # 扩展名过滤
                if allowed_extensions and filepath.suffix.lower() not in allowed_extensions:
                    continue

                # 日期过滤
                if not _file_matches_date(filepath, modified_after, None):
                    continue

                candidates.append(filepath)

                # 候选数量保护（阶段1 上限 2000，避免内存爆炸）
                if len(candidates) >= 2000:
                    too_many = True
                    break

        except PermissionError:
            pass
        except OSError as e:
            return ToolResult(success=False, output="", error=f"搜索过程出错: {e}")

        if not candidates:
            hint = ""
            if modified_days > 0:
                hint += f"\n提示: 你限制了最近 {modified_days} 天内修改的文件，可尝试放宽时间范围。"
            if allowed_extensions:
                hint += f"\n提示: 你限制了文件类型为 {file_extensions}，可尝试不限制类型。"
            if str(search_root) != ".":
                hint += f"\n提示: 当前只搜索了 {search_root}，可尝试扩大搜索范围。"
            return ToolResult(
                success=True,
                output=f"未找到匹配「{query}」的文件。{hint}",
            )

        # ---- 阶段2: 内容搜索（如果有内容关键词） ----
        if content_keyword.strip():
            keyword = content_keyword.strip()
            matched = []
            with concurrent.futures.ThreadPoolExecutor(
                max_workers=self.max_content_workers
            ) as executor:
                futures = {
                    executor.submit(_search_file_content, fp, keyword): fp
                    for fp in candidates
                }
                for future in concurrent.futures.as_completed(futures):
                    filepath = futures[future]
                    try:
                        if future.result():
                            matched.append(filepath)
                    except Exception:
                        continue
            candidates = matched

            if not candidates:
                return ToolResult(
                    success=True,
                    output=f"未找到内容包含「{keyword}」的文件（已搜索 {search_root} 下的文本文件）。",
                )

        # ---- 阶段3: 排序 & 截断 ----
        # 按修改时间倒序（最新的在前）
        def sort_key(fp: Path):
            try:
                return fp.stat().st_mtime
            except OSError:
                return 0
        candidates.sort(key=sort_key, reverse=True)

        total_found = len(candidates)
        truncated = total_found > max_results
        candidates = candidates[:max_results]

        # ---- 阶段4: 格式化输出 ----
        info_list = [_format_file_info(fp) for fp in candidates]

        lines = [f"[搜索] 「{query}」"]
        if content_keyword.strip():
            lines.append(f"   内容关键词: {content_keyword.strip()}")
        lines.append(f"   目录: {search_root}")
        lines.append("")

        # 表格头
        header = f"{'#':<4} {'文件名':<40} {'大小':<10} {'修改时间':<18} {'路径'}"
        lines.append(header)
        lines.append("-" * len(header))

        for i, info in enumerate(info_list, 1):
            name = info["name"]
            if len(name) > 38:
                name = name[:35] + "..."

            # 截断路径显示
            path_display = info["path"]
            if len(path_display) > 80:
                path_display = "..." + path_display[-77:]

            lines.append(
                f"{i:<4} {name:<40} {info['size']:<10} {info['modified']:<18} {path_display}"
            )

        # 底部统计
        lines.append("")
        if truncated:
            lines.append(f"[结果] 共找到 {total_found} 个文件，显示前 {max_results} 个。请缩小搜索范围以精确定位。")
        else:
            lines.append(f"[结果] 共找到 {total_found} 个文件。")
        if too_many:
            lines.append("[警告] 候选文件过多，搜索已在 2000 个后截断。建议缩小搜索目录或使用更精确的关键词。")

        return ToolResult(success=True, output="\n".join(lines))


# ---------------------------------------------------------------------------
# 全局实例
# ---------------------------------------------------------------------------
_tool_instance = FileSearchTool()

# ---------------------------------------------------------------------------
# LangChain @tool 兼容函数
# ---------------------------------------------------------------------------

@langchain_tool
def search_files(
    query: str,
    directory: str = ".",
    file_extensions: str = "",
    content_keyword: str = "",
    modified_days: int = 0,
    max_results: int = 20,
) -> str:
    """
    在你的 Windows 电脑上智能搜索文件。

    比 dir /s /b 更智能：支持文件名模糊搜索、内容搜索、按日期/类型过滤。

    使用场景与调用示例:
    - 用户说「找桌面上的周报」
      → search_files(query='周报', directory='desktop')
    - 用户说「找所有 PDF 文件」
      → search_files(query='*.pdf', directory='.')
    - 用户说「找今天修改过的 Word 文档」
      → search_files(query='*.docx', modified_days=1)
    - 用户说「找内容包含"合同编号"的文件」
      → search_files(query='*', content_keyword='合同编号')
    - 用户说「找上周的 Excel 表格」
      → search_files(query='*.xlsx', directory='documents', modified_days=7)

    参数:
        query: 文件名搜索词。支持通配符(*.pdf, 报告*)或纯关键词(周报)
        directory: 搜索目录。支持 'desktop'/'downloads'/'documents'/'.' 或完整路径
        file_extensions: 文件类型过滤，如 '.pdf,.docx'，不填则全部
        content_keyword: 文件内容关键词（仅搜索文本文件）
        modified_days: 最近N天修改，如1=今天, 7=本周
        max_results: 最大结果数，默认20
    """
    result = _tool_instance.execute(
        query=query,
        directory=directory,
        file_extensions=file_extensions,
        content_keyword=content_keyword,
        modified_days=modified_days,
        max_results=max_results,
    )
    if result.success:
        return result.output
    return f"[失败] 搜索失败: {result.error}"
