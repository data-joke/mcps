"""豆包生图 MCP 服务器：通过 NewAPI 中转调用火山方舟 Doubao Seedream 系列生图模型。

设计要点：
- 中转地址与 API Key 全部来自环境变量，代码中不含任何真实域名或密钥。
- 始终向上游请求 ``response_format=url``，只把图片 URL 返回给客户端，绝不返回 base64；
  图片本体是对象存储签名直链，由调用方直连下载，不占用中转带宽。
- 每次生成后自动把图片保存到本地（默认桌面，可用 save_path 指定目录或文件路径），
  避免签名 URL 约 24 小时过期后图片丢失；下载同样直连对象存储，不过中转。
"""

from __future__ import annotations

import logging
import os
import re
import shutil
import subprocess
import time
from pathlib import Path
from urllib.parse import urlparse

import httpx
from mcp.server.mcpserver import MCPServer  # mcp SDK 2.x：FastMCP 已更名 MCPServer

# stdio 模式下 stderr 不影响协议，但 httpx 的 INFO 请求日志是纯噪音，压到 WARNING
logging.getLogger("httpx").setLevel(logging.WARNING)

DEFAULT_MODEL = "doubao-seedream"
DEFAULT_SIZE = "2K"  # 官方档位 1K/1.5K/2K；注意 auto 实测仅限图层分解模式，普通生图会 400
DEFAULT_TIMEOUT_SECONDS = 120.0

# 允许的 size：预设档位（1K/1.5K/2K/3K/4K）或 "宽x高" 像素格式
# auto 不在此列：上游实测报 400 "size 'auto' is only supported with layer_decomposition"
_SIZE_PRESET_RE = re.compile(r"^(?:[1-4](?:\.5)?)[Kk]$", re.IGNORECASE)
_SIZE_PIXELS_RE = re.compile(r"^\d{2,5}[xX*]\d{2,5}$")

mcp = MCPServer("doubao-image")


def _required_env(name: str, hint: str) -> str:
    value = os.environ.get(name, "").strip()
    if not value:
        raise RuntimeError(f"缺少环境变量 {name}：{hint}")
    return value


def _api_key() -> str:
    return _required_env(
        "DOUBAO_IMAGE_API_KEY",
        "中转平台的 API 令牌（形如 sk-...）。安装时用 `claude mcp add --env` 配置，"
        "或写入系统环境变量。",
    )


def _base_url() -> str:
    url = _required_env(
        "DOUBAO_IMAGE_BASE_URL",
        "中转平台地址（形如 https://你的中转域名/v1）。安装时用 `claude mcp add --env` 配置。",
    )
    return url.rstrip("/")


def _timeout() -> float:
    """读取超时配置，配置非法时回退默认值而不是抛裸异常。"""
    raw = os.environ.get("DOUBAO_IMAGE_TIMEOUT", "").strip()
    try:
        return float(raw) if raw else DEFAULT_TIMEOUT_SECONDS
    except ValueError:
        return DEFAULT_TIMEOUT_SECONDS


def _validate_size(size: str) -> str:
    size = size.strip()
    if _SIZE_PRESET_RE.match(size):
        return size.upper()  # 归一化 "2k"/"1.5k" -> "2K"/"1.5K"，避免上游大小写敏感
    if _SIZE_PIXELS_RE.match(size):
        return size.replace("*", "x").lower()  # 归一化分隔符 "2048*2048" -> "2048x2048"
    raise RuntimeError(
        f"不支持的 size={size!r}：请用 1K/1.5K/2K/4K 预设档位或 '宽x高' 像素格式（如 2048x2048）。"
        "注意 auto 不可用（上游仅图层分解模式接受，普通生图会报 400）。"
    )


def _ext_from_url(url: str, fallback: str = ".png") -> str:
    """从 URL 路径里取扩展名（忽略 query），取不到用 fallback。"""
    ext = os.path.splitext(urlparse(url).path)[1].lower()
    return ext if ext in {".png", ".jpg", ".jpeg", ".webp"} else fallback


