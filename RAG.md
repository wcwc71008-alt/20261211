
## 一、RAG 是什么，分哪几步

RAG（Retrieval-Augmented Generation，检索增强生成）：回答问题之前，先从自己的资料里**检索**出和问题相关的内容，再让大模型**照着这些内容**回答。模型不用提前背下资料，资料更新了只要重新入库。

| 步骤 | 做什么 |
|---|---|
| 1. 文档加载 | 把 PDF、Word 读成一个个 Document（一段文字 + 它的出处） |
| 2. 数据清洗 | 合并排版折行，去掉电话、网址、邮箱 |
| 3. 切片 | 把长文档切成 500 字左右的小块（chunk） |
| 4. 词嵌入（向量化） | 每块文字变成 1024 个数字 |
| 5. 入库 | 把文字和数字一起存进向量数据库 Milvus |
| 6. 检索 | 问题也变成数字，在库里找最像的几块 |
| 7. 生成 | 把问题和检索到的几块一起交给大模型，照着回答 |

第 6、7 步合起来就是 RAG。接到 `create_agent` 里以后，"要不要检索"由模型自己决定：检索器被包装成一个工具，模型需要时就去调用。

| 名词 | 大白话 |
|---|---|
| Document | LangChain 里装一段文字的对象：`.page_content` 是正文，`.metadata` 是出处（页码、文件名等） |
| chunk | 切出来的一个小块 |
| 词嵌入 / 向量 | 词嵌入是把文字变成一串数字，这串数字就叫向量；意思越像的句子，数字的方向越接近 |
| 向量数据库 | 专门存向量的数据库，能很快找出"最像"的几条 |
| BM25 | 按关键词算分的经典算法：问题里的词在某一块里出现得多、又比较少见，这一块分就高 |
| 混合检索 | 向量检索（按意思）和 BM25（按字面）两路一起查，再把结果合并 |

---

## 二、文档加载器

这一步把 PDF 和 Word 读成一个个 Document，后面才能用同一套代码处理。

**读 PDF**：用 `PyPDFLoader`，每页读成一个 Document。

```python
pdf_pages = PyPDFLoader(PDF_PATH).load()
```

**读 Word**：用 `UnstructuredWordDocumentLoader`，把 `mode` 换成三个值各读一遍。

```python
for mode in ("single", "elements", "paged"):
    docs = UnstructuredWordDocumentLoader(file_path=WORD_PATH, mode=mode).load()
```

**运行结果**：

```text
该 PDF 一共包含 6 页
  single 模式：1 个 Document（整篇文档算一个）
elements 模式：40 个 Document（每个标题、段落各算一个）
   paged 模式：5 个 Document（每页算一个）
```

出处都记在 `metadata` 里。PDF 每一页有 `page`（从 0 开始数）和 `page_label`（从 1 开始），显示"第几页"要用 `page + 1`。Word 用 `elements` 模式读出来时，每个 Document 的 `metadata` 里还多一个 `category`（类型）和 `page_number`（页码）。示例文件读出来 7 种类型：`Title` 13、`UncategorizedText` 13、`ListItem` 7、`PageBreak` 4、`Header` 1、`Table` 1、`Footer` 1。

页眉、页脚、页码不是正文，按 `category` 过滤掉：

```python
SKIP_CATEGORIES = {"Header", "Footer", "PageNumber"}
filtered = [
    doc for doc in elements
    if doc.metadata.get("category") not in SKIP_CATEGORIES
]
```

```text
过滤前 40 个元素，过滤掉页眉、页脚、页码后剩 38 个
剩下的里面还有 4 个内容为空的分页符（PageBreak），入库前也要去掉
```

**跑出来的三个发现：**

1. **Word 按页读取靠的是文件里的"分页标记"。** Word 保存过的文件自带这个标记，程序生成的文件没有，`paged` 模式就把整篇读成 1 页。`make_sample_data.py` 里给 4 个标题补了这个标记，才是 5 页。
2. **`paged` 模式会把页眉、页脚算进第 1 页。** 示例文件第 1 页的开头是页眉"峨眉山景区讲解词 · 示例数据"，结尾是页脚"示例数据，仅供课程练习 · 第 页"。原因是页眉页脚没有页码，加载器把它们都归到了第 1 页。所以后面几步我没有直接用 `paged`，而是用 `elements` 读、过滤、再按页拼回去：

   ```python
   def load_word_pages(path):
       loader = UnstructuredWordDocumentLoader(file_path=path, mode="elements")
       pages = {}
       for element in loader.load():
           if element.metadata.get("category") in {"Header", "Footer", "PageNumber", "PageBreak"}:
               continue
           pages.setdefault(element.metadata.get("page_number", 1), []).append(element.page_content)
       return [
           Document(
               page_content="\n\n".join(parts),
               metadata={"source": path, "page_number": number},
           )
           for number, parts in sorted(pages.items())
       ]
   ```

