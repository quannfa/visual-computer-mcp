#!/usr/bin/env python3
import argparse
import asyncio
import os
import socket
import subprocess
import time

from mcp import Client


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def wait_for_port(port: int, timeout: float = 10.0) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.2):
                return
        except OSError:
            time.sleep(0.1)
    raise RuntimeError(f"server did not listen on port {port}")


async def check(url: str, server_name: str) -> None:
    async with Client(url) as client:
        assert client.server_info is not None
        assert client.server_info.name == server_name, client.server_info
        tools = await client.list_tools()
        names = [tool.name for tool in tools.tools]
        assert names == ["screenshot", "click", "mouse", "keyboard"], names
        print("OK", server_name, client.protocol_version, names)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("command")
    ap.add_argument("server_name")
    ns = ap.parse_args()
    port = free_port()
    p = subprocess.Popen(
        [ns.command, "--transport", "streamable-http", "--host", "127.0.0.1", "--port", str(port)],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
        text=True,
        env=dict(os.environ),
    )
    try:
        wait_for_port(port)
        asyncio.run(check(f"http://127.0.0.1:{port}/mcp", ns.server_name))
    finally:
        p.terminate()
        try:
            p.wait(timeout=5)
        except subprocess.TimeoutExpired:
            p.kill()
            p.wait()
        if p.returncode not in (0, -15):
            err = p.stderr.read() if p.stderr else ""
            raise RuntimeError(f"HTTP server exited {p.returncode}: {err}")


if __name__ == "__main__":
    main()