async def _download_to_file(client: httpx.AsyncClient, url: str, dest: Path) -> Path:
    """流式下载图片到本地文件：先写 .part 临时文件，成功后原子改名，避免留半截文件。"""
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(dest.suffix + ".part")
    try:
        async with client.stream("GET", url) as resp:
            if resp.status_code != 200:
                raise RuntimeError(f"下载失败 HTTP {resp.status_code}：{url[:120]}...")
            with open(tmp, "wb") as f:
                async for chunk in resp.aiter_bytes(64 * 1024):
                    f.write(chunk)
        tmp.replace(dest)
    finally:
        tmp.unlink(missing_ok=True)  # 失败或被改名后清理临时文件
    return dest


def _resolve_save_paths(urls: list[str], save_dir: str) -> list[Path]:
    """根据目录与 URL 列表生成本地保存路径（带时间戳文件名，防覆盖）。"""
    directory = Path(save_dir).expanduser()
    stamp = time.strftime("%Y%m%d_%H%M%S")
    return [
        directory / f"seedream_{stamp}_{i}{_ext_from_url(u)}"
        for i, u in enumerate(urls)
    ]


def _windows_desktop() -> Path | None:
    """读注册表拿 Windows 真实桌面（权威值，覆盖 OneDrive 重定向场景）。

    OneDrive 重定向后 ~/Desktop 与 ~/OneDrive/Desktop 会并存，探测顺序可能选错，
    只有注册表 User Shell Folders 指向的才是资源管理器实际使用的桌面。
    """
    try:
        import winreg  # Windows 专属模块，函数内导入保证跨平台可 import

        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders",
        ) as key:
            raw = winreg.QueryValueEx(key, "Desktop")[0]
        p = Path(os.path.expandvars(raw))
        return p if p.is_dir() else None
    except Exception:
        return None


def _desktop_dir() -> Path:
    """跨平台定位桌面目录，全部优先问各系统的权威来源，兜底常见位置/主目录。

    覆盖场景：
    - Windows：注册表权威值（含 OneDrive 重定向），探测仅作兜底
    - macOS：~/Desktop（Finder 显示名本地化，但实际目录固定为 Desktop）
    - Linux：xdg-user-dir DESKTOP（适配任意语言本地化，如 ~/桌面、~/Bureau）
    """
    home = Path.home()

    # Windows：注册表是权威（OneDrive 重定向后两个 Desktop 并存，探测会选错）
    if os.name == "nt":
        win = _windows_desktop()
        if win is not None:
            return win

    # Linux 桌面目录由 xdg-user-dirs 管理，且可被本地化成任意名字，问权威实现最稳
    if os.name != "nt":
        xdg = shutil.which("xdg-user-dir")
        if xdg:
            try:
                result = subprocess.run(
                    [xdg, "DESKTOP"], capture_output=True, text=True, timeout=3
                )
                p = Path(result.stdout.strip())
                if result.returncode == 0 and str(p) not in ("", str(home)) and p.is_dir():
                    return p
            except Exception:  # xdg 异常不影响后续探测
                pass

    for candidate in (
        home / "Desktop",
        home / "OneDrive" / "Desktop",
        home / "OneDrive" / "桌面",
        home / "桌面",
    ):
        if candidate.is_dir():
            return candidate
    return home


def _plan_save_paths(urls: list[str], save_path: str) -> list[Path]:
    """规划保存路径：留空 → 桌面；目录 → 时间戳文件名；单图 + 完整文件路径 → 原样。"""
    p = save_path.strip()
    if p:
        base = Path(p).expanduser()
        # 带后缀、非已存在目录、且只有一张图 → 视为完整文件路径
        if base.suffix and not base.is_dir() and len(urls) == 1:
            return [base]
        return _resolve_save_paths(urls, str(base))
    return _resolve_save_paths(urls, str(_desktop_dir()))


