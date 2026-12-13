# -*- coding: utf-8 -*-
"""周四第 2 步：数据清洗（对应老师 20261210/test2.py）

从 PDF 里抽出来的文字带着排版时的折行，一句话会被拆成好几行；
电话、网址、邮箱这类内容也不适合进知识库。这一步用两种办法清洗：
1. jionlp：现成的清洗库，去掉电话、网址、邮箱、多余空格等
2. clean_pdf_text：用正则把 PDF 的排版折行合并回去

不同的文档脏的东西不一样，清洗规则没有统一模板，要先看原始文字再决定怎么洗。
"""
import os
import re
import warnings

warnings.filterwarnings("ignore", message="`langchain-community` is being sunset")

import jionlp as jio
from langchain_community.document_loaders import PyPDFLoader
from langchain_core.documents import Document

BASE = os.path.dirname(os.path.abspath(__file__))
PDF_PATH = os.path.join(BASE, "data", "car_info.pdf")

pdf_pages = PyPDFLoader(PDF_PATH).load()

# ---------- 1. 先看原始文字长什么样 ----------
print("【清洗前】第 2 页的原始文字（前 7 行）：")
for line in pdf_pages[1].page_content.splitlines()[:7]:
    print("  ", line)

# ---------- 2. jionlp：现成的清洗库 ----------
print("\n【jionlp 的清洗函数】")
DEMOS = [
    ("jio.remove_phone_number：只删电话", jio.remove_phone_number,
     "请拨打电话13800138000，或400-123-4567"),
    ("jio.remove_url：只删网址", jio.remove_url,
     "更多使用技巧和地图更新，请访问 https://www.example.com/car/manual 查看视频教程。"),
    ("jio.remove_email：只删邮箱", jio.remove_email,
     "客服邮箱：support@example.com。"),
    ("jio.clean_text：一键清洗，上面几种一起做", jio.clean_text,
     "客服电话：400-123-4567。客服邮箱：support@example.com。"),
    ("jio.split_sentence：中文分句", jio.split_sentence,
     "金顶是峨眉山的象征，海拔 3079 米。天气晴朗时，站在金顶可以远眺贡嘎雪山。"),
]
for title, func, text in DEMOS:
    print(f"\n{title}")
    print("  清洗前：", text)
    print("  清洗后：", func(text))

print("\njio.clean_text 默认会把括号连同括号里的内容一起删掉：")
text = "旺季（1 月 16 日至 12 月 14 日）门票 160 元，淡季门票 110 元。"
print("  默认写法：", jio.clean_text(text))
print("  加上 remove_parentheses=False：", jio.clean_text(text, remove_parentheses=False))

# ---------- 3. 老师原版的 clean_pdf_text ----------
SECTION_HEADERS = "提示信息|警告！|注意！|说明！|帮助信息|图标和插图说明"


def teacher_clean_pdf_text(text: str) -> str:
    """老师 20261210/test2.py 里的函数，原样搬过来。"""
    _SECTION_HEADERS = "提示信息|警告！|注意！|说明！|帮助信息|图标和插图说明"
    text = text.replace("\r\n", "\n").replace("\r", "\n")

    # 合并汉字之间的排版折行（如 造\n成、版\n本）
    text = re.sub(r"(?<=[\u4e00-\u9fff])\n(?=[\u4e00-\u9fff])", "", text)

    # 合并标点后的折行（如 部位，\n其他）
    text = re.sub(r"(?<=[，。；：！？、）」』])\n(?=[\u4e00-\u9fff])", "", text)

    # 在常见标题词后恢复换行，避免「提示信息警告！」粘在一起
    text = re.sub(rf"({_SECTION_HEADERS})(?=[\u4e00-\u9fff])", r"\1\n", text)

    # 多个空行压成段落分隔
    text = re.sub(r"\n{3,}", "\n\n", text)

    return text.strip()


print("\n【老师原版 clean_pdf_text 清洗第 2 页】（前 4 行）：")
for line in teacher_clean_pdf_text(jio.clean_text(pdf_pages[1].page_content)).splitlines()[:4]:
    print("  ", line)
print("  → 小标题和正文粘在一起了：老师的规则默认段落之间有空行，这份 PDF 里只有一个换行")

# ---------- 4. 按这份 PDF 调整后的 clean_pdf_text ----------
# “第X章”“1.1”这种小标题，匹配它们用
SECTION_TITLES = r"第[一二三四五六七八九十]+章|\d+\.\d+"


def clean_pdf_text(text: str) -> str:
    """清洗 PDF 提取文本中的排版折行，保留段落/标题结构。"""
    text = text.replace("\r\n", "\n").replace("\r", "\n")

    # 小标题后面补一个空行，免得下面的合并规则把小标题和正文粘在一起
    text = re.sub(rf"(?m)^((?:{SECTION_TITLES})[^\n]*)\n", r"\1\n\n", text)

    # 合并汉字之间的排版折行（如 造\n成、版\n本）
    text = re.sub(r"(?<=[\u4e00-\u9fff])\n(?=[\u4e00-\u9fff])", "", text)

    # 行尾是数字或字母、下一行是汉字（如“行驶 50\n公里”）：合并后补一个空格
    text = re.sub(r"(?<=[0-9a-zA-Z])\n(?=[\u4e00-\u9fff])", " ", text)

    # 合并标点后的折行（如 部位，\n其他）
    # 老师原来的写法是 (?<=[，。；：！？、）」』])，句号后面的换行也合并；
    # 这份 PDF 里句号换行就是新的一段，合并会把两段粘成一段，所以去掉 。！？
    text = re.sub(r"(?<=[，；：、）」』])\n(?=[\u4e00-\u9fff])", "", text)

    # 在常见标题词后恢复换行，避免「提示信息警告！」粘在一起
    text = re.sub(rf"({SECTION_HEADERS})(?=[\u4e00-\u9fff])", r"\1\n", text)

    # 多个空行压成段落分隔
    text = re.sub(r"\n{3,}", "\n\n", text)

    return text.strip()


# ---------- 5. 逐页清洗，再重新包装成 Document ----------
# 括号里有“冷车”“旺季日期”这类有用的信息，所以关掉 remove_parentheses
cleaned_documents = []
for doc in pdf_pages:
    cleaned_content = clean_pdf_text(jio.clean_text(doc.page_content, remove_parentheses=False))
    cleaned_documents.append(Document(page_content=cleaned_content, metadata=doc.metadata))

print("\n【调整后逐页清洗】")
before = sum(len(doc.page_content) for doc in pdf_pages)
after = sum(len(doc.page_content) for doc in cleaned_documents)
print(f"{len(cleaned_documents)} 页，总字数 {before} -> {after}")
print("\n第 2 页：")
print(cleaned_documents[1].page_content)
print("\n第 5 页（原来有客服电话、网址、邮箱）：")
print(cleaned_documents[4].page_content)
