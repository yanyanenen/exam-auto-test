"""启动测试靶场服务：python exam_system/run_server.py"""
import sys
from pathlib import Path
from urllib.parse import urlparse

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import config

# 模块级别导出 app，供 main.py 的 `from exam_system.run_server import app` 复用
from exam_system.server import app

if __name__ == "__main__":
    import uvicorn
    parsed = urlparse(config.BASE_URL)
    host = parsed.hostname or "127.0.0.1"
    port = parsed.port or 8000
    print(f"测试靶场启动: http://{host}:{port}  Swagger: http://{host}:{port}/docs")
    uvicorn.run(app, host=host, port=port, log_level="warning")
