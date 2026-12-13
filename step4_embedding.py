# -*- coding: utf-8 -*-
"""周五第 1 步：词嵌入，也就是向量化（对应老师 20261211/test1.py）

词嵌入模型能把一段文字变成一串数字（向量），意思越接近的文字，向量的方向也越接近。
有了向量，后面才能在 Milvus 里按“意思”来检索。

- 数据：峨眉山讲解词.docx，按页读取、清洗、切片
- 模型：本地 Ollama 里的 qwen3-embedding:0.6b（输出 1024 个数字）

运行前要确认 Ollama 已经启动（任务栏右下角有羊驼图标）。
"""
import os
import warnings

warnings.filterwarnings("ignore", message="`langchain-community` is being sunset")

import jionlp as jio
import numpy as np
from langchain_community.document_loaders import UnstructuredWordDocumentLoader
from langchain_core.documents import Document
from langchain_ollama import OllamaEmbeddings
from langchain_text_splitters import RecursiveCharacterTextSplitter

BASE = os.path.dirname(os.path.abspath(__file__))
WORD_PATH = os.path.join(BASE, "data", "峨眉山讲解词.docx")

EMBED_MODEL = "qwen3-embedding:0.6b"
OLLAMA_URL = "http://localhost:11434"  # 老师课件里填的是他自己电脑的 IP，本机用 localhost


def load_word_pages(path):
    """按页读取 Word，每页一个 Document，并且不带页眉、页脚和分页符。

    第 1 步里的 paged 模式会把页眉、页脚也算进正文，所以这里用 elements 模式读取，
    过滤以后再把同一页的段落拼回一页。
    """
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

print(f"【加载并清洗】峨眉山讲解词.docx 共 {len(cleaned_documents)} 页：")
for doc in cleaned_documents:
    print(f"  第 {doc.metadata['page_number']} 页 | {len(doc.page_content):>3} 字"
          f" | {doc.page_content[:24].replace(chr(10), ' ')} ...")

# ---------- 2. 切片 ----------
text_splitter = RecursiveCharacterTextSplitter(
    separators=["\n\n", "\n", r"(?<=[。！？])", " ", ""],
    is_separator_regex=True,
    chunk_size=500,
    chunk_overlap=75,
    length_function=len,
)
texts = text_splitter.split_documents(cleaned_documents)
print(f"\n【切片】chunk_size=500，chunk_overlap=75，切成了 {len(texts)} 块")

# ---------- 3. 词嵌入模型 ----------
embeddings = OllamaEmbeddings(model=EMBED_MODEL, base_url=OLLAMA_URL)

# 老师的写法是 embed_documents([第一块])，这里用 embed_query，一次只转一句，结果一样
first_vector = embeddings.embed_query(texts[0].page_content)
print("\n【词嵌入】第一块文字变成了向量：")
print("  文字：", texts[0].page_content[:30].replace("\n", " "), "...")
print("  向量的类型：", type(first_vector))
print("  向量的维度：", len(first_vector))
print("  前 5 个数字：", [round(x, 4) for x in first_vector[:5]])

# ---------- 4. 向量为什么能按意思检索 ----------
SENTENCES = [
    "金顶是峨眉山的象征，海拔 3079 米。",
    "峨眉山的最高峰有多高？",
    "旺季门票 160 元。",
]
vectors = np.array(embeddings.embed_documents(SENTENCES))

print("\n【意思越接近，向量越接近】三句话两两之间的余弦相似度（1 最像，0 不相干）：")
print(f"{'':>16}" + "".join(f"{'第 %d 句' % (i + 1):>10}" for i in range(len(SENTENCES))))
for i, sentence in enumerate(SENTENCES):
    print(f"第 {i + 1} 句：{sentence}")
for i in range(len(SENTENCES)):
    scores = [float(vectors[i] @ vectors[j]) for j in range(len(SENTENCES))]
    print(f"{'第 %d 句' % (i + 1):>16}" + "".join(f"{score:>10.3f}" for score in scores))
print("第 1 句和第 2 句用词不一样，但意思相关，相似度明显高于第 1 句和第 3 句")
