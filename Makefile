# MyAgent — Personal PC Remote Control Agent
# Usage: make <target>

PYTHON = D:/Anaconda/envs/MyAgent/python
PORT = 8000

.PHONY: dev start stop clean test eval

# 启动开发服务器
dev:
	$(PYTHON) run.py --port $(PORT)

# 后台启动
start:
	$(PYTHON) run.py --port $(PORT) &

# 停止服务
stop:
	@netstat -ano 2>/dev/null | grep ":$(PORT)" | grep LISTENING | awk '{print $$NF}' | xargs -r taskkill //F //PID

# 清理临时文件
clean:
	rm -rf storage/screenshots storage/traces storage/token_usage.jsonl storage/__pycache__
	find . -type d -name "__pycache__" -exec rm -rf {} + 2>/dev/null || true

# 安装依赖
install:
	$(PYTHON) -m pip install -r requirements.txt

# 运行评测
eval:
	$(PYTHON) -c "from evaluation.eval_runner import EvalRunner; r = EvalRunner(); r.create_sample_dataset(); print(f'Created {len(r.cases)} eval cases')"

# CLI 模式
cli:
	$(PYTHON) run.py --cli

# 查看 Token 用量
usage:
	curl -s http://localhost:$(PORT)/api/usage | $(PYTHON) -m json.tool
