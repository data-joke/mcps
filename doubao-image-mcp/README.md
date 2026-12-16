# doubao-image-mcp

基于豆包 Seedream 的文生图 MCP 服务器：给 AI 一句画面描述，即可生成图片并返回可访问的图片链接，可选自动保存到本地。

| 工具 | 说明 |
|---|---|
| `generate_image` | 生成图片，返回图片 URL 并自动保存到本地（默认桌面）。参数：`prompt`（画面描述，必填）、`size`（`1K`/`1.5K`/`2K`（默认）/`4K` 或 `宽x高`）、`model`（留空用默认）、`watermark`（默认不加）、`save_path`（保存位置：默认桌面，可指定目录或完整文件路径） |

## 安装

把下面整段提示词发给你的 AI 助手（Claude Code、Cursor 等均可），它会自动完成安装：

```text
请帮我安装 doubao-image-mcp（一个生成图片的 MCP 服务器），要求安装为用户级配置（对所有项目生效）：

1. 项目地址：https://github.com/data-joke/mcps 仓库下的 doubao-image-mcp 子目录，先阅读其中的 README.md。
2. 确保本机可以运行 uvx 命令（uv 工具链）；没有则先安装 uv：
   - macOS / Linux：curl -LsSf https://astral.sh/uv/install.sh | sh
   - Windows：powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
3. 服务启动命令为：
   uvx --from 'git+https://github.com/data-joke/mcps#subdirectory=doubao-image-mcp' doubao-image-mcp
   所有 MCP 客户端的用户级配置通用形态如下，请按当前工具的规则适配写入（Claude Code 可直接用
   claude mcp add --scope user 逐项传入；其他工具写入其用户级 mcpServers 配置文件；
   若当前工具只支持在界面里手动添加，则把适配好的 JSON 展示出来，引导我粘贴保存）：
   {
     "mcpServers": {
       "doubao-image": {
         "command": "uvx",
         "args": ["--from", "git+https://github.com/data-joke/mcps#subdirectory=doubao-image-mcp", "doubao-image-mcp"],
         "env": { "DOUBAO_IMAGE_BASE_URL": "<服务地址>", "DOUBAO_IMAGE_API_KEY": "<访问令牌>" }
       }
     }
   }
4. env 中两个变量的含义：
   - DOUBAO_IMAGE_BASE_URL：服务地址（形如 https://xxx/v1）
   - DOUBAO_IMAGE_API_KEY：访问令牌（sk- 开头）
   如果我没有提供这两个值，先向我索取，拿到后再继续安装；不要编造或使用占位符，
   它们只允许写入该 MCP 的配置，不得写进代码或提交到仓库。
5. 如果依赖下载缓慢，可设置环境变量 UV_DEFAULT_INDEX=https://mirrors.aliyun.com/pypi/simple/ 走国内镜像。
6. 安装后确认 MCP 已连接，再用提示词 "a cute cat" 生成一张 1K 测试图，把图片链接发给我。
```

## 手动安装（以 Claude Code 为例）

```bash
claude mcp add --scope user doubao-image \
  --env DOUBAO_IMAGE_BASE_URL=https://你的服务地址/v1 \
  --env DOUBAO_IMAGE_API_KEY=sk-你的令牌 \
  -- uvx --from 'git+https://github.com/data-joke/mcps#subdirectory=doubao-image-mcp' doubao-image-mcp
```

## 环境变量

| 变量 | 必填 | 说明 |
|---|---|---|
| `DOUBAO_IMAGE_BASE_URL` | ✅ | 服务地址，形如 `https://xxx/v1` |
| `DOUBAO_IMAGE_API_KEY` | ✅ | 访问令牌（`sk-` 开头） |
| `DOUBAO_IMAGE_MODEL` | ❌ | 默认模型，缺省 `doubao-seedream` |
| `DOUBAO_IMAGE_TIMEOUT` | ❌ | 生成超时秒数，缺省 `120` |

密钥只保存在你本机的 MCP 配置中；若泄露请到服务提供方重置。

## License

MIT
