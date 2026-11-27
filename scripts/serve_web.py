"""Development launcher supporting the preview manager's standard flags."""
import argparse
import uvicorn

parser = argparse.ArgumentParser()
parser.add_argument("--host", default="127.0.0.1")
parser.add_argument("--port", type=int, default=8000)
parser.add_argument("--strictPort", action="store_true")
args = parser.parse_args()
# Uvicorn always fails when the requested port is occupied (strict behavior).
uvicorn.run("src.web:app", host=args.host, port=args.port)