3. **分页符 `PageBreak` 也要过滤掉。** 它的内容是空字符串，上面按三类过滤后剩的 38 个里就有 4 个这样的。

---

## 三、数据清洗

清洗没有统一的模板，要先看原始文字长什么样，再定规则。这次清洗的是 PDF，分两步。

**清洗前**（pypdf 抽出来的第 2 页，排版折行把一句话拆成了好几行）：

```text
提示信息车顶行李架的最大载荷为 75 公斤。装载行李时，应把较重的物品放在靠近车顶中央
的位置，并让重量均匀分布在两侧横梁上。行李架上的物品必须用专用绑带牢固固定，行驶 50
公里后请停车检查一次。
```

**第一步，jionlp 清洗。** 先试了它的几个函数：

| 函数 | 作用 | 示例：清洗前 → 清洗后 |
|---|---|---|
| `jio.remove_phone_number` | 只删电话 | `请拨打电话13800138000，或400-123-4567` → `请拨打电话，或` |
| `jio.remove_url` | 只删网址 | `…请访问 https://www.example.com/car/manual 查看视频教程。` → `…请访问  查看视频教程。` |
| `jio.remove_email` | 只删邮箱 | `客服邮箱：support@example.com。` → `客服邮箱：。` |
| `jio.clean_text` | 一键清洗，上面几种一起做 | `客服电话：400-123-4567。客服邮箱：support@example.com。` → `客服电话：。客服邮箱：。` |
| `jio.split_sentence` | 中文分句 | 返回 `['金顶是峨眉山的象征，海拔 3079 米。', '天气晴朗时，…']` |

`jio.clean_text` 的默认写法会把括号连同里面的内容一起删掉，"冷车""旺季日期"这些有用信息会丢，所以正式清洗时加了 `remove_parentheses=False`：

```text
默认写法： 旺季门票 160 元，淡季门票 110 元。
加上 remove_parentheses=False： 旺季（1 月 16 日至 12 月 14 日）门票 160 元，淡季门票 110 元。
```

**第二步，用正则合并排版折行。** 规则是对着上面的原始文字一条一条加出来的：

```python
SECTION_HEADERS = "提示信息|警告！|注意！|说明！|帮助信息|图标和插图说明"
SECTION_TITLES = r"第[一二三四五六七八九十]+章|\d+\.\d+"


def clean_pdf_text(text: str) -> str:
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    # 小标题后面补一个空行，免得下面的合并规则把小标题和正文粘在一起
    text = re.sub(rf"(?m)^((?:{SECTION_TITLES})[^\n]*)\n", r"\1\n\n", text)
    # 合并汉字之间的排版折行
    text = re.sub(r"(?<=[\u4e00-\u9fff])\n(?=[\u4e00-\u9fff])", "", text)
    # 行尾是数字或字母、下一行是汉字：合并后补一个空格
    text = re.sub(r"(?<=[0-9a-zA-Z])\n(?=[\u4e00-\u9fff])", " ", text)
    # 合并标点后的折行
    text = re.sub(r"(?<=[，；：、）」』])\n(?=[\u4e00-\u9fff])", "", text)
    # 在常见标题词后恢复换行，避免「提示信息警告！」粘在一起
    text = re.sub(rf"({SECTION_HEADERS})(?=[\u4e00-\u9fff])", r"\1\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


for doc in pdf_pages:
    cleaned_content = clean_pdf_text(jio.clean_text(doc.page_content, remove_parentheses=False))
    cleaned_documents.append(Document(page_content=cleaned_content, metadata=doc.metadata))
```

**清洗后**（第 2 页的开头，6 页总字数 1823 → 1748）：

```text
第一章 车辆规格

1.1 车顶行李架

提示信息
车顶行李架的最大载荷为 75 公斤。装载行李时，应把较重的物品放在靠近车顶中央的位置，并让重量均匀分布在两侧横梁上。行李架上的物品必须用专用绑带牢固固定，行驶 50 公里后请停车检查一次。
警告！
车顶装载物品后，车辆重心升高，转弯和刹车时的稳定性会下降。车顶载有行李时，最高车速不要超过每小时 120 公里，进入地下车库前请确认限高。
```

