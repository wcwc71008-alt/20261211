# -*- coding: utf-8 -*-
"""周四第 3 步：切片（对应老师课件 RAG2.ipynb 第 22~23 格）

整篇文档太长，不能整个拿去向量化，检索时也不好定位，所以要切成一小块一小块（chunk）。
RecursiveCharacterTextSplitter 按 separators 里的顺序找切点：先找空行，再找换行，再找句号，
都找不到才按字数硬切；切完再把小块合并到 chunk_size 以内。

这一步接着第 2 步，用清洗后的 car_info.pdf 来切，再对比几组参数的效果。
"""
import os
import re
import warnings

warnings.filterwarnings("ignore", message="`langchain-community` is being sunset")

import jionlp as jio
from langchain_community.document_loaders import PyPDFLoader
from langchain_core.documents import Document
from langchain_text_splitters import RecursiveCharacterTextSplitter

BASE = os.path.dirname(os.path.abspath(__file__))
PDF_PATH = os.path.join(BASE, "data", "car_info.pdf")

SECTION_HEADERS = "提示信息|警告！|注意！|说明！|帮助信息|图标和插图说明"
SECTION_TITLES = r"第[一二三四五六七八九十]+章|\d+\.\d+"


def clean_pdf_text(text: str) -> str:
    """清洗 PDF 提取文本中的排版折行（第 2 步调整后的版本）。"""
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    # 小标题后面补一个空行，免得下面的合并规则把小标题和正文粘在一起
    text = re.sub(rf"(?m)^((?:{SECTION_TITLES})[^\n]*)\n", r"\1\n\n", text)
    # 合并汉字之间的排版折行（如 造\n成、版\n本）
    text = re.sub(r"(?<=[\u4e00-\u9fff])\n(?=[\u4e00-\u9fff])", "", text)
    # 行尾是数字或字母、下一行是汉字（如“行驶 50\n公里”）：合并后补一个空格
    text = re.sub(r"(?<=[0-9a-zA-Z])\n(?=[\u4e00-\u9fff])", " ", text)
    # 合并标点后的折行（如 部位，\n其他）。老师原来的写法把 。！？ 也算在内，
    # 这份 PDF 里句号换行就是新的一段，所以去掉了
    text = re.sub(r"(?<=[，；：、）」』])\n(?=[\u4e00-\u9fff])", "", text)
    # 在常见标题词后恢复换行，避免「提示信息警告！」粘在一起
    text = re.sub(rf"({SECTION_HEADERS})(?=[\u4e00-\u9fff])", r"\1\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def tail_overlap(first: str, second: str) -> int:
    """前一块的结尾和后一块的开头重复了多少个字。"""
    for n in range(min(len(first), len(second)), 0, -1):
        if first.endswith(second[:n]):
            return n
    return 0


# ---------- 1. 加载并清洗（第 1、2 步的内容） ----------
pdf_pages = PyPDFLoader(PDF_PATH).load()
cleaned_documents = []
for doc in pdf_pages:
    content = clean_pdf_text(jio.clean_text(doc.page_content, remove_parentheses=False))
    cleaned_documents.append(Document(page_content=content, metadata=doc.metadata))

# ---------- 2. 按老师课件的参数切片 ----------
text_splitter = RecursiveCharacterTextSplitter(
    # 切点从粗到细：空行、换行、句末标点、空格，最后是任意位置
    separators=["\n\n", "\n", r"(?<=[。！？])", " ", ""],
    # 分隔符按正则表达式来理解。不写这一项的话默认是 False，上面那句正则就不生效
    is_separator_regex=True,
    # 每块最多多少字。老师建议 500~700，按文档内容来调
    chunk_size=500,
    # 相邻两块重复多少字，一般是 chunk_size 的 10%~15%，免得一句话正好被切断
    chunk_overlap=75,
    # 按字数算长度（中文一个字算 1）
    length_function=len,
)
chunks = text_splitter.split_documents(cleaned_documents)

print("【按老师课件的参数切片：chunk_size=500，chunk_overlap=75】")
print(f"{len(cleaned_documents)} 页文字切成了 {len(chunks)} 块，每一块还是一个 Document：{type(chunks[0]).__name__}")
for i, chunk in enumerate(chunks, 1):
    print(f"  块{i} | 第 {chunk.metadata['page'] + 1} 页 | {len(chunk.page_content):>3} 字"
          f" | {chunk.page_content[:20].replace(chr(10), ' ')} ...")

# ---------- 3. 对比不同的 chunk_size ----------
print("\n【chunk_size 越小，块越多、越碎】")
print("  chunk_size  chunk_overlap   块数   最短   最长")
for size, overlap in [(500, 75), (200, 30), (100, 15)]:
    splitter = RecursiveCharacterTextSplitter(
        separators=["\n\n", "\n", r"(?<=[。！？])", " ", ""],
        is_separator_regex=True,
        chunk_size=size,
        chunk_overlap=overlap,
        length_function=len,
    )
    parts = splitter.split_documents(cleaned_documents)
    lengths = [len(part.page_content) for part in parts]
    print(f"  {size:>10}  {overlap:>13}  {len(parts):>4}  {min(lengths):>4}  {max(lengths):>4}")

    # 找一对首尾有重叠的相邻块，看看重复的是哪几个字
    for first, second in zip(parts, parts[1:]):
        n = tail_overlap(first.page_content, second.page_content)
        if n >= 5:
            print(f"      其中相邻两块重复了 {n} 个字：“{second.page_content[:n]}”")
            break

# ---------- 4. 对比“句号”这一级切点的三种写法 ----------
# 老师课件的参数下这份 PDF 一页就是一块，看不出区别，所以拿最长的一段、把 chunk_size 调小来试
longest = max(
    (line for doc in cleaned_documents for line in doc.page_content.splitlines()),
    key=len,
)
print(f"\n【“句号”这一级切点的三种写法】用最长的一段（{len(longest)} 字），chunk_size=60，不重叠")
COMPARE = [
    ("老师课件：正则，但句号后面多了一个空格", ["\n\n", "\n", r"(?<=\。！？ )", " ", ""], {}),
    ("老师代码：直接写句号、感叹号、问号", ["\n\n", "\n", "。", "！", "？", " ", ""], {}),
    ("改成：正则，再加 is_separator_regex=True", ["\n\n", "\n", r"(?<=[。！？])", " ", ""],
     {"is_separator_regex": True}),
]
for title, separators, extra in COMPARE:
    splitter = RecursiveCharacterTextSplitter(
        separators=separators,
        chunk_size=60,
        chunk_overlap=0,
        length_function=len,
        **extra,
    )
    print(f"\n{title}")
    for i, part in enumerate(splitter.split_text(longest), 1):
        print(f"  块{i}（{len(part)} 字）：{part}")