@mcp.tool()
async def generate_image(
    prompt: str,
    size: str = DEFAULT_SIZE,
    model: str = "",
    watermark: bool = False,
    save_path: str = "",
) -> str:
    """生成一张图片，返回图片 URL 并自动保存到本地（默认桌面）。

    Args:
        prompt: 画面描述，中英文均可，描述越具体效果越好。
        size: 分辨率，默认 "2K"；可选 1K/1.5K/2K/4K 预设档位或 "2048x2048" 宽高格式。
            不支持 "auto"（上游仅图层分解模式接受，普通生图会报 400）。
        model: 模型名，留空则使用服务端配置的默认模型（DOUBAO_IMAGE_MODEL）。
        watermark: 是否在图片上加 AI 水印，默认不加。
        save_path: 图片保存位置，默认保存到桌面；可指定目录（自动命名）或完整文件路径。
    """
    key = _api_key()
    base_url = _base_url()
    size = _validate_size(size)
    target_model = (model or os.environ.get("DOUBAO_IMAGE_MODEL") or DEFAULT_MODEL).strip()

    payload: dict = {
        "model": target_model,
        "prompt": prompt,
        "size": size,
        "watermark": watermark,
        # 固定要求 URL 形式返回；上游默认也是 url，这里显式声明以防变更
        "response_format": "url",
    }

    timeout = _timeout()
    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            resp = await client.post(
                f"{base_url}/images/generations",
                headers={
                    "Authorization": f"Bearer {key}",
                    "Content-Type": "application/json",
                },
                json=payload,
            )
    except httpx.TimeoutException:
        raise RuntimeError(f"生成超时（>{timeout:.0f}s），中转或上游繁忙，请稍后重试或降低 size 档位。")
    except httpx.HTTPError as exc:
        raise RuntimeError(f"请求中转失败：{exc}")

    if resp.status_code != 200:
        # 透出中转/上游的错误信息，便于定位（密钥错误、模型未配置等）
        raise RuntimeError(f"生成失败 HTTP {resp.status_code}：{resp.text[:500]}")

    try:
        body = resp.json()
    except ValueError:
        # 中转偶尔会以 200 返回网关错误页（HTML），给出可读报错而不是裸 JSONDecodeError
        raise RuntimeError(f"中转返回了非 JSON 响应（HTTP {resp.status_code}）：{resp.text[:300]}")

    data = body.get("data") or []
    urls = [item.get("url", "") for item in data if item.get("url")]
    if not urls:
        raise RuntimeError(f"上游未返回图片 URL，原始响应：{resp.text[:500]}")

    actual_model = body.get("model", target_model)
    lines = [
        f"图片已生成（模型: {actual_model}，尺寸: {data[0].get('size', size)}）",
        "",
        *[f"![generated image]({u})" for u in urls],
        "",
        *urls,
    ]

    # 生成后立即落盘（默认桌面），防止签名 URL 过期。
    # 单张保存失败不影响整体返回——URL 是主要交付物，保存失败只附加警告
    paths = _plan_save_paths(urls, save_path)
    saved: list[str] = []
    failed: list[str] = []
    async with httpx.AsyncClient(timeout=timeout) as client:
        for u, p in zip(urls, paths):
            try:
                await _download_to_file(client, u, p)
                saved.append(str(p.resolve()))
            except Exception as exc:  # 保存是锦上添花，失败不吞掉已生成的 URL
                failed.append(f"{p.name}: {exc}")
    if saved:
        lines += ["", "已保存到本地：", *saved]
    if failed:
        lines += ["", "⚠️ 部分图片保存失败（不影响上方 URL，可手动下载或重试）：", *failed]

    lines += [
        "",
        "提示：URL 为签名直链（约 24 小时失效），请及时下载保存；下载走对象存储，不占用中转带宽。",
    ]
    return "\n".join(lines)


def main() -> None:
    """stdio 传输入口（由 pyproject 的 console script 调用）。"""
    mcp.run()


if __name__ == "__main__":
    main()