**调规则时遇到的三个问题：**

| 问题 | 怎么改的 |
|---|---|
| 只合并"汉字之间的折行"和"标点后的折行"时，小标题和正文粘在了一起（`1.1 车顶行李架提示信息`、`…请停车检查一次。警告！`） | 合并之前先在小标题后面补一个空行；标点里去掉 `。！？`，因为这份 PDF 里句号后面的换行就是新的一段 |
| 行尾是数字的折行合并不了（`行驶 50` 换行后接 `公里后`） | 加一条：行尾是数字或字母、下一行是汉字时也合并，中间补一个空格 |
| 删掉电话、网址、邮箱后留下空壳：`客服电话：。客服邮箱：。`、`请访问  查看视频教程。` | 没有再处理 |

---

## 四、切片

用 `RecursiveCharacterTextSplitter`，按 `separators` 里的顺序找切点：先找空行，再找换行，再找句末标点，都找不到才按字数硬切；切完把小块合并到 `chunk_size` 以内。

```python
text_splitter = RecursiveCharacterTextSplitter(
    separators=["\n\n", "\n", r"(?<=[。！？])", " ", ""],
    is_separator_regex=True,
    chunk_size=500,
    chunk_overlap=75,
    length_function=len,
)
chunks = text_splitter.split_documents(cleaned_documents)
```

| 参数 | 含义 | 这次用的值 |
|---|---|---|
| `chunk_size` | 每块最多多少字 | 500 |
| `chunk_overlap` | 相邻两块重复多少字 | 75（`chunk_size` 的 15%） |
| `separators` | 切点的优先顺序，从粗到细 | 空行、换行、句末标点、空格、任意位置 |
| `is_separator_regex` | 分隔符按不按正则表达式理解 | `True`，不然句末标点那条正则不生效 |
| `length_function` | 怎么算长度 | `len`，中文一个字算 1 |

**运行结果**（清洗后的 car_info.pdf）：

```text
6 页文字切成了 6 块，每一块还是一个 Document：Document
  块1 | 第 1 页 | 169 字 | 领克汽车用户手册说明：本文件是临时示例数 ...
  块2 | 第 2 页 | 445 字 | 第一章 车辆规格  1.1 车顶行李架  ...
  块3 | 第 3 页 | 291 字 | 第二章 仪表与指示灯  2.1 仪表盘  ...
  块4 | 第 4 页 | 307 字 | 第三章 保养信息  3.1 保修期限   ...
  块5 | 第 5 页 | 274 字 | 第四章 多媒体与导航  4.1 蓝牙连接 ...
  块6 | 第 6 页 | 262 字 | 第五章 应急处理  5.1 轮胎漏气   ...
```

每页都不到 500 字，所以一块就是一页。

**`chunk_size` 越小，块越多、越碎**（同一份 PDF）：

| chunk_size | chunk_overlap | 块数 | 最短 | 最长 |
|---|---|---|---|---|
| 500 | 75 | 6 | 169 | 445 |
| 200 | 30 | 14 | 19 | 192 |
| 100 | 15 | 28 | 4 | 99 |

100 / 15 时能看到重叠：相邻两块重复了 7 个字"图标和插图说明"。

**句末标点这一级的切点，试了三种写法**（拿最长的一段 94 字来试，`chunk_size=60`、不重叠）：

| 写法 | 切出来的结果 |
|---|---|
| 正则写法，但句号后面多了一个空格 `(?<=\。！？ )` | 切成 4 块，在空格处和词中间硬切：`…绑带牢固` / `固定，行驶` |
| 直接写 `"。", "！", "？"` | 切成 2 块，但句号跑到了下一块开头：`。行李架上的…` |
| 正则 `(?<=[。！？])`，再加 `is_separator_regex=True` | 切成 2 块，句号留在句尾：`…两侧横梁上。` / `行李架上的…` |

第二种写法里，句号被当成切点拿走了，拼下一块时加在了下一块的开头。第三种写法用的是"句号后面的位置"，句号不动，所以最后用的是第三种。500 / 75 的参数下这份 PDF 一页就是一块，根本走不到句号这一级，所以三种写法看不出区别；要把 `chunk_size` 调小才看得出来。

---

## 五、词嵌入（向量化）

```python
embeddings = OllamaEmbeddings(model="qwen3-embedding:0.6b", base_url="http://localhost:11434")
first_vector = embeddings.embed_query(texts[0].page_content)
```

