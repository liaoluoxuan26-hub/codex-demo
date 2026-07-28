# 书籍情报与拆书资料包生成器

一个可运行的最小版本：输入书名及可选版本线索，同时查询 Google Books、Open Library 和 Internet Archive，保留来源与获取时间，并生成可供拆书智能体直接使用的 Markdown/JSON 资料包。

## 已实现

- 使用书名、作者、ISBN、出版社、年份进行候选匹配；ISBN 精确命中或多个数据源一致时提高核验等级。
- 显示同名书及不同作者、语言、出版社、年份、ISBN 的版本候选，不静默合并版本。
- 整理书籍基本信息、学科标签；每个字段标记为“已验证 / 部分验证 / 无法验证 / AI推测”。
- 并行请求三个公开 API。单一数据源故障不会中断另外两个查询。
- 保存具体查询网址、UTC 获取时间和数据源；结果持久化到 SQLite。
- 生成、复制并导出 Markdown，也可导出完整 JSON。
- 目录只接受公开响应中的可验证信息。本版接口没有返回目录时明确写“未找到”，绝不生成章节。
- 响应式中文网页以及 REST API。

## 尚未实现 / 已知边界

- 公开 API 通常不提供译者、作者生平或详细目录，因此这些字段可能显示“无法验证”。本版不会用模型补齐事实。
- 尚未接入作者权威资料库，也不进行复杂网页爬取。
- 不做 OCR、PDF/EPUB 解析、Internet Archive 文件内容提取或 AI 目录生成。
- Google Books 在部分网络环境或地区可能限流；无需 API Key，但公共配额不可控。
- “AI推测”目前只用于明确标注基于学科标签的主题归纳，并不调用生成式 AI。

## 项目结构

```text
app/
  main.py       # FastAPI 路由、下载接口
  providers.py  # 三个公开 API 客户端
  service.py    # 匹配、核验、合并、Markdown 生成
  database.py   # SQLite 持久化
  models.py     # 数据契约
static/         # 中文网页
tests/          # 自动化测试
```

## 启动

需要 Python 3.11+。

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload
```

打开 <http://127.0.0.1:8000>。数据库默认写入 `data/books.db`；可通过 `DATABASE_PATH` 环境变量修改。

## API

- `POST /api/reports`：生成并保存资料包。
- `GET /api/reports/{id}`：读取资料包。
- `GET /api/reports/{id}/export.md`：下载 Markdown。
- `GET /api/reports/{id}/export.json`：下载 JSON。
- `GET /api/health`：健康检查。

请求示例：

```bash
curl -X POST http://127.0.0.1:8000/api/reports \
  -H 'Content-Type: application/json' \
  -d '{"title":"The Hobbit","author":"J. R. R. Tolkien"}'
```

## 测试

测试使用模拟公开 API 数据，不依赖外网：

```bash
pytest -q
```
