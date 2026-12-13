# -*- coding: utf-8 -*-
r"""周五第 4 步：BM25 关键词检索（对应老师 20261211/test4.py）

向量检索按“意思”找，BM25 按关键词的字面匹配找：问题里的词在某一块里出现得越多、
这个词在全部块里越少见，这一块的得分就越高。
中文的词和词之间没有空格，所以要自己写一个分词函数（用 jieba 把句子切成词）交给 BM25Retriever。

这一步用 car_info.pdf：加载 -> 清洗 -> 切片 -> 建 BM25 索引 -> 检索。不需要 Milvus。
"""
import logging
import os
import re
import warnings

# jieba 0.42.1 用了一个旧接口，导入时会提示，不影响使用
warnings.filterwarnings("ignore", message="pkg_resources is deprecated as an API")

import jieba

jieba.setLogLevel(logging.WARNING)  # jieba 加载词典时会打几行提示，关掉
# langchain-community 官方已宣布停止维护，导入时会提示，不影响使用
warnings.filterwarnings("ignore", message="`langchain-community` is being sunset")

import jionlp as jio
from langchain_community.document_loaders import PyPDFLoader
from langchain_community.retrievers import BM25Retriever
from langchain_core.documents import Document
from langchain_text_splitters import RecursiveCharacterTextSplitter

BASE = os.path.dirname(os.path.abspath(__file__))
PDF_PATH = os.path.join(BASE, "data", "car_info.pdf")

TOP_K = 2  # 每次取最相关的 2 块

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


# ---------- 1. 加载并清洗 ----------
cleaned_pages = []
for page in PyPDFLoader(PDF_PATH).load():
    content = clean_pdf_text(jio.clean_text(page.page_content, remove_parentheses=False))
    cleaned_pages.append(Document(page_content=content, metadata=page.metadata))

# ---------- 2. 切片（老师这节课用的参数：500 / 70） ----------
text_splitter = RecursiveCharacterTextSplitter(
    chunk_size=500,
    chunk_overlap=70,
    separators=["\n\n", "\n", "。", "！", "？", " ", ""],
)
chunks = text_splitter.split_documents(cleaned_pages)
print(f"car_info.pdf 切成了 {len(chunks)} 块")

# ---------- 3. 分词函数 + 建 BM25 索引 ----------
def chinese_tokenizer(text: str):
    """中文分词：jieba 切完再去掉空白。BM25 拿它来处理文档和问题。"""
    return [word for word in jieba.cut(text) if word.strip()]


bm25_retriever = BM25Retriever.from_documents(chunks, preprocess_func=chinese_tokenizer)
bm25_retriever.k = TOP_K


# ---------- 4. 检索 ----------
def search(question: str, note: str = "") -> None:
    tokens = chinese_tokenizer(question)
    scores = bm25_retriever.vectorizer.get_scores(tokens)  # 每一块的 BM25 得分
    best = sorted(range(len(scores)), key=lambda i: scores[i], reverse=True)[:TOP_K]
    best = [i for i in best if scores[i] > 0]

    print(f"\n问题：{question}")
    print("  分词结果：", tokens)
    if not best:
        print("  没有找到：问题里的词在这份文档里一个都没出现")
    for rank, i in enumerate(best, 1):
        # 这一块里出现了问题中的哪些词
        matched = [word for word in dict.fromkeys(tokens) if word in bm25_retriever.vectorizer.doc_freqs[i]]
        print(f"  Top{rank}（{scores[i]:.2f} 分）：{label_of(chunks[i].page_content, question)}，命中的词：{matched}")
    if note:
        print("  ", note)


QUESTIONS = [
    ("汽车车顶行李架最大载荷是多少？", ""),
    ("轮胎气压打多少？",
     "写标准胎压的那一节只说“胎压”，“轮胎气压”四个字连在一起只出现在指示灯那一页，"
     "所以把指示灯那页排在了前面"),
    ("机油灯变红要紧吗？",
     "jieba 把“机油”切成了“机”和“油灯”，所以一个词都对不上"),
]
for question, note in QUESTIONS:
    search(question, note)

mine = input("\n再试一个问题（直接回车跳过）：").strip()
if mine:
    search(mine)