**运行结果**：

```text
向量的类型： <class 'list'>
向量的维度： 1024
前 5 个数字： [-0.0797, 0.0433, -0.0108, -0.0511, 0.0305]
```

输入是峨眉山讲解词：5 页（396、411、127、260、148 字）清洗、切片后是 5 块，脚本把第一块变成了 1024 个数字。

这串数字本身看不出意思，但意思接近的句子，向量的方向也接近。所以又拿三句话两两比较了一遍：

```python
vectors = np.array(embeddings.embed_documents(SENTENCES))
scores = [float(vectors[i] @ vectors[j]) for j in range(len(SENTENCES))]
```

得到的是余弦相似度（1 最像、0 不相干）：

| | 金顶是峨眉山的象征，海拔 3079 米。 | 峨眉山的最高峰有多高？ | 旺季门票 160 元。 |
|---|---|---|---|
| 金顶是峨眉山的象征，海拔 3079 米。 | 1.000 | **0.747** | 0.334 |
| 峨眉山的最高峰有多高？ | **0.747** | 1.000 | 0.317 |
| 旺季门票 160 元。 | 0.334 | 0.317 | 1.000 |

第 1 句和第 2 句用词几乎不一样，但说的是同一件事，相似度 0.747；和门票那句只有 0.334。这就是后面能"按意思检索"的原因。

---

## 六、写入 Milvus

`Milvus.from_documents(...)` 一步完成"算向量 + 建集合 + 写入"：

```python
vector = Milvus.from_documents(
    documents=texts,
    embedding=embeddings,
    connection_args={"uri": "http://localhost:19530"},  # Milvus 端口（默认 19530）
    collection_name="travel_knowledge_base",            # 集合，相当于一张表
    drop_old=True,        # 每次先删后建，重复运行不会写重
    enable_dynamic_field=True,
)
```

**运行结果**（节选）：

```text
5 页切成 5 块
向量数据库创建成功！
集合总数据量： {'row_count': 5}

试查：峨眉山有哪些景点？
  Top1（第 2 页）：二、主要景点 （一）金顶 金顶是峨眉山的象征，海拔 3079 米。金顶上最引人注 ...
```

第 2 名是第 1 页。

**两个要注意的地方：**

- 入库后要刷新一次（`client.flush(COLLECTION)`）。不刷新的话查条数会显示 0，数据其实已经在。
- `drop_old=True` 不能漏。不加的话同样的脚本跑两次，库里的内容就会有两份。

---

## 七、检索 + 接入 create_agent

这一步把检索器包装成工具，接到 `create_agent` 里，让模型自己决定什么时候去检索：

```python
MODEL = ChatOllama(model="qwen3.5:4b", base_url="http://localhost:11434",
                   reasoning=False, num_ctx=4096, keep_alive="1m")

vector = Milvus(embedding_function=embeddings, connection_args={"uri": MILVUS_URI},
                collection_name="travel_knowledge_base", enable_dynamic_field=True)
retriever = vector.as_retriever(search_kwargs={"k": 2})  # 每次取最相关的 2 块

# 把检索器包装成工具，名字和说明是给模型看的
retriever_tool = create_retriever_tool(
    retriever,
    name="travel_knowledge_base",
    description="当你搜索旅游相关的知识的时候你就可以调用该工具查询旅游知识库",
)

agent = create_agent(model=MODEL, tools=[retriever_tool], system_prompt=SYSTEM_PROMPT)
result = agent.invoke({"messages": [("user", "峨眉山有哪些景点？")]})
```

提示词里写了三件事：先检索再回答、只根据检索到的内容回答、数字和日期照原文写。

```python
SYSTEM_PROMPT = (
    "你是峨眉山景区的讲解员。回答问题前先用工具检索知识库，"
    "只能根据检索到的内容回答；检索不到就如实说知识库里没有，不要编造。"
    "数字、日期、等级这类事实要照原文写，不要改写，也不要补充原文没有的内容。回答要简短。"
)
```

**运行过程**（输出有删减）：

```text
[用户] 峨眉山有哪些景点？
[AI 调工具] travel_knowledge_base({'query': '峨眉山有哪些景点'})
[工具返回] 检索到 2 块
[回答] 峨眉山的主要景点包括：金顶、万年寺、清音阁和生态猴区。此外，峨眉山还有日出、云海、佛光和圣灯这四大奇观。
（用时 18.6 秒）
```

**一共跑了三次**：

