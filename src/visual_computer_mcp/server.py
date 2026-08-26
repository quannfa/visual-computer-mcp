import argparse
import importlib
import os
from typing import Annotated, Literal

from mcp.server import MCPServer
from mcp.types import CallToolResult, ImageContent, TextContent
from pydantic import Field

VERSION = "0.3.0"

GridSize = Annotated[int, Field(ge=0, le=200)]
ClickCount = Annotated[int, Field(ge=1, le=3)]
DragDuration = Annotated[int, Field(ge=0, le=5000)]

BACKENDS = {
    "linux-x11": "visual_computer_mcp.backends.linux_x11",
    "windows-wsl": "visual_computer_mcp.backends.windows_wsl",
}


def detect_backend() -> str:
    forced = os.environ.get("VISUAL_COMPUTER_MCP_BACKEND")
    if forced:
        if forced not in BACKENDS:
            raise RuntimeError(f"unknown backend: {forced}")
        return forced
    if os.environ.get("WSL_DISTRO_NAME") or "microsoft" in os.uname().release.lower():
        ps = "/mnt/c/Windows/System32/WindowsPowerShell/v1.0/powershell.exe"
        if os.path.exists(ps):
            return "windows-wsl"
    if os.environ.get("DISPLAY") or os.path.exists("/tmp/.X11-unix"):
        return "linux-x11"
    raise RuntimeError(
        "cannot auto-detect backend; set "
        "VISUAL_COMPUTER_MCP_BACKEND=linux-x11|windows-wsl"
    )


BACKEND_NAME = detect_backend()
_backend = importlib.import_module(BACKENDS[BACKEND_NAME])
_handlers = _backend.HANDLERS

mcp = MCPServer(
    name=_backend.SERVER_NAME,
    version=VERSION,
    instructions=(
        "Minimal stateless visual Computer Use server. Use screenshot to observe "
        "the desktop, then click/mouse/keyboard to interact, and screenshot again "
        "to verify the result."
    ),
)


def _content_result(blocks: list[dict]) -> CallToolResult:
    content = []
    for block in blocks:
        kind = block.get("type")
        if kind == "text":
            content.append(TextContent(type="text", text=str(block.get("text", ""))))
        elif kind == "image":
            content.append(
                ImageContent(
                    type="image",
                    data=str(block["data"]),
                    mime_type=str(block.get("mimeType", "image/png")),
                )
            )
        else:
            raise ValueError(f"unsupported backend content type: {kind!r}")
    return CallToolResult(content=content)


@mcp.tool(structured_output=False)
def screenshot(grid_rows: GridSize = 0, grid_cols: GridSize = 0) -> CallToolResult:
    """Capture the full desktop, optionally with a uniform visual grid overlay."""
    return _content_result(
        _handlers["screenshot"]({"grid_rows": grid_rows, "grid_cols": grid_cols})
    )


@mcp.tool(structured_output=False)
def click(
    x: int,
    y: int,
    button: Literal["left", "right", "middle"] = "left",
    count: ClickCount = 1,
) -> CallToolResult:
    """Move the pointer to an absolute desktop coordinate and click."""
    return _content_result(
        _handlers["click"]({"x": x, "y": y, "button": button, "count": count})
    )


@mcp.tool(structured_output=False)
def mouse(
    action: Literal["move", "scroll", "drag"],
    x: int | None = None,
    y: int | None = None,
    to_x: int | None = None,
    to_y: int | None = None,
    delta: int | None = None,
    duration_ms: DragDuration = 300,
) -> CallToolResult:
    """Move, scroll, or left-button drag using absolute desktop coordinates."""
    args = {"action": action, "duration_ms": duration_ms}
    for key, value in {
        "x": x,
        "y": y,
        "to_x": to_x,
        "to_y": to_y,
        "delta": delta,
    }.items():
        if value is not None:
            args[key] = value
    return _content_result(_handlers["mouse"](args))


@mcp.tool(structured_output=False)
def keyboard(
    action: Literal["type", "press", "hotkey"],
    text: str | None = None,
    keys: str | list[str] | None = None,
) -> CallToolResult:
    """Type text, press a key, or send a hotkey to the active application."""
    args = {"action": action}
    if text is not None:
        args["text"] = text
    if keys is not None:
        args["keys"] = keys
    return _content_result(_handlers["keyboard"](args))


def main() -> None:
    ap = argparse.ArgumentParser(description="Minimal stateless visual Computer Use MCP")
    ap.add_argument(
        "--transport",
        choices=["stdio", "streamable-http", "http"],
        default=os.environ.get("VISUAL_COMPUTER_MCP_TRANSPORT", "stdio"),
    )
    ap.add_argument(
        "--host",
        default=os.environ.get("VISUAL_COMPUTER_MCP_HOST", "127.0.0.1"),
        help="Streamable HTTP bind host",
    )
    ap.add_argument(
        "--port",
        type=int,
        default=int(os.environ.get("VISUAL_COMPUTER_MCP_PORT", "8000")),
        help="Streamable HTTP bind port",
    )
    ap.add_argument(
        "--path",
        default=os.environ.get("VISUAL_COMPUTER_MCP_PATH", "/mcp"),
        help="Streamable HTTP endpoint path",
    )
    ap.add_argument("--version", action="store_true")
    ns = ap.parse_args()

    if ns.version:
        print(VERSION)
        return

    transport = "streamable-http" if ns.transport == "http" else ns.transport
    if transport == "stdio":
        mcp.run(transport="stdio")
        return

    mcp.run(
        transport="streamable-http",
        host=ns.host,
        port=ns.port,
        streamable_http_path=ns.path,
        stateless_http=True,
        json_response=True,
    )


if __name__ == "__main__":
    main()
