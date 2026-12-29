# LangChain + DeepSeek 对话实验室

和同目录的 `spring-ai-demo` 一样，这是一个单轮问答示例。前端请求 FastAPI，后端通过 `ChatPromptTemplate | ChatDeepSeek` 调用模型。两个项目可以同时运行，默认端口分别为 8092（Python）、8091（Java）。

## 本机启动

双击 `start.cmd`，或在 PowerShell 中运行：

```powershell
cd E:\workspace\my\langchain-demo
.\start.cmd
```

看到 Uvicorn 启动提示后，打开 <http://127.0.0.1:8092/>。接口文档在 `/docs`，停止服务按 Ctrl+C。PyCharm 选择 `.venv\Scripts\python.exe` 作为解释器，运行 `main.py` 即可。

## 共用配置

启动时依次检查当前进程的 `AI_API_KEY`、`AI_BASE_URL`、`AI_MODEL` 和 `../spring-ai-demo/src/main/resources/application.yml` 中的对应默认值。没有复制 Java 密钥，不依赖 Java 服务是否启动。修改配置后需重启。IDEA 单独为 Java 进程设置的环境变量不自动传给 Python。

- 默认地址 `https://api.deepseek.com`，模型 `deepseek-flash`，超时 60 秒，不自动重试。`SERVER_PORT` 可改端口。
- Java 文件中的密钥只复用于 DeepSeek 官方地址。自定义网关请显式设置对应的 `AI_API_KEY`。无密钥时首页能打开，但不允许发送。`/api/model` 仅表示凭据非空，不代表鉴权通过。
- 如密钥曾被公开展示，请撤销旧密钥，改用新密钥。建议将 Java 配置中的密钥值改为 `${AI_API_KEY:not-configured}`，再在同一终端中设置环境变量，避免密钥进入源码、JAR 或版本库。

```powershell
$env:AI_API_KEY = [System.Net.NetworkCredential]::new('', (Read-Host 'DeepSeek API Key' -AsSecureString)).Password
.\start.cmd
```

## 功能与调用

网页的「联网搜索」和「深度思考」默认都关闭。勾选联网后允许 DeepSeek 自主搜索和阅读提问中的网址，不保证每次都会发起搜索。只有收到工具成功记录或引用时才显示「已联网」，引用链接取自模型的 `annotations`。深度思考只展示最终回答。不要提交含私密令牌的链接；真实请求会调用模型服务并可能产生费用。

```powershell
$payload = @{ message = '请联网查询 Python 官网最近的版本公告，给出来源'; web_search = $true; thinking = $false } | ConvertTo-Json
Invoke-RestMethod -Method Post -Uri 'http://127.0.0.1:8092/api/chat' -ContentType 'application/json; charset=utf-8' -Body ([Text.Encoding]::UTF8.GetBytes($payload))
```

`POST /api/chat` 也接受只包含 `message` 的 JSON。成功时读取 `answer`、`sources`、`web_used`；失败时读取 `error`。单条问题不超过 4000 字符，不存聊天记录。

## 代码与验证

- `settings.py`：只读读取公用配置；`chat.py`：提示词、LangChain 调用链和网页引用解析。
- `main.py`：FastAPI 接口和本地启动入口；`index.html`：无前端构建依赖的对话页面。
- `test_demo.py`：用本地 HTTP 模型替身验证请求和响应，不消耗真实模型额度。

已安装 Python 3.13 虚拟环境。换机器时重新安装：

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m unittest -v
```
