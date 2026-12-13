# -*- coding: utf-8 -*-
r"""周五第 5 步：混合检索（对应老师 20261211/test5.py 和 RAG3.ipynb 第 13、15、17、18 格）

向量检索按“意思”找，BM25 按字面找，各有各的盲区。混合检索让 Milvus 两路一起查，
再把两路的结果合并排序。写入时指定 BM25BuiltInFunction，Milvus 会自己给每块文字算一份
BM25 的稀疏向量，所以每条数据有两个向量字段：
- dense：稠密向量，词嵌入模型算出来的，按意思检索
- sparse：稀疏向量，Milvus 用 BM25 算出来的，按关键词检索

运行前先启动 Milvus（start_milvus.bat）和 Ollama。
"""
import asyncio
import logging
import os
import re
import warnings

# langchain-community 官方已宣布停止维护，导入时会提示，不影响使用
warnings.filterwarnings("ignore", message="`langchain-community` is being sunset")

import jionlp as jio
from langchain_community.document_loaders import PyPDFLoader
from langchain_core.documents import Document
from langchain_milvus import BM25BuiltInFunction, Milvus
from langchain_ollama import OllamaEmbeddings
from langchain_text_splitters import RecursiveCharacterTextSplitter
from pymilvus import MilvusClient

BASE = os.path.dirname(os.path.abspath(__file__))
PDF_PATH = os.path.join(BASE, "data", "car_info.pdf")

EMBED_MODEL = "qwen3-embedding:0.6b"
OLLAMA_URL = "http://localhost:11434"
MILVUS_URI = "http://localhost:19530"
COLLECTION = "car_info"
TOP_K = 2  # 每种方式取最相关的 2 块

logging.getLogger("pymilvus.milvus_client.async_milvus_client").setLevel(logging.WARNING)

SECTION_HEADERS = "提示信息|警告！|注意！|说明！|帮助信息|图标和插图说明"
SECTION_TITLES = r"第[一二三四五六七八九十]+章|\d+\.\d+"