| 问题 | 模型调用工具时传的参数 | 回答 | 用时 |
|---|---|---|---|
| 峨眉山有哪些景点？ | `峨眉山有哪些景点` | 金顶、万年寺、清音阁和生态猴区。此外还有日出、云海、佛光和圣灯这四大奇观 | 18.6 秒 |
| 峨眉山门票多少钱？旺季是什么时候？ | 先查 `峨眉山门票价格`，再查 `峨眉山旺季时间`（自己拆成两次检索） | 旺季（1 月 16 日至 12 月 14 日）门票 160 元，淡季门票 110 元。景区全年开放 | 12.7 秒 |
| 乐山大佛有多高？ | `乐山大佛高度` | 知识库主要是峨眉山的信息，没有找到乐山大佛的高度 | 12.5 秒 |

**三个观察：**

1. 模型会自己判断：知识库里有的就调用工具再回答；一次问两件事时会分两次检索；知识库里没有的，会如实说没有。
2. **RAG 只保证答案有依据，不保证模型转述时不出错。** 调提示词之前，模型有一次把原文的"国家二级保护动物"写成"一级"，另一次把"1 月 16 日至 12 月 14 日"写成"至次年 12 月 14 日"。后来在 `system_prompt` 里加了"数字、日期、等级要照原文写"，这两道题再跑就对了，但不能保证每次都对，关键数字还是要回原文核对。
3. 给工具加 `response_format="content_and_artifact"`，检索到的 Document 会原样带回来，打印时能标出来源页码。重新连接知识库时要和建库时一样写上 `enable_dynamic_field=True`，否则读不回页码。

---

## 八、BM25 关键词检索

BM25 按字面匹配：先把问题用 jieba 切成词，再看每个词在各块里出现的情况。中文词之间没有空格，所以要自己写分词函数：

```python
def chinese_tokenizer(text: str):
    return [word for word in jieba.cut(text) if word.strip()]

bm25_retriever = BM25Retriever.from_documents(chunks, preprocess_func=chinese_tokenizer)
bm25_retriever.k = 2
```

**运行结果**（car_info.pdf，6 块）：

| 问题 | jieba 分词 | BM25 的第 1 名 | 说明 |
|---|---|---|---|
| 汽车车顶行李架最大载荷是多少？ | `汽车 车顶 行李架 最大 载荷 是 多少 ？` | 1.1 车顶行李架（4.98 分） | 找对了，命中的词：车顶、行李架、最大、载荷 |
| 轮胎气压打多少？ | `轮胎气压 打 多少 ？` | 2.2 常见指示灯（1.34 分） | **找错了**。写标准胎压的那一节只说"胎压"，"轮胎气压"四个字连在一起只出现在指示灯那一页 |
| 机油灯变红要紧吗？ | `机 油灯 变 红 要紧 吗 ？` | 没有找到 | jieba 把"机油"切成了"机"和"油灯"，一个词都对不上 |

BM25 的两个弱点都看到了：换一种说法就对不上；分词切错了也找不到。

---

## 九、混合检索

混合检索让 Milvus 两路一起查。写入时指定 `BM25BuiltInFunction`，Milvus 会自己给每块文字再算一份 BM25 的向量，所以每条数据有两个向量字段：

| 字段 | 谁算的 | 按什么检索 |
|---|---|---|
| `dense`（稠密向量） | 词嵌入模型，1024 个数字 | 意思 |
| `sparse`（稀疏向量） | Milvus 内置的 BM25 | 关键词 |

```python
vectorstore = Milvus.from_documents(
    documents=chunks,
    embedding=embeddings,
    builtin_function=BM25BuiltInFunction(analyzer_params={"type": "chinese"}),
    vector_field=["dense", "sparse"],
    connection_args={"uri": "http://localhost:19530"},
    collection_name="car_info",
    drop_old=True,
)
```

写入结果：`向量数据库创建成功！`，`集合总数据量： {'row_count': 6}`。

两路结果有两种合并方式：

```python
weighted_retriever = vectorstore.as_retriever(search_kwargs={
    "k": 2, "fetch_k": 20,
    "ranker_type": "weighted", "ranker_params": {"weights": [0.6, 0.4]},
})
rrf_retriever = vectorstore.as_retriever(search_kwargs={
    "k": 2, "fetch_k": 20,
    "ranker_type": "rrf", "ranker_params": {"k": 60},
})
```

