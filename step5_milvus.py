# -*- coding: utf-8 -*-
r"""周五第 2 步：把向量写进 Milvus（对应老师 20261211/test2.py）

Milvus 是向量数据库，专门存向量、按相似度检索。
这一步把峨眉山讲解词切块后的向量写进去：集合（collection）相当于关系数据库里的一张表，
每一条数据 = 原文 + 向量 + 主键。

运行前先双击 E:\GLM\luj\aitop_23535\milvus\start_milvus.bat，把 Milvus 启动起来。
"""
import asyncio
import logging
import os
import warnings

warnings.filterwarnings("ignore", message="`langchain-community` is being sunset")

import jionlp as jio
from langchain_community.document_loaders import UnstructuredWordDocumentLoader
from langchain_core.documents import Document
from langchain_milvus import Milvus
from langchain_ollama import OllamaEmbeddings
from langchain_text_splitters import RecursiveCharacterTextSplitter
from pymilvus import MilvusClient

# pymilvus 的异步客户端默认把日志级别设成了 DEBUG，连接时会打一行调试信息，这里调回 WARNING
logging.getLogger("pymilvus.milvus_client.async_milvus_client").setLevel(logging.WARNING)

BASE = os.path.dirname(os.path.abspath(__file__))
WORD_PATH = os.path.join(BASE, "data", "峨眉山讲解词.docx")

EMBED_MODEL = "qwen3-embedding:0.6b"
OLLAMA_URL = "http://localhost:11434"  # 老师课件里填的是他自己电脑的 IP，本机用 localhost
MILVUS_URI = "http://localhost:19530"  # Milvus 的地址和端口（默认 19530）
COLLECTION = "travel_knowledge_base"   # 集合名


def load_word_pages(path):
    """按页读取 Word，每页一个 Document，并且不带页眉、页脚和分页符。"""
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


# ---------- 1. 加载并清洗 ----------
cleaned_documents = []
for doc in load_word_pages(WORD_PATH):
    cleaned_content = jio.clean_text(doc.page_content, remove_parentheses=False)
    cleaned_documents.append(Document(page_content=cleaned_content, metadata=doc.metadata))

# ---------- 2. 切片 ----------
text_splitter = RecursiveCharacterTextSplitter(
    separators=["\n\n", "\n", r"(?<=[。！？])", " ", ""],
    is_separator_regex=True,
    chunk_size=500,
    chunk_overlap=75,
    length_function=len,
)
texts = text_splitter.split_documents(cleaned_documents)
print(f"{len(cleaned_documents)} 页切成 {len(texts)} 块")

# ---------- 3. 写入 Milvus ----------
embeddings = OllamaEmbeddings(model=EMBED_MODEL, base_url=OLLAMA_URL)

vector = Milvus.from_documents(
    documents=texts,
    embedding=embeddings,
    connection_args={"uri": MILVUS_URI},  # Milvus 端口（默认 19530）
    collection_name=COLLECTION,
    # 老师课件里没有这一项：不加的话，重复运行会把同样的内容再写一遍。加上它，每次先删后建
    drop_old=True,
    enable_dynamic_field=True,
)
print("向量数据库创建成功！")

# ---------- 4. 核对：写进去了多少条 ----------
client = MilvusClient(uri=MILVUS_URI)
client.flush(COLLECTION)  # 让数据立刻落盘，不然下面显示的条数可能是 0
print("集合总数据量：", client.get_collection_stats(COLLECTION))
client.close()

# ---------- 5. 试查 ----------
question = "峨眉山有哪些景点？"
print(f"\n试查：{question}")
for i, doc in enumerate(vector.similarity_search(question, k=2), 1):
    print(f"  Top{i}（第 {doc.metadata['page_number']} 页）：{doc.page_content[:40].replace(chr(10), ' ')} ...")

asyncio.run(vector._async_milvus_client.close())  # 关闭连接