def clean_pdf_text(text: str) -> str:
    """清洗 PDF 提取文本中的排版折行（第 2 步调整后的版本）。"""
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(rf"(?m)^((?:{SECTION_TITLES})[^\n]*)\n", r"\1\n\n", text)
    text = re.sub(r"(?<=[\u4e00-\u9fff])\n(?=[\u4e00-\u9fff])", "", text)
    text = re.sub(r"(?<=[0-9a-zA-Z])\n(?=[\u4e00-\u9fff])", " ", text)
    text = re.sub(r"(?<=[，；：、）」』])\n(?=[\u4e00-\u9fff])", "", text)
    text = re.sub(rf"({SECTION_HEADERS})(?=[\u4e00-\u9fff])", r"\1\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def char_bigrams(text: str) -> set:
    """把一句话拆成相邻两个字的集合，用来粗略比较两句话像不像。"""
    return {text[i:i + 2] for i in range(len(text) - 1)}


def label_of(text: str, question: str = "") -> str:
    """给一块文字起个短名字。

    一块里可能有好几个小节（1.1、1.2……）：有问题的时候，挑小节里和问题用词重合最多的那个；
    没有小节号，就用开头 8 个字。
    """
    sections = [part for part in re.split(r"\n(?=\d+\.\d+ )", text) if re.match(r"\d+\.\d+ ", part)]
    if not sections:
        return text.replace("\n", " ")[:8]
    if question:
        wanted = char_bigrams(question)
        sections.sort(key=lambda part: len(wanted & char_bigrams(part)), reverse=True)
    return re.match(r"\d+\.\d+ [^\n]{2,12}", sections[0]).group()


# ---------- 1. 加载、清洗、切片 ----------
# 老师用的是 PyMuPDFLoader，需要另装 pymupdf；这里用第 1 步的 PyPDFLoader，用法一样
cleaned_pages = []
for page in PyPDFLoader(PDF_PATH).load():
    content = clean_pdf_text(jio.clean_text(page.page_content, remove_parentheses=False))
    cleaned_pages.append(Document(page_content=content, metadata=page.metadata))

text_splitter = RecursiveCharacterTextSplitter(
    chunk_size=500,
    chunk_overlap=70,
    separators=["\n\n", "\n", "。", "！", "？", " ", ""],
)
chunks = text_splitter.split_documents(cleaned_pages)
print(f"car_info.pdf 切成了 {len(chunks)} 块")

# ---------- 2. 写入 Milvus：每条数据同时存稠密向量和 BM25 稀疏向量 ----------
embeddings = OllamaEmbeddings(model=EMBED_MODEL, base_url=OLLAMA_URL)

vectorstore = Milvus.from_documents(
    documents=chunks,
    embedding=embeddings,
    builtin_function=BM25BuiltInFunction(
        analyzer_params={"type": "chinese"}  # 用 Milvus 内置的中文分词器算 BM25
    ),
    vector_field=["dense", "sparse"],  # 稠密向量、BM25 的稀疏向量
    connection_args={"uri": MILVUS_URI},
    collection_name=COLLECTION,
    # 老师写的是 False（追加写入）；这里每次重建，重复运行不会把同样的内容写两遍
    drop_old=True,
)
print("向量数据库创建成功！")

client = MilvusClient(uri=MILVUS_URI)
client.flush(COLLECTION)  # 让数据立刻落盘，不然下面显示的条数可能是 0
print("集合总数据量：", client.get_collection_stats(COLLECTION))

# ---------- 3. 用 Milvus 原生客户端只查 BM25 这一路（老师 RAG3.ipynb 第 15 格） ----------
client.load_collection(COLLECTION)
results = client.search(
    collection_name=COLLECTION,
    data=["领克汽车"],
    anns_field="sparse",  # 查稀疏向量这个字段
    search_params={"metric_type": "BM25"},  # BM25 必须指定
    limit=3,
    output_fields=["text"],
)
print(f"\n只查 BM25 这一路，问题“领克汽车”，搜索结果数量：{len(results[0])}")
for hit in results[0]:
    print(f"  分数: {hit['distance']:.4f}  文本: {label_of(hit['entity']['text'], '领克汽车')}")

# ---------- 4. 两路结果怎么合并 ----------
# weighted：把两路的分数各自归一化后加权求和，这里向量占 0.6、BM25 占 0.4
weighted_retriever = vectorstore.as_retriever(search_kwargs={
    "k": TOP_K,
    "fetch_k": 20,  # 每一路先各召回 20 条，再合并
    "ranker_type": "weighted",
    "ranker_params": {"weights": [0.6, 0.4]},
})
# rrf：不看分数只看名次，每一路的第 1 名记 1/(60+1) 分、第 2 名记 1/(60+2) 分，再把两路加起来
rrf_retriever = vectorstore.as_retriever(search_kwargs={
    "k": TOP_K,
    "fetch_k": 20,
    "ranker_type": "rrf",
    "ranker_params": {"k": 60},
})


def search(question: str) -> None:
    """同一个问题，分别只用向量、只用 BM25、weighted 合并、rrf 合并，各取前 2 块。"""
    dense_hits = client.search(
        collection_name=COLLECTION,
        data=[embeddings.embed_query(question)],  # 向量检索：先把问题变成向量
        anns_field="dense",
        search_params={"metric_type": "L2"},  # 建库时向量字段默认按 L2 距离建的索引
        limit=TOP_K,
        output_fields=["text"],
    )
    sparse_hits = client.search(
        collection_name=COLLECTION,
        data=[question],  # BM25：直接给原文就行，Milvus 自己分词
        anns_field="sparse",
        search_params={"metric_type": "BM25"},
        limit=TOP_K,
        output_fields=["text"],
    )
    columns = [
        ("只用向量检索", [hit["entity"]["text"] for hit in dense_hits[0]]),
        ("只用 BM25", [hit["entity"]["text"] for hit in sparse_hits[0]]),
        ("weighted 0.6/0.4", [doc.page_content for doc in weighted_retriever.invoke(question)]),
        ("rrf", [doc.page_content for doc in rrf_retriever.invoke(question)]),
    ]
    print(f"\n问题：{question}")
    for title, texts in columns:
        labels = [label_of(text, question) for text in texts] or ["（没有找到）"]
        print(f"  {title:<18}" + "  |  ".join(labels))


for question in ["汽车车顶行李架最大载荷是多少？", "轮胎气压打多少？", "机油灯变红要紧吗？"]:
    search(question)

mine = input("\n再试一个问题（直接回车跳过）：").strip()
if mine:
    search(mine)

client.close()
asyncio.run(vectorstore._async_milvus_client.close())  # 关闭连接
