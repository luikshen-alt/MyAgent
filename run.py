#!/usr/bin/env python
"""
Personal PC Remote Control Agent — 项目入口

用法:
    python run.py              # 启动 Web 服务
    python run.py --cli        # 命令行交互模式
    python run.py --help       # 查看帮助
"""
import sys
import os

# 确保项目根目录在 Python 路径中
PROJECT_ROOT = os.path.dirname(os.path.abspath(__file__))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)


def main():
    import argparse

    parser = argparse.ArgumentParser(
        description="Personal PC Remote Control Agent",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python run.py                 Start web server on port 8000
  python run.py --port 9000     Start on custom port
  python run.py --cli           Interactive command-line mode
        """,
    )
    parser.add_argument("--port", type=int, default=8000, help="Web server port (default: 8000)")
    parser.add_argument("--host", type=str, default="0.0.0.0", help="Web server host (default: 0.0.0.0)")
    parser.add_argument("--cli", action="store_true", help="Run in command-line interactive mode")

    args = parser.parse_args()

    if args.cli:
        run_cli()
    else:
        run_server(args.host, args.port)


def run_server(host: str, port: int):
    """启动 FastAPI Web 服务"""
    import uvicorn

    banner = """
========================================================
  Personal PC Remote Control Agent  v2.0
  Web UI:  http://<your-ip>:{port}
  API:     http://<your-ip>:{port}/api/chat
  Health:  http://<your-ip>:{port}/api/health
========================================================
""".format(port=port)
    print(banner.strip())

    uvicorn.run(
        "backend.interfaces.rest.server:app",
        host=host,
        port=port,
        log_level="info",
    )


def run_cli():
    """命令行交互模式"""
    from backend.domains.task_execution.pc_agent import PCAgent

    print("=" * 56)
    print("  Personal PC Remote Control Agent - CLI Mode")
    print("  Type your command, 'quit' to exit")
    print("=" * 56)
    print()

    agent = PCAgent()

    while True:
        try:
            user_input = input("You: ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nGoodbye!")
            break

        if not user_input:
            continue
        if user_input.lower() in ("quit", "exit", "q"):
            print("Goodbye!")
            break

        print("Agent: ", end="", flush=True)
        try:
            reply = agent.run(user_input)
            print(reply)
        except Exception as e:
            print(f"Error: {e}")
        print()


if __name__ == "__main__":
    main()