| 方式 | 怎么合 | 特点 |
|---|---|---|
| `weighted`（加权） | 两路的分数各自归一化后加权求和，这里向量占 0.6、BM25 占 0.4 | 看分数。一路分数特别高时，会把另一路压下去 |
| `rrf`（倒数排名融合） | 不看分数，只看名次：每一路第 1 名记 1/(60+1) 分，第 2 名记 1/(60+2) 分，再把两路加起来 | 看名次，不受分数差距影响 |

`fetch_k` 是每一路先召回多少条候选再合并；`k=60` 是用来缩小名次之间差距的常数。

**运行结果**（同一个问题，四种方式各取前 2 块）：

| 问题 | 只用向量检索 | 只用 BM25 | weighted 0.6/0.4 | rrf |
|---|---|---|---|---|
| 汽车车顶行李架最大载荷是多少？ | 1.1 车顶行李架｜封面 | 1.1 车顶行李架｜封面 | 1.1 车顶行李架｜封面 | 1.1 车顶行李架｜封面 |
| 轮胎气压打多少？ | **1.3 轮胎与胎压**｜5.1 轮胎漏气 | 2.2 常见指示灯｜封面 | 2.2 常见指示灯｜**1.3 轮胎与胎压** | **1.3 轮胎与胎压**｜封面 |
| 机油灯变红要紧吗？ | **2.2 常见指示灯**｜3.2 保养周期 | （没有找到） | **2.2 常见指示灯**｜3.2 保养周期 | **2.2 常见指示灯**｜3.2 保养周期 |

（"封面"指 PDF 第 1 页那块，里面有目录。）

**怎么看这张表：**

- 第 2 行：向量检索找对了，BM25 找错了。加权合并时，BM25 那一路把错的"2.2 常见指示灯"顶到了第一——它的分数是 4.98，第二名只有 0.69，差了 7 倍，归一化后接近满分；向量那边的分数差距很小（1.04 对 1.12），压不过它。RRF 只看名次，对的那块保持第一。
- 第 3 行：BM25 一个词都对不上、一条都找不到，混合检索靠向量那一路补位，结果不受影响。
- 第 1 行：两路结果一致，怎么合都一样。

所以混合检索的意义是互补：一路失手时另一路补上。合并方式上，加权排序会让只被一路找到的内容吃亏，RRF 不用调权重、更稳。

---

## 十、踩过的坑

| 现象 | 原因 | 解决 |
|---|---|---|
| Word 的 `paged` 模式只读出 1 个 Document | 程序生成的 docx 没有分页标记 | 生成文件时给标题补上 `lastRenderedPageBreak` |
| 加载 `paged` 模式时提示已弃用、让改用 `chunking_strategy="by_page"`，照着改直接报 `ValueError` | 安装的 unstructured 0.17.2 不认识这个值 | 继续用 `mode="paged"` |
| 原生客户端查向量字段报 `metric type not match: expected=L2 actual=COSINE` | 建库时向量字段默认按 L2 距离建索引 | 查询时写 `{"metric_type": "L2"}`。词嵌入模型的向量长度是 1，按 L2 排和按余弦排结果一样 |
| 写入 Milvus 报 `Insert missed an field` | 不开动态字段时，字段是按第一批数据的 metadata 建的，后面数据的键不一样就插不进去 | 同一批数据的 metadata 键保持一致，或者开 `enable_dynamic_field` |
| 重新连上知识库后页码是 `None` | 建库时开了 `enable_dynamic_field`，重新连接时没开 | 两边写一致 |
| 每次运行第一行多出 pymilvus 的 DEBUG 日志 | pymilvus 的异步客户端默认把日志级别设成了 DEBUG | `logging.getLogger("pymilvus.milvus_client.async_milvus_client").setLevel(logging.WARNING)` |
| 对话模型调 `/api/embed` 报 501 `This server does not support embeddings` | 对话模型本身不能出向量，不是设置问题 | 换成 `qwen3-embedding:0.6b` |
| 检索 + 生成这一步报 `failed to allocate CUDA_Host buffer` 或 `mem_buffer != NULL`，其他程序同时报 `MemoryError` | **内存不够**。这一步要同时加载对话模型（约 7 GB）和词嵌入模型（约 2 GB），加上平时已经用掉的 19.5 GB，顶到了这台电脑的上限（16 GB 内存 + 虚拟内存，提交上限 28.8 GB） | 对话模型上下文改成 4096、回答完 1 分钟自动卸载；清掉 Docker 虚拟机里的文件缓存（占 6.75 GB，实际只用了 1 GB） |
