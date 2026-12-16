# doubao-image-mcp

豆包 Seedream 生图 MCP 服务器：通过 NewAPI 中转调用火山方舟 Doubao Seedream 系列模型，一句 prompt 生成图片，**固定返回图片 URL（绝不返回 base64）**，可选自动下载到本地。

## 功能

- `generate_image` 工具：输入提示词 → 返回图片签名直链 + Markdown 图片语法
  - 可选 `save_dir` 参数：生成后立即下载保存到指定目录（推荐，URL 约 24h 失效）
- `download_image` 工具：把之前生成的图片 URL 补救下载到本地（默认当前工作目录，可指定目录/文件名）
- 支持 `1K / 1.5K / 2K / 4K` 档位与 `宽x高` 像素格式（默认 `2K`；官方文档的 `auto` 档实测仅限图层分解模式，普通生图不被上游接受，故未开放）
- 默认关闭 AI 水印，可通过参数开启
- 中转地址与 API Key 只从环境变量读取，代码中不含任何真实域名与密钥

> **为什么固定返回 URL？** 中转服务器带宽有限。URL 模式下中转只传输几百字节的 JSON，
> 图片本体是火山引擎对象存储（TOS）的签名直链，由客户端直连下载，**完全不占用中转带宽**。
> 本服务器的下载功能同样直连 TOS，不过中转。签名 URL 约 24 小时失效，请及时保存。

## 环境变量

| 变量 | 必填 | 默认值 | 说明 |
|---|---|---|---|
| `DOUBAO_IMAGE_BASE_URL` | ✅ | 无 | 中转平台地址，形如 `https://你的中转域名/v1` |
| `DOUBAO_IMAGE_API_KEY` | ✅ | 无 | 中转平台的 API 令牌（`sk-` 开头） |
| `DOUBAO_IMAGE_MODEL` | ❌ | `doubao-seedream` | 默认模型 |
| `DOUBAO_IMAGE_TIMEOUT` | ❌ | `120` | 生成超时（秒） |

## 安装（用户级，所有项目可用）

前置：安装 [uv](https://docs.astral.sh/uv/)（Windows：
`powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"`，或 `pip install uv`）。

**Claude Code（推荐一条命令）：**

```bash
claude mcp add --scope user doubao-image \
  --env DOUBAO_IMAGE_BASE_URL=https://你的中转域名/v1 \
  --env DOUBAO_IMAGE_API_KEY=sk-你的密钥 \
  -- uvx --from git+https://github.com/data-joke/mcps#subdirectory=doubao-image-mcp doubao-image-mcp
```

**Claude Desktop / Cursor 等标准 MCP 客户端**，在用户级配置文件的 `mcpServers` 中加入：

```json
{
  "mcpServers": {
    "doubao-image": {
      "command": "uvx",
      "args": ["--from", "git+https://github.com/data-joke/mcps#subdirectory=doubao-image-mcp", "doubao-image-mcp"],
      "env": {
        "DOUBAO_IMAGE_BASE_URL": "https://你的中转域名/v1",
        "DOUBAO_IMAGE_API_KEY": "sk-你的密钥"
      }
    }
  }
}
```

验证：`claude mcp list` 应显示 `doubao-image` 已连接。

## 国内加速（可选）

依赖约 40 个第三方包（`mcp`、`pydantic`、`httpx`、`uvicorn`、`starlette` 等，其中 pydantic-core 是几 MB 的二进制 wheel）。国内直连 PyPI 可能很慢，可用环境变量临时指定国内镜像，**按需开启、不改仓库配置**（海外用户不受影响）：

```bash
# PyPI 镜像（阿里云，只影响本次安装）
UV_DEFAULT_INDEX=https://mirrors.aliyun.com/pypi/simple/ uvx --from git+https://github.com/data-joke/mcps#subdirectory=doubao-image-mcp doubao-image-mcp
```

清华源：`https://pypi.tuna.tsinghua.edu.cn/simple`

> **注意：安装耗时的另一半在 GitHub 本身**（`uvx git+https` 要从 GitHub 拉仓库）。
> 若 GitHub 拉取缓慢或失败，可手动 clone 后改用本地路径安装，同样可叠加镜像：
>
> ```bash
> git clone https://github.com/data-joke/mcps
> UV_DEFAULT_INDEX=https://mirrors.aliyun.com/pypi/simple/ \
>   claude mcp add --scope user doubao-image \
>   --env DOUBAO_IMAGE_BASE_URL=https://你的中转域名/v1 \
>   --env DOUBAO_IMAGE_API_KEY=sk-你的密钥 \
>   -- uv --directory /本地仓库路径/doubao-image-mcp run doubao-image-mcp
> ```

## 🤖 AI Agent 安装指引（复制此提示词给 AI 即可）

> 把下面整段提示词发给你的 AI 助手（Claude Code 等），它会自动完成下载与用户级安装。

```text
请帮我从 GitHub 安装 doubao-image-mcp（豆包生图 MCP）到当前 Agent 工具，作用域必须是用户级：

1. 仓库地址：https://github.com/data-joke/mcps（本项目在 doubao-image-mcp 子目录）
   先读取该仓库的 README 了解功能与配置。
2. 检查本机是否已安装 uv；没有则先安装（Windows：
   powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"）。
3. 国内网络加速（海外网络跳过本步）：若 PyPI 依赖下载缓慢，给安装命令加环境变量前缀
   UV_DEFAULT_INDEX=https://mirrors.aliyun.com/pypi/simple/（阿里云镜像）；
   若 GitHub 仓库本身拉取失败，可 git clone 仓库到本地，启动命令改用
   uv --directory <本地仓库路径> run doubao-image-mcp（详见 README「国内加速」章节）。
4. 安装为用户级 MCP（命令里的 doubao-image 是服务器名）：
   claude mcp add --scope user doubao-image --env DOUBAO_IMAGE_BASE_URL=<中转地址> --env DOUBAO_IMAGE_API_KEY=<APIKey> -- uvx --from git+https://github.com/data-joke/mcps#subdirectory=doubao-image-mcp doubao-image-mcp
   如果当前工具不是 Claude Code，请把上述配置适配成当前工具的用户级 MCP 配置
   （等价 JSON 见仓库 README 的安装章节），并写入用户级配置文件。
5. <中转地址>（形如 https://xxx/v1）与 <APIKey>（sk- 开头令牌）都必须向我本人索取，
   严禁编造或使用占位符完成安装；两者只允许写入该 MCP 的环境变量配置，
   不允许写进任何代码或仓库文件。
6. 安装完成后验证：列出 MCP 服务器确认 doubao-image 已连接，
   再调用 generate_image 用提示词 "a cute cat" 生成一张 1K 测试图并给我图片 URL。
```

## 使用示例

安装后直接对 AI 说：

> 用 doubao-image 生成一张 2K 图片：雨后清晨的江南小巷，青石板路反着光，一位撑伞的背影，保存到 D:\pics

> 把刚才那张图的 URL 下载到桌面

## 图片会直接显示吗？

取决于客户端是否把 Markdown 渲染成图片：能渲染 Markdown 的客户端会把返回里的
`![generated image](url)` 直接显示成图片；不能渲染的客户端则显示可点击的 URL 文本。
返回内容里两种形式都有，若你的客户端不显示图片，点击/复制 URL 即可，或用 `download_image` 落盘查看。

## 安全提醒

- 本仓库不含任何真实域名配置与密钥；两者只存在于你本机的环境变量/客户端配置中，请勿提交到任何仓库。
- 若密钥泄露，请立即在中转平台重置。

## License

MIT
