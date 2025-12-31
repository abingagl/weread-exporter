# WeRead Exporter 架构分析文档

## 目录
- [概述](#概述)
- [整体架构](#整体架构)
- [核心模块](#核心模块)
- [数据流](#数据流)
- [技术栈](#技术栈)
- [关键技术点](#关键技术点)
- [扩展性分析](#扩展性分析)

## 概述

WeRead Exporter 是一个用于导出微信读书内容的命令行工具，支持将书籍导出为多种格式（EPUB、PDF、MOBI、TXT、Markdown）。该项目采用 Python 异步编程模型，通过浏览器自动化技术爬取微信读书网页版内容，并转换为各种电子书格式。

### 核心特性
- 🌐 基于 Pyppeteer (Headless Chrome) 的浏览器自动化
- 🔄 异步 I/O 架构，高效处理网络请求
- 📖 支持多种输出格式：EPUB、PDF、MOBI、TXT、Markdown
- 🍪 Cookie 持久化，支持登录状态保存
- 🎨 Canvas 内容提取，还原阅读器渲染逻辑
- 🛡️ 反爬虫检测机制（Webdriver 隐藏、请求拦截）

## 整体架构

```mermaid
graph TB
    subgraph "用户接口层"
        CLI[命令行接口<br/>__main__.py]
    end

    subgraph "业务逻辑层"
        WebPage[网页控制器<br/>webpage.py]
        Export[导出引擎<br/>export.py]
        Utils[工具函数<br/>utils.py]
    end

    subgraph "浏览器层"
        Chrome[Chrome/Chromium]
        Pyppeteer[Pyppeteer<br/>CDP Protocol]
    end

    subgraph "前端注入层"
        HookJS[hook.js<br/>Canvas 拦截器]
        CSS[样式文件<br/>style.css/epub.css]
    end

    subgraph "数据层"
        Cache[本地缓存<br/>cache/]
        Cookies[Cookie 存储<br/>cookie.txt]
        Metadata[元数据<br/>meta.json]
        Chapters[章节文件<br/>chapters/*.md]
        Images[图片资源<br/>images/]
    end

    subgraph "输出层"
        EPUB[EPUB 文件]
        PDF[PDF 文件]
        MOBI[MOBI 文件]
        TXT[TXT 文件]
    end

    CLI --> WebPage
    CLI --> Export
    CLI --> Utils

    WebPage --> Pyppeteer
    Pyppeteer --> Chrome
    Chrome --> HookJS

    WebPage --> Cache
    WebPage --> Cookies

    Export --> Metadata
    Export --> Chapters
    Export --> Images
    Export --> CSS

    Export --> EPUB
    Export --> PDF
    Export --> MOBI
    Export --> TXT

    style CLI fill:#e1f5ff
    style WebPage fill:#fff3e0
    style Export fill:#f3e5f5
    style HookJS fill:#ffebee
```

## 核心模块

### 1. 命令行接口模块 (`__main__.py`)

#### 职责
- 解析命令行参数
- 初始化异步事件循环
- 协调 WebPage 和 Export 模块
- 处理多格式导出流程

#### 关键流程

```mermaid
sequenceDiagram
    participant User
    participant CLI as __main__.py
    participant WebPage as webpage.py
    participant Export as export.py
    participant Browser as Chrome

    User->>CLI: 执行命令
    CLI->>CLI: 解析参数
    CLI->>CLI: patch_generateRequestHash()
    CLI->>WebPage: 创建 WeReadWebPage 实例
    CLI->>Export: 创建 WeReadExporter 实例

    loop 重试机制
        CLI->>WebPage: launch(headless, force_login)
        WebPage->>Browser: 启动浏览器
        WebPage->>Browser: 注入 Cookie
        WebPage->>Browser: 加载书籍页面

        alt 需要登录
            WebPage->>User: 等待扫码登录
            WebPage->>WebPage: 保存 Cookie
        end

        CLI->>Export: export_markdown()
        Export->>WebPage: 获取章节列表

        loop 遍历章节
            Export->>WebPage: goto_chapter(chapter_id)
            WebPage->>Browser: 导航到章节页面
            Browser-->>WebPage: 页面加载完成
            Export->>WebPage: get_markdown()
            WebPage-->>Export: 返回 Markdown 内容
            Export->>Export: 保存章节到本地
        end

        CLI->>Export: pre_process_markdown()
        Export->>Export: 下载图片、格式化文本

        alt 导出 EPUB
            CLI->>Export: markdown_to_epub()
            Export-->>User: 生成 EPUB 文件
        end

        alt 导出 PDF
            CLI->>Export: markdown_to_pdf()
            Export-->>User: 生成 PDF 文件
        end

        CLI->>WebPage: close()
    end
```

#### 主要配置项

| 参数 | 说明 | 默认值 |
|------|------|--------|
| `-b, --book-id` | 书籍 ID（必需） | - |
| `-o, --output-format` | 输出格式 | `epub` |
| `--load-timeout` | 章节加载超时时间（秒） | 60 |
| `--load-interval` | 章节加载间隔（秒） | 30 |
| `--headless` | 无头模式 | `False` |
| `--force-login` | 强制登录 | `False` |
| `--proxy-server` | 代理服务器 | - |

### 2. 网页控制器模块 (`webpage.py`)

#### 职责
- 浏览器生命周期管理
- Cookie 管理与持久化
- 反爬虫检测规避
- HTTP 请求/响应拦截
- Canvas 内容提取

#### 核心类：`WeReadWebPage`

```mermaid
classDiagram
    class WeReadWebPage {
        -str _book_id
        -dict _cookie
        -Browser _browser
        -Page _page
        -str _home_url

        +launch(headless, force_login)
        +close()
        +get_book_info() dict
        +get_user_info() dict
        +login() bool
        +goto_chapter(chapter_id)
        +get_markdown() str
        +check_valid() bool
        -_inject_cookie()
        -_handle_request(request)
        -_load_cookie()
        -_save_cookie()
    }
```

#### 反爬虫机制

```javascript
// 注入到页面的 JavaScript (webpage.py:222-266)
// 1. 隐藏 navigator.webdriver
Object.defineProperty(navigator, 'webdriver', {
    get: () => undefined
});

// 2. 伪造 plugins
Object.defineProperty(navigator, 'plugins', {
    get: () => [1, 2, 3, 4, 5]
});

// 3. 添加 chrome 对象
window.chrome = window.chrome || { runtime: {} };
```

#### 请求拦截策略

```mermaid
graph TD
    A[HTTP 请求] --> B{请求类型判断}

    B -->|hook.js| C[返回本地 hook.js]
    B -->|静态资源<br/>.js/.css/.png| D[本地缓存检查]
    D -->|命中| E[返回缓存]
    D -->|未命中| F[下载并缓存]

    B -->|/web/book/read| G[返回 Mock 数据]
    B -->|Sentry 上报| H[返回空响应]
    B -->|/hera/logkv| I[返回 204]

    B -->|其他请求| J[添加 Cookie]
    J --> K[转发到服务器]
    K --> L[移除 CSP Header]
    L --> M[返回响应]

    style C fill:#ffcccc
    style G fill:#ccffcc
    style H fill:#ccccff
```

### 3. 导出引擎模块 (`export.py`)

#### 职责
- Markdown 内容处理与格式化
- 图片下载与本地化
- 多格式转换（EPUB、PDF、MOBI、TXT）
- 元数据管理

#### 核心类：`WeReadExporter`

```mermaid
classDiagram
    class WeReadExporter {
        -WeReadWebPage _page
        -str _save_dir
        -dict _meta_data
        -str _chapter_dir
        -str _image_dir

        +export_markdown(timeout, interval)
        +pre_process_markdown()
        +markdown_to_epub(save_path, extra_css)
        +markdown_to_pdf(save_path, extra_css, image_format)
        +markdown_to_txt(save_path)
        +epub_to_mobi(epub_path, save_path)
        +get_book_title() str
        -_load_meta_data() dict
        -_markdown_to_html(path_or_text) str
    }
```

#### 格式转换管道

```mermaid
graph LR
    A[原始网页] --> B[Canvas 渲染]
    B --> C[hook.js 拦截]
    C --> D[Markdown 文本]

    D --> E[预处理]
    E --> E1[下载图片]
    E --> E2[格式化文本]
    E --> E3[处理代码块]

    E --> F{目标格式}

    F -->|EPUB| G1[Markdown → HTML]
    G1 --> G2[应用 epub.css]
    G2 --> G3[ebooklib 打包]
    G3 --> G4[EPUB 文件]

    F -->|PDF| H1[Markdown → HTML]
    H1 --> H2[应用 style.css]
    H2 --> H3[WeasyPrint 渲染]
    H3 --> H4[PDF 文件]

    F -->|MOBI| I1[EPUB 文件]
    I1 --> I2[kindlegen 转换]
    I2 --> I3[MOBI 文件]

    F -->|TXT| J1[HTML → 纯文本]
    J1 --> J2[BeautifulSoup 提取]
    J2 --> J3[TXT 文件]

    style D fill:#e1f5ff
    style G4 fill:#c8e6c9
    style H4 fill:#ffccbc
    style I3 fill:#f0f4c3
    style J3 fill:#b2dfdb
```

### 4. 工具函数模块 (`utils.py`)

#### 功能列表

```mermaid
mindmap
  root((utils.py))
    网络请求
      fetch()
      异步 HTTP 请求
      支持重试机制

    哈希函数
      md5()
      wr_hash()
      微信读书专用哈希

    数据处理
      get_book_list()
      format_filename()

    异常类
      ChromeNotInstalledError
      LoginRequiredError
      LoadChapterFailedError
      InvalidUserError

    其他
      generate_user_agent()
      save_to_png()
```

#### `wr_hash()` 算法

```python
def wr_hash(s):
    """
    微信读书特有的哈希算法
    用于生成章节 URL 中的 hash 部分

    示例:
    input: "123456789"
    output: "c9f326d018c9f0f895fb5e4"
    """
    hash = md5(s)
    result = hash[:3] + "32" + hash[-2:]  # 前3位 + "32" + 后2位

    # 每9位数字分组，转16进制
    _0x22edbf = []
    for i in range(0, len(s), 9):
        _0x22edbf.append("%x" % int(s[i : min(i + 9, len(s))]))

    # 拼接：长度(hex) + 内容(hex) + "g"
    for i, it in enumerate(_0x22edbf):
        _0x116344 = "%x" % len(it)
        if len(_0x116344) == 1:
            _0x116344 = "0" + _0x116344
        result += _0x116344 + it
        if i < len(_0x22edbf) - 1:
            result += "g"

    # 填充并添加校验位
    if len(result) < 20:
        result += hash[: 20 - len(result)]
    result += hashlib.md5(result.encode()).hexdigest()[:3]

    return result
```

### 5. 前端注入模块 (`hook.js`)

#### 职责
- 拦截 Canvas 2D Context API
- 提取渲染文本内容
- 识别标题、段落、代码块、图片
- 生成 Markdown 格式文本

#### 核心机制：Proxy 代理

```mermaid
sequenceDiagram
    participant Page as 微信读书页面
    participant Canvas as Canvas Element
    participant Proxy as Proxy Handler
    participant Handler as canvasContextHandler

    Page->>Canvas: getContext('2d')
    Canvas->>Proxy: 返回代理对象

    loop 渲染循环
        Page->>Proxy: ctx.font = "20px Arial"
        Proxy->>Handler: set('font', '20px Arial')
        Handler->>Handler: 记录字体大小变化

        Page->>Proxy: ctx.fillStyle = "rgb(208, 211, 216)"
        Proxy->>Handler: set('fillStyle', 'rgb(...)')
        Handler->>Handler: 记录颜色变化

        Page->>Proxy: ctx.fillText("文本内容", x, y)
        Proxy->>Handler: get('fillText')
        Handler->>Handler: 分析文本位置
        Handler->>Handler: 判断标题/段落/高亮
        Handler->>Handler: 拼接 Markdown
        Proxy->>Canvas: 执行原始 fillText()
    end

    Page->>Proxy: ctx.restore()
    Proxy->>Handler: get('restore')
    Handler->>Handler: 标记渲染完成
    Handler->>Handler: 检查遗漏的图片
```

#### 文本识别规则

```mermaid
graph TD
    A[fillText 调用] --> B{Y 坐标变化}

    B -->|Y + 10| C{字体大小判断}

    C -->|>= 27px| D[一级标题 ##]
    C -->|>= 23px| E[二级标题 ###]
    C -->|>= 18px| F{行距判断}

    F -->|>= 55px 或 X < 750| G[新段落]
    F -->|颜色变化| H[切换高亮模式 `]
    F -->|其他| I[换行]

    C -->|<= 18px| J[上标 sup]

    B -->|Y 不变| K{颜色变化}
    K -->|是| H
    K -->|否| L[追加文本]

    style D fill:#ffcccc
    style E fill:#ffddcc
    style G fill:#ccffcc
    style H fill:#ccccff
    style J fill:#ffffcc
```

#### 特殊元素处理

```javascript
// 代码块检测
if (pre 元素在 Y 范围内) {
    markdown += "\n\n```\n" + pre.innerText + "\n```";
}

// 图片检测
if (img 元素在 Y 范围内) {
    markdown += "\n\n![](" + img.src + ")\n";
}

// 分隔线检测
if (hr 元素在 Y 范围内) {
    markdown += "\n\n------\n";
}
```

## 数据流

### 完整导出流程

```mermaid
graph TD
    Start([开始]) --> Input[用户输入 book_id]
    Input --> CheckCache{检查缓存}

    CheckCache -->|meta.json 存在| LoadMeta[加载元数据]
    CheckCache -->|meta.json 不存在| FetchMeta[获取书籍信息]

    FetchMeta --> ParseHTML[解析 HTML]
    ParseHTML --> ExtractData[提取 window.__INITIAL_STATE__]
    ExtractData --> SaveMeta[保存 meta.json]

    LoadMeta --> DownloadCover[下载封面图]
    SaveMeta --> DownloadCover

    DownloadCover --> IterChapters[遍历章节列表]

    IterChapters --> CheckChapter{章节文件存在?}
    CheckChapter -->|是| NextChapter
    CheckChapter -->|否| LaunchBrowser[启动浏览器]

    LaunchBrowser --> InjectCookie[注入 Cookie]
    InjectCookie --> GotoChapter[导航到章节页面]
    GotoChapter --> InjectHook[注入 hook.js]
    InjectHook --> WaitRender[等待 Canvas 渲染]
    WaitRender --> ExtractMarkdown[提取 Markdown]
    ExtractMarkdown --> SaveChapter[保存章节文件]
    SaveChapter --> Sleep[等待间隔]
    Sleep --> NextChapter{还有章节?}

    NextChapter -->|是| IterChapters
    NextChapter -->|否| PreProcess[预处理 Markdown]

    PreProcess --> DownloadImages[下载图片]
    DownloadImages --> FormatText[格式化文本]
    FormatText --> Convert{选择格式}

    Convert -->|EPUB| ConvertEPUB[转换为 EPUB]
    Convert -->|PDF| ConvertPDF[转换为 PDF]
    Convert -->|MOBI| ConvertMOBI[EPUB → MOBI]
    Convert -->|TXT| ConvertTXT[HTML → 纯文本]

    ConvertEPUB --> Output[输出文件]
    ConvertPDF --> Output
    ConvertMOBI --> Output
    ConvertTXT --> Output

    Output --> End([结束])

    style Start fill:#c8e6c9
    style End fill:#ffccbc
    style InjectHook fill:#ffebee
    style ExtractMarkdown fill:#e1f5ff
```

### 数据存储结构

```
cache/
├── cookie.txt                    # Cookie 存储（JSON）
├── resources/                    # 静态资源缓存
│   └── cdn.weread.qq.com/
│       └── web/
│           └── *.js, *.css
└── <book_id>/
    ├── meta.json                 # 书籍元数据
    │   ├── title: 书名
    │   ├── author: 作者
    │   ├── cover: 封面 URL
    │   ├── intro: 简介
    │   └── chapters[]: 章节列表
    │       ├── id: 章节 ID
    │       ├── title: 章节标题
    │       ├── level: 层级
    │       └── words: 字数
    ├── cover.jpg                 # 封面图片
    ├── chapters/
    │   ├── 1-2.md               # 章节 Markdown
    │   ├── 2-3.md
    │   └── ...
    └── images/
        ├── <md5_hash>.jpg       # 内嵌图片
        └── ...

output/
├── <书名>.epub
├── <书名>.pdf
├── <书名>.mobi
└── <书名>.txt
```

## 技术栈

### 核心依赖

```mermaid
graph LR
    subgraph "运行时环境"
        Python[Python 3.7+]
        Asyncio[asyncio 事件循环]
    end

    subgraph "浏览器自动化"
        Pyppeteer[pyppeteer<br/>Chrome DevTools Protocol]
        Chrome[Chrome/Chromium]
    end

    subgraph "网络请求"
        Aiohttp[aiohttp<br/>异步 HTTP 客户端]
    end

    subgraph "文档处理"
        Markdown[python-markdown<br/>Markdown → HTML]
        BS4[BeautifulSoup4<br/>HTML 解析]
    end

    subgraph "电子书生成"
        EbookLib[ebooklib<br/>EPUB 生成]
        WeasyPrint[WeasyPrint<br/>HTML → PDF]
        Kindlegen[kindlegen<br/>EPUB → MOBI]
    end

    Python --> Asyncio
    Asyncio --> Pyppeteer
    Asyncio --> Aiohttp

    Pyppeteer --> Chrome

    Markdown --> BS4
    BS4 --> EbookLib
    BS4 --> WeasyPrint

    EbookLib --> Kindlegen

    style Python fill:#3776ab,color:#fff
    style Chrome fill:#4285f4,color:#fff
    style WeasyPrint fill:#ff6f00,color:#fff
```

### 依赖关系

| 库 | 版本要求 | 用途 |
|----|---------|------|
| `pyppeteer` | - | 控制 Headless Chrome |
| `aiohttp` | - | 异步 HTTP 请求 |
| `beautifulsoup4` | - | HTML 解析 |
| `markdown` | - | Markdown 转 HTML |
| `ebooklib` | - | EPUB 文件生成 |
| `weasyprint` | ==52.5 | PDF 渲染引擎 |
| `Pillow` | - | 图片格式转换 |

## 关键技术点

### 1. Canvas 内容提取技术

微信读书使用 Canvas 渲染文本，传统的 DOM 解析无法获取内容。本项目通过 **Proxy 模式** 拦截 Canvas 2D Context API：

```javascript
let origGetContext = HTMLCanvasElement.prototype.getContext;
HTMLCanvasElement.prototype.getContext = function (s) {
    ctx = origGetContext.call(this, s);
    let proxy = new Proxy(ctx, canvasContextHandler);
    return proxy;
}
```

**优势**：
- ✅ 无需 OCR，直接获取文本
- ✅ 保留格式信息（字体大小、颜色、位置）
- ✅ 支持动态渲染的内容

**挑战**：
- ⚠️ 需要准确识别标题、段落、代码块
- ⚠️ 依赖页面渲染逻辑，微信读书更新可能导致失效

### 2. 反爬虫规避策略

#### Webdriver 检测规避

```javascript
// 隐藏 navigator.webdriver
Object.defineProperty(navigator, 'webdriver', {
    get: () => undefined
});

// 劫持 hasOwnProperty
Object.prototype.hasOwnProperty = function (key) {
    if (key === 'webdriver') return false;
    return _hasOwnProperty.call(this, key);
};
```

#### 请求头清理

```python
def _handle_request_headers(self, url, headers):
    # 移除 Pyppeteer 添加的追踪头
    for key in ("baggage", "sentry-trace"):
        headers.pop(key, None)

    # 添加 Cookie
    headers["cookie"] = self._format_cookie()
    return headers
```

#### CSP 策略绕过

```python
if "Content-Security-Policy" in headers:
    headers.pop("Content-Security-Policy")  # 移除 CSP 限制
```

### 3. 异步并发控制

```python
async def export_markdown(self, timeout=60, interval=30):
    for index, chapter in enumerate(meta_data["chapters"]):
        # 设置双层超时
        await asyncio.wait_for(
            self._page.goto_chapter(chapter["id"], timeout=timeout),
            timeout=timeout + 60  # 防止 pyppeteer 挂起
        )

        markdown = await self._page.get_markdown()

        # 章节间隔，避免请求过快
        await asyncio.sleep(interval)
```

**设计要点**：
- 双层超时机制（Pyppeteer 超时 + asyncio 超时）
- 章节加载间隔（默认 30s）
- 失败重试（最多 3 次）

### 4. PDF 渲染引擎

使用 **WeasyPrint** 将 HTML 渲染为 PDF：

```python
html = HTML(string=raw_html, base_url=self._save_dir)
css = [CSS(string=raw_css)]
html.write_pdf(save_path, stylesheets=css)
```

**macOS 特殊处理**：
```python
# 设置库路径（macOS）
os.environ['DYLD_FALLBACK_LIBRARY_PATH'] = '/opt/homebrew/lib'
```

WeasyPrint 依赖 `gobject-2.0`、`pango`、`cairo` 等系统库。

### 5. EPUB 目录结构生成

```python
# 处理多级目录
if chapter["level"] > 1:
    section[1].append(chap)  # 添加到上级章节
else:
    toc.append(section)      # 新建一级章节
    section = None

# 处理锚点（章节内小节）
if chapter["anchors"]:
    for i, it in enumerate(chapter["anchors"]):
        chap.content = chap.content.replace(
            ">%s<" % it["title"],
            ' id="t%d">%s<' % (i + 1, it["title"])
        )
        section[1].append(
            epub.Link("%s#t%d" % (xhtml_name, i + 1), it["title"], str(chapter["id"]))
        )
```

## 扩展性分析

### 当前架构的优势

1. **模块化设计**
   - 网页控制、内容提取、格式转换分离
   - 易于单独测试和维护

2. **异步架构**
   - 高效处理 I/O 密集型任务
   - 支持并发下载图片、章节

3. **可配置性**
   - 支持自定义 CSS 样式
   - 支持代理、User-Agent 定制

### 潜在改进方向

```mermaid
mindmap
  root((扩展性改进))
    性能优化
      并发章节下载
      图片懒加载
      增量更新机制

    功能扩展
      支持批量导出
      支持书单导出
      支持笔记/划线导出
      音频书支持

    稳定性提升
      更智能的重试机制
      断点续传
      错误恢复

    部署方式
      Docker 容器化
      Web 服务封装
      桌面 GUI 应用

    格式支持
      AZW3 格式
      Word DOCX
      LaTeX
```

### 建议的重构点

1. **抽象格式转换器接口**
```python
class FormatConverter(ABC):
    @abstractmethod
    async def convert(self, markdown_dir: str, output_path: str):
        pass

class EPUBConverter(FormatConverter):
    async def convert(self, markdown_dir, output_path):
        # EPUB 转换逻辑
        pass
```

2. **引入配置文件管理**
```yaml
# config.yaml
browser:
  headless: true
  window_size: [1920, 1080]

export:
  formats: [epub, pdf]
  load_timeout: 60
  load_interval: 30

styles:
  epub_css: custom_epub.css
  pdf_css: custom_pdf.css
```

3. **添加日志系统**
```python
import structlog

logger = structlog.get_logger()
logger.info("export_started", book_id=book_id, format="epub")
```

4. **增强错误处理**
```python
class ExportError(Exception):
    """导出过程中的异常基类"""
    pass

class ChapterLoadError(ExportError):
    """章节加载失败"""
    def __init__(self, chapter_id, retry_count):
        self.chapter_id = chapter_id
        self.retry_count = retry_count
```

## 总结

WeRead Exporter 是一个设计精巧的爬虫项目，核心亮点在于：

1. **Canvas 拦截技术** - 突破了微信读书的渲染机制
2. **异步架构** - 高效处理网络请求和 I/O 操作
3. **反爬虫规避** - 多层次的检测规避策略
4. **多格式支持** - 灵活的转换管道

该架构适合用于学习：
- 浏览器自动化技术
- 异步编程模式
- 反爬虫对抗
- 电子书格式转换

同时也为类似的内容提取项目提供了良好的参考范例。

---

**文档版本**: 1.0
**最后更新**: 2025-12-31
**作者**: Claude Code
