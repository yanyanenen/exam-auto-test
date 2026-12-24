"""启动测试靶场服务：python exam_system/run_server.py"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

# 模块级别导出 app，供 main.py 的 `from exam_system.run_server import app` 复用
from exam_system.server import app

if __name__ == "__main__":
    import uvicorn
    print("测试靶场启动: http://127.0.0.1:8000  Swagger: http://127.0.0.1:8000/docs")
    uvicorn.run(app, host="127.0.0.1", port=8000, log_level="warning")
