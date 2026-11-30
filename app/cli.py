"""inkpostor serve [--host H] [--port P] | init — serveur de production, création de la base."""
import argparse

import uvicorn

from app import config, db


def main() -> None:
    parser = argparse.ArgumentParser(prog="inkpostor")
    sub = parser.add_subparsers(dest="cmd", required=True)
    serve = sub.add_parser("serve")
    serve.add_argument("--host", default=config.HOST)
    serve.add_argument("--port", type=int, default=config.PORT)
    sub.add_parser("init")
    args = parser.parse_args()
    if args.cmd == "init":
        db.init()
    else:
        uvicorn.run("app.main:app", host=args.host, port=args.port, proxy_headers=True)
