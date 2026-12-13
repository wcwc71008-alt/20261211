# -*- coding: utf-8 -*-
"""周四第 1 步：文档加载器（对应老师 20261210/test1.py）

- PyPDFLoader 读 PDF，每页得到一个 Document
- UnstructuredWordDocumentLoader 读 Word，有 single / elements / paged 三种模式
- 不管用哪种加载器，读进来的都是 Document 对象，后面才能用同一套代码处理
"""
import logging
import os
import warnings
from collections import Counter

# langchain-community 官方已宣布停止维护，每次导入都会提示一次，不影响使用
warnings.filterwarnings("ignore", message="`langchain-community` is being sunset")

from langchain_community.document_loaders import (  # noqa: E402
    PyPDFLoader,
    UnstructuredWordDocumentLoader,
)

BASE = os.path.dirname(os.path.abspath(__file__))
PDF_PATH = os.path.join(BASE, "data", "car_info.pdf")
WORD_PATH = os.path.join(BASE, "data", "峨眉山讲解词.docx")

# ---------- 1. 加载 PDF ----------
pdf_loader = PyPDFLoader(PDF_PATH)
pdf_pages = pdf_loader.load()

print("【PDF：PyPDFLoader】")
print("载入后的变量类型为：", type(pdf_pages))
print("该 PDF 一共包含", len(pdf_pages), "页")
print("每一个元素的类型：", type(pdf_pages[0]))
print("第 1 页的 metadata：", pdf_pages[0].metadata)
print("第 1 页的内容：", pdf_pages[0].page_content[:60].replace("\n", " "), "...")

# ---------- 2. 加载 Word：三种模式 ----------
print("\n【Word：UnstructuredWordDocumentLoader 的三种模式】")
results = {}
for mode in ("single", "elements", "paged"):
    word_loader = UnstructuredWordDocumentLoader(file_path=WORD_PATH, mode=mode)
    if mode == "paged":
        # paged 模式每次加载都会打一条“已弃用”的警告，但功能还能用，这里按老师讲的写法演示，
        # 所以加载的时候临时把 WARNING 级别的日志关掉
        logging.disable(logging.WARNING)
        results[mode] = word_loader.load()
        logging.disable(logging.NOTSET)
    else:
        results[mode] = word_loader.load()

print(f"{'single':>8} 模式：{len(results['single'])} 个 Document（整篇文档算一个）")
print(f"{'elements':>8} 模式：{len(results['elements'])} 个 Document（每个标题、段落各算一个）")
print(f"{'paged':>8} 模式：{len(results['paged'])} 个 Document（每页算一个）")

print("\npaged 模式各页的内容（开头 24 字 / 结尾 24 字）：")
for doc in results["paged"]:
    text = doc.page_content.replace("\n", " ")
    print(f"  第 {doc.metadata.get('page_number')} 页 | {len(doc.page_content):>3} 字"
          f" | {text[:24]} ... | ... {text[-24:]}")

# ---------- 3. elements 模式：每个元素都带一个 category ----------
elements = results["elements"]
print("\n【elements 模式：每个元素都带一个 category】")
for category, count in Counter(doc.metadata.get("category") for doc in elements).most_common():
    print(f"  {category}: {count}")

print("\n前 6 个元素：")
for doc in elements[:6]:
    print(f"  {doc.metadata.get('category'):<18}| {doc.page_content[:28]}")
print("其中一个元素的 metadata：", elements[3].metadata)

# ---------- 4. 过滤页眉、页脚、页码 ----------
SKIP_CATEGORIES = {"Header", "Footer", "PageNumber"}
filtered = [
    doc for doc in elements
    if doc.metadata.get("category") not in SKIP_CATEGORIES
]
print(f"\n过滤前 {len(elements)} 个元素，过滤掉页眉、页脚、页码后剩 {len(filtered)} 个")
print(f"剩下的里面还有 {sum(not doc.page_content.strip() for doc in filtered)} 个内容为空的"
      "分页符（PageBreak），入库前也要去掉")
