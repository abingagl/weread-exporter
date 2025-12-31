# 断点续传机制说明文档

## 目录
- [概述](#概述)
- [工作原理](#工作原理)
- [缓存结构](#缓存结构)
- [使用场景](#使用场景)
- [进度查看](#进度查看)
- [常见问题](#常见问题)

## 概述

WeRead Exporter 内置了完善的**断点续传机制**，确保在下载过程中遇到中断、错误或手动停止后，可以从上次中断的位置继续，而不需要重新下载已完成的部分。

### 核心特性

- ✅ **章节级别断点续传** - 已下载的章节自动跳过
- ✅ **输出文件去重** - 已生成的格式文件不会重复生成
- ✅ **智能缓存管理** - 元数据、图片、封面自动缓存
- ✅ **进度可查询** - 随时查看下载进度
- ✅ **多格式支持** - 不同格式可独立生成

## 工作原理

### 1. 章节级别断点续传

**实现位置**: `export.py:326-327`

```python
file_path = self._make_chapter_path(index, chapter["id"])
if os.path.isfile(file_path) and os.path.getsize(file_path) > 3:
    continue  # 跳过已下载的章节
```

**工作流程**:

```mermaid
graph TD
    Start[开始导出] --> LoadMeta[加载书籍元数据]
    LoadMeta --> IterChapters{遍历章节列表}

    IterChapters --> CheckFile{章节文件存在?}
    CheckFile -->|是| CheckSize{文件大小 > 3 字节?}
    CheckSize -->|是| Skip[跳过该章节]
    CheckSize -->|否| Download[下载章节]
    CheckFile -->|否| Download

    Download --> SaveFile[保存 Markdown 文件]
    SaveFile --> Wait[等待间隔时间]
    Skip --> NextChapter{还有章节?}
    Wait --> NextChapter

    NextChapter -->|是| IterChapters
    NextChapter -->|否| Complete[下载完成]

    style Skip fill:#c8e6c9
    style Download fill:#fff3e0
    style Complete fill:#4caf50,color:#fff
```

**判断条件**:
- 文件存在：`os.path.isfile(file_path)`
- 文件大小 > 3 字节：过滤空文件或损坏的文件

### 2. 输出文件断点续传

**实现位置**: `__main__.py:140-141, 148-149, 167-168, 178-179`

```python
save_path = os.path.join(output_dir, "%s.epub" % title)
if os.path.isfile(save_path):
    logging.info("File %s exist, ignore export" % save_path)
else:
    await exporter.markdown_to_epub(save_path)
```

**支持的格式检测**:

| 格式 | 文件路径 | 检测方式 |
|------|---------|---------|
| EPUB | `output/<书名>.epub` | 文件存在则跳过 |
| PDF  | `output/<书名>.pdf` | 文件存在则跳过 |
| MOBI | `output/<书名>.mobi` | 文件存在则跳过 |
| TXT  | `output/<书名>.txt` | 文件存在则跳过 |

### 3. 缓存持久化

**缓存内容**:

```mermaid
graph LR
    subgraph "缓存目录 cache/<book_id>/"
        Meta[meta.json<br/>书籍元数据]
        Cover[cover.jpg<br/>封面图片]
        Chapters[chapters/<br/>章节 Markdown]
        Images[images/<br/>内嵌图片]
    end

    subgraph "元数据内容"
        Title[标题]
        Author[作者]
        ChapterList[章节列表]
    end

    Meta --> Title
    Meta --> Author
    Meta --> ChapterList

    style Meta fill:#e1f5ff
    style Cover fill:#fff3e0
    style Chapters fill:#f3e5f5
    style Images fill:#e8f5e9
```

## 缓存结构

### 完整目录树

```
weread-exporter/
├── cache/                              # 缓存根目录
│   ├── cookie.txt                      # 登录 Cookie（JSON 格式）
│   ├── resources/                      # 静态资源缓存
│   │   └── cdn.weread.qq.com/
│   │       └── web/
│   │           ├── *.js
│   │           └── *.css
│   └── <book_id>/                      # 书籍缓存目录
│       ├── meta.json                   # 书籍元数据
│       ├── cover.jpg                   # 封面图片
│       ├── chapters/                   # 章节 Markdown 文件
│       │   ├── 1-2.md                 # 格式：<序号>-<章节ID>.md
│       │   ├── 2-3.md
│       │   ├── ...
│       │   └── 52-53.md
│       └── images/                     # 内嵌图片
│           ├── <md5_hash>.jpg
│           └── ...
│
├── output/                             # 输出目录
│   ├── <书名>.epub
│   ├── <书名>.pdf
│   ├── <书名>.mobi
│   └── <书名>.txt
│
└── <book_id>.log                       # 控制台日志（可选）
```

### meta.json 结构

```json
{
  "title": "书名",
  "author": "作者",
  "cover": "https://rescdn.qqmail.com/weread/cover/.../cover.jpg",
  "intro": "简介",
  "chapters": [
    {
      "id": 123456,
      "title": "章节标题",
      "level": 1,
      "words": 5000,
      "anchors": [
        {"title": "小节标题", "level": 2}
      ]
    }
  ]
}
```

## 使用场景

### 场景 1: 中断后继续下载

```bash
# 第一次运行（下载到第 20 章时按 Ctrl+C 中断）
python weread.py -b b6b326c05d1007b6b56a25f -o epub
# Output:
# [INFO] Check chapter 1/版权信息
# [INFO] Check chapter 2/主编的话
# ...
# [INFO] Export chapter 20/某章节 to cache/.../20-21.md
# ^C KeyboardInterrupt

# 第二次运行（自动跳过前 20 章，从第 21 章继续）
python weread.py -b b6b326c05d1007b6b56a25f -o epub
# Output:
# [INFO] Check chapter 1/版权信息          # 已存在，跳过
# [INFO] Check chapter 2/主编的话          # 已存在，跳过
# ...
# [INFO] Check chapter 21/新章节
# [INFO] File cache/.../21-22.md not exist  # 从这里继续
# [INFO] Go to chapter 21
```

### 场景 2: 网络错误自动恢复

```bash
# 第一次运行（第 30 章因网络错误失败）
python weread.py -b b6b326c05d1007b6b56a25f -o epub
# Output:
# [INFO] Export chapter 29/章节29
# [ERROR] Load chapter 30 timeout
# RuntimeError: Load chapter failed

# 第二次运行（从第 30 章继续）
python weread.py -b b6b326c05d1007b6b56a25f -o epub
# Output:
# [INFO] Check chapter 1-29  # 跳过
# [INFO] Check chapter 30    # 继续下载
```

### 场景 3: 多格式独立生成

```bash
# 1. 第一次运行，只生成 EPUB
python weread.py -b b6b326c05d1007b6b56a25f -o epub
# 结果：
# - cache/b6b326c05d1007b6b56a25f/  # 完整缓存
# - output/书名.epub                # EPUB 文件

# 2. 第二次运行，生成 PDF（不重新下载章节）
python weread.py -b b6b326c05d1007b6b56a25f -o pdf
# 结果：
# - 直接使用 cache 中的 Markdown
# - 生成 output/书名.pdf

# 3. 第三次运行，同时生成 EPUB 和 PDF
python weread.py -b b6b326c05d1007b6b56a25f -o epub -o pdf
# 结果：
# - output/书名.epub 已存在，跳过
# - output/书名.pdf 已存在，跳过
# - 无任何操作
```

### 场景 4: 强制重新下载

```bash
# 删除 cache 目录
rm -rf cache/b6b326c05d1007b6b56a25f/

# 重新运行（从头开始）
python weread.py -b b6b326c05d1007b6b56a25f -o epub
```

### 场景 5: 只重新生成输出文件

```bash
# 删除输出文件，但保留 cache
rm output/书名.epub

# 重新生成（不重新下载章节）
python weread.py -b b6b326c05d1007b6b56a25f -o epub
# 结果：
# - 跳过所有章节下载
# - 直接从 cache 生成 EPUB
```

## 进度查看

### 方法 1: 使用命令行脚本（推荐）

创建进度查询脚本 `check_progress.sh`:

```bash
#!/bin/bash
# 检查下载进度

BOOK_ID=$1

if [ -z "$BOOK_ID" ]; then
    echo "用法: $0 <book_id>"
    exit 1
fi

CACHE_DIR="cache/$BOOK_ID"
META_FILE="$CACHE_DIR/meta.json"
CHAPTER_DIR="$CACHE_DIR/chapters"

if [ ! -f "$META_FILE" ]; then
    echo "错误: 书籍 $BOOK_ID 未开始下载"
    exit 1
fi

# 提取书名和总章节数
TITLE=$(cat "$META_FILE" | python3 -c "import json, sys; print(json.load(sys.stdin)['title'])")
TOTAL=$(cat "$META_FILE" | python3 -c "import json, sys; print(len(json.load(sys.stdin)['chapters']))")

# 统计已下载章节数
DOWNLOADED=$(find "$CHAPTER_DIR" -name "*.md" -type f 2>/dev/null | wc -l | tr -d ' ')

# 计算进度百分比
PERCENT=$(echo "scale=2; $DOWNLOADED * 100 / $TOTAL" | bc)

echo "=========================================="
echo "书名: $TITLE"
echo "=========================================="
echo "总章节数: $TOTAL"
echo "已下载:   $DOWNLOADED 章"
echo "待下载:   $((TOTAL - DOWNLOADED)) 章"
echo "进度:     $PERCENT%"
echo "=========================================="

# 列出已下载章节
echo "已下载章节文件:"
ls -1 "$CHAPTER_DIR" 2>/dev/null | head -10
if [ $DOWNLOADED -gt 10 ]; then
    echo "... (共 $DOWNLOADED 个文件)"
fi
```

使用方法:

```bash
chmod +x check_progress.sh
./check_progress.sh b6b326c05d1007b6b56a25f

# 输出示例:
# ==========================================
# 书名: 如何读，为什么读？（名家文学讲坛）
# ==========================================
# 总章节数: 52
# 已下载:   38 章
# 待下载:   14 章
# 进度:     73.08%
# ==========================================
```

### 方法 2: 使用 Python 脚本

创建 `check_progress.py`:

```python
#!/usr/bin/env python3
"""检查书籍下载进度"""
import json
import os
import sys
from pathlib import Path

def check_progress(book_id):
    cache_dir = Path(f"cache/{book_id}")
    meta_file = cache_dir / "meta.json"
    chapter_dir = cache_dir / "chapters"

    if not meta_file.exists():
        print(f"错误: 书籍 {book_id} 未开始下载")
        return

    # 读取元数据
    with open(meta_file, 'r', encoding='utf-8') as f:
        meta = json.load(f)

    title = meta.get('title', '未知')
    author = meta.get('author', '未知')
    total_chapters = len(meta['chapters'])

    # 统计已下载章节
    downloaded_files = list(chapter_dir.glob("*.md")) if chapter_dir.exists() else []
    downloaded = len(downloaded_files)
    remaining = total_chapters - downloaded
    percent = (downloaded / total_chapters * 100) if total_chapters > 0 else 0

    # 输出进度
    print("=" * 60)
    print(f"📚 书名: {title}")
    print(f"✍️  作者: {author}")
    print("=" * 60)
    print(f"📊 总章节数: {total_chapters}")
    print(f"✅ 已下载:   {downloaded} 章")
    print(f"⏳ 待下载:   {remaining} 章")
    print(f"📈 进度:     {percent:.2f}%")
    print("=" * 60)

    # 进度条
    bar_length = 40
    filled = int(bar_length * downloaded / total_chapters)
    bar = '█' * filled + '░' * (bar_length - filled)
    print(f"[{bar}] {percent:.1f}%")
    print("=" * 60)

    # 显示缓存信息
    if cache_dir.exists():
        cover_size = (cache_dir / "cover.jpg").stat().st_size / 1024 if (cache_dir / "cover.jpg").exists() else 0
        image_count = len(list((cache_dir / "images").glob("*.jpg"))) if (cache_dir / "images").exists() else 0

        print(f"\n📁 缓存信息:")
        print(f"   封面: {cover_size:.1f} KB")
        print(f"   图片: {image_count} 张")
        print(f"   章节: {downloaded} 个文件")

    # 显示输出文件
    output_dir = Path("output")
    if output_dir.exists():
        output_files = list(output_dir.glob(f"*{title[:20]}*"))
        if output_files:
            print(f"\n📄 已生成输出文件:")
            for f in output_files:
                size = f.stat().st_size / (1024 * 1024)  # MB
                print(f"   {f.name} ({size:.2f} MB)")

if __name__ == '__main__':
    if len(sys.argv) < 2:
        print("用法: python check_progress.py <book_id>")
        sys.exit(1)

    check_progress(sys.argv[1])
```

使用方法:

```bash
chmod +x check_progress.py
python check_progress.py b6b326c05d1007b6b56a25f

# 输出示例:
# ============================================================
# 📚 书名: 如何读，为什么读？（名家文学讲坛）
# ✍️  作者: 哈罗德·布鲁姆
# ============================================================
# 📊 总章节数: 52
# ✅ 已下载:   38 章
# ⏳ 待下载:   14 章
# 📈 进度:     73.08%
# ============================================================
# [█████████████████████████████░░░░░░░░░░░] 73.1%
# ============================================================
#
# 📁 缓存信息:
#    封面: 45.2 KB
#    图片: 12 张
#    章节: 38 个文件
#
# 📄 已生成输出文件:
#    如何读，为什么读？（名家文学讲坛）.epub (2.45 MB)
```

### 方法 3: 手动检查（快速）

```bash
# 查看总章节数
cat cache/<book_id>/meta.json | python3 -m json.tool | grep -c "\"title\":"

# 查看已下载章节数
ls cache/<book_id>/chapters/*.md | wc -l

# 查看章节列表（前 10 个）
ls -1 cache/<book_id>/chapters/ | head -10

# 查看输出文件
ls -lh output/
```

### 方法 4: 实时监控（下载过程中）

```bash
# 在另一个终端窗口运行
watch -n 5 'ls cache/<book_id>/chapters/*.md | wc -l'

# 或者使用 tree 命令
watch -n 5 'tree -L 2 cache/<book_id>/'
```

## 常见问题

### Q1: 如何判断某个章节是否下载成功？

**A**: 检查文件大小：

```bash
# 查看所有章节文件大小
ls -lh cache/<book_id>/chapters/

# 查找可能损坏的文件（小于 10 字节）
find cache/<book_id>/chapters/ -name "*.md" -size -10c
```

**处理方法**:
```bash
# 删除损坏的文件，重新运行
rm cache/<book_id>/chapters/<damaged_file>.md
python weread.py -b <book_id> -o epub
```

### Q2: 下载中断后，从哪里继续？

**A**: 程序会自动检测：

```bash
# 查看日志输出
python weread.py -b <book_id> -o epub 2>&1 | grep "File.*not exist"

# 示例输出：
# [INFO] Check chapter 1/版权信息        # 跳过
# [INFO] Check chapter 38/某章节        # 跳过
# [INFO] File cache/.../39-40.md not exist  # ← 从这里继续
```

### Q3: 如何清除缓存重新下载？

**A**: 删除对应的缓存目录：

```bash
# 删除特定书籍的缓存
rm -rf cache/<book_id>/

# 删除所有缓存
rm -rf cache/

# 删除输出文件
rm -rf output/
```

### Q4: 多次运行会重复下载吗？

**A**: 不会。程序会：
1. 跳过已存在的章节文件
2. 跳过已存在的输出文件
3. 复用已下载的图片

### Q5: 如何只重新生成某种格式？

**A**: 删除对应的输出文件：

```bash
# 只重新生成 PDF
rm output/书名.pdf
python weread.py -b <book_id> -o pdf

# 同时重新生成 EPUB 和 PDF
rm output/书名.epub output/书名.pdf
python weread.py -b <book_id> -o epub -o pdf
```

### Q6: 下载速度慢怎么办？

**A**: 调整间隔时间（默认 30 秒）：

```bash
# 缩短间隔到 10 秒（可能被限流）
python weread.py -b <book_id> --load-interval 10 -o epub

# 延长间隔到 60 秒（更稳定）
python weread.py -b <book_id> --load-interval 60 -o epub
```

### Q7: 如何批量检查多本书的进度？

**A**: 创建批量检查脚本：

```bash
#!/bin/bash
# check_all_progress.sh

for dir in cache/*/; do
    book_id=$(basename "$dir")
    if [ -f "$dir/meta.json" ]; then
        python check_progress.py "$book_id"
        echo ""
    fi
done
```

## 最佳实践

### 1. 定期备份缓存

```bash
# 创建备份
tar -czf weread_cache_$(date +%Y%m%d).tar.gz cache/

# 恢复备份
tar -xzf weread_cache_20250131.tar.gz
```

### 2. 分阶段下载大书

```bash
# 第一阶段：下载所有章节（不生成输出）
python weread.py -b <book_id>  # 默认生成 EPUB，可忽略

# 第二阶段：生成多种格式
python weread.py -b <book_id> -o epub -o pdf -o txt
```

### 3. 使用日志记录

```bash
# 记录详细日志
python weread.py -b <book_id> -o epub 2>&1 | tee download_$(date +%Y%m%d_%H%M%S).log
```

### 4. 自动化脚本

```bash
#!/bin/bash
# auto_download.sh - 自动下载并检查进度

BOOK_ID=$1
LOG_FILE="download_${BOOK_ID}_$(date +%Y%m%d_%H%M%S).log"

echo "开始下载书籍: $BOOK_ID" | tee -a "$LOG_FILE"

# 运行下载
python weread.py -b "$BOOK_ID" -o epub -o pdf 2>&1 | tee -a "$LOG_FILE"

# 检查进度
echo "========================================" | tee -a "$LOG_FILE"
python check_progress.py "$BOOK_ID" | tee -a "$LOG_FILE"

echo "日志文件: $LOG_FILE"
```

## 技术细节

### 文件命名规则

```
章节文件: <序号>-<章节ID>.md
示例: 1-2.md, 2-3.md, 38-39.md

其中:
- 序号: 从 1 开始的连续整数
- 章节ID: 微信读书的内部章节 ID
```

### 文件大小阈值

```python
if os.path.getsize(file_path) > 3:
    continue  # 跳过
```

- **为什么是 3 字节？**
  - 空文件或只包含换行符的文件 ≤ 3 字节
  - 正常章节至少有标题和内容，远大于 3 字节
  - 过滤损坏或不完整的文件

### 缓存验证

程序在以下情况会重新下载：
1. 文件不存在
2. 文件大小 ≤ 3 字节
3. 手动删除文件后

程序在以下情况跳过：
1. 文件存在且大小 > 3 字节
2. 输出文件已存在

## 总结

WeRead Exporter 的断点续传机制：

| 特性 | 支持情况 | 说明 |
|------|---------|------|
| 章节级别续传 | ✅ 完全支持 | 逐章节检测，精确续传 |
| 输出文件去重 | ✅ 完全支持 | 已存在的格式文件跳过 |
| 缓存持久化 | ✅ 完全支持 | 元数据、图片、章节分离存储 |
| 进度可查询 | ✅ 完全支持 | 多种方式查看进度 |
| 多格式独立 | ✅ 完全支持 | 不同格式独立生成 |
| 自动恢复 | ✅ 完全支持 | 重新运行即可继续 |

**推荐工作流**:
1. 使用 `check_progress.py` 查看当前进度
2. 运行 `python weread.py -b <book_id> -o epub` 继续下载
3. 下载完成后，可随时添加其他格式
4. 定期备份 `cache/` 目录

---

**文档版本**: 1.0
**最后更新**: 2025-12-31
**作者**: Claude Code
