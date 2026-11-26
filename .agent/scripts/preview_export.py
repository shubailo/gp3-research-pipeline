"""Serve one research export on loopback, or check one file on that server."""
import argparse
import hashlib
from functools import partial
from http.client import HTTPConnection, HTTPException
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import os
from pathlib import Path
import socket
import sys

HOST = "127.0.0.1"


class PreviewServer(ThreadingHTTPServer):
    allow_reuse_address = os.name != "nt"
    allow_reuse_port = False

    def server_bind(self):
        if os.name == "nt":
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()


class ExportHandler(SimpleHTTPRequestHandler):
    def list_directory(self, path):
        self.send_error(404, "Choose an exported file")
        return None

    def send_head(self):
        target = Path(self.translate_path(self.path))
        if target.is_dir():
            for index in ("index.html", "index.htm"):
                if (target / index).is_file():
                    target = target / index
                    break
        if not target.resolve().is_relative_to(Path(self.directory).resolve()):
            self.send_error(404, "File is outside the export")
            return None
        return super().send_head()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    serve = commands.add_parser("serve")
    serve.add_argument("--directory", type=Path, required=True)
    serve.add_argument("--port", type=int, default=0)
    check = commands.add_parser("check")
    check.add_argument("--port", type=int, required=True)
    check.add_argument("--path", required=True)
    check.add_argument("--expect-file", type=Path, help="Compare served bytes with this export")
    args = parser.parse_args()

    if not 0 <= args.port <= 65535 or (args.command == "check" and args.port == 0):
        parser.error("Choose a valid local port")
    try:
        if args.command == "check":
            if not args.path.startswith("/") or args.path.startswith("//"):
                parser.error("Expected a URL path for the selected export")
            connection = HTTPConnection(HOST, args.port, timeout=3)
            try:
                connection.request("GET" if args.expect_file else "HEAD", args.path)
                result = connection.getresponse()
                print(result.status, result.reason)
                if result.status != 200:
                    return 1
                if args.expect_file:
                    with args.expect_file.open("rb") as expected:
                        digest = hashlib.file_digest(expected, "sha256").digest()
                    if digest != hashlib.file_digest(result, "sha256").digest():
                        print("Preview content differs from the selected file", file=sys.stderr)
                        return 1
                return 0
            finally:
                connection.close()

        directory = args.directory.resolve(strict=True)
        if not directory.is_dir():
            parser.error("Expected an export directory")
        handler = partial(ExportHandler, directory=str(directory))
        with PreviewServer((HOST, args.port), handler) as server:
            print(f"Serving HTTP on {HOST} port {server.server_port}", flush=True)
            try:
                server.serve_forever()
            except KeyboardInterrupt:
                pass
        return 0
    except (OSError, ValueError, HTTPException) as exc:
        print(f"Preview: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
