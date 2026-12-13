# -*- coding: utf-8 -*-
r"""周五第 3 步：检索 + 接入 create_agent（对应老师 20261211/test3.py）

把 Milvus 里的知识库变成检索器（retriever），再把检索器包装成工具交给 create_agent。
流程：用户提问 -> 模型自己判断要不要查知识库 -> 调用检索工具 -> 看着检索结果回答。
这就是 RAG（检索增强生成）：答案来自知识库，而不是模型自己“背”下来的内容。

运行前：
1. 先运行 step5_milvus.py，把知识库建好
2. Ollama 已经启动，里面有对话模型 qwen3.5:4b
"""
import asyncio
import logging
import time

from langchain.agents import create_agent
from langchain_core.tools.retriever import create_retriever_tool
from langchain_milvus import Milvus
from langchain_ollama import ChatOllama, OllamaEmbeddings
from pymilvus import MilvusClient

MILVUS_URI = "http://localhost:19530"
COLLECTION = "travel_knowledge_base"
OLLAMA_URL = "http://localhost:11434"
CHAT_MODEL = "qwen3.5:4b"
EMBED_MODEL = "qwen3-embedding:0.6b"

logging.getLogger("pymilvus.milvus_client.async_milvus_client").setLevel(logging.WARNING)

# ---------- 模型：本地 Ollama ----------
# reasoning=False：关掉 qwen3.5 的思考模式，直接回答，速度快很多
# keep_alive="1m"：回答完 1 分钟就卸载。这个模型占 7 GB 左右内存，一直留着容易把系统内存占满
# num_ctx=4096：RAG 要同时跑对话模型和词嵌入模型，占内存。检索回来的 2 块加起来不到
# 1500 个 token，4096 够用，比 8192 省内存
MODEL = ChatOllama(
    model=CHAT_MODEL,
    base_url=OLLAMA_URL,
    reasoning=False,
    num_ctx=4096,
    keep_alive="1m",
)
embeddings = OllamaEmbeddings(model=EMBED_MODEL, base_url=OLLAMA_URL)


# ---------- 启动检查：出问题时直接说明原因，不用去看报错堆栈 ----------
def check_env() -> None:
    import ollama

    try:
        names = [model.model for model in ollama.Client(host=OLLAMA_URL).list().models]
    except Exception:
        raise SystemExit("连不上 Ollama：请先打开 Ollama（开始菜单里搜 Ollama），等右下角出现羊驼图标再运行")
    if CHAT_MODEL not in names:
        raise SystemExit(f"Ollama 里没有对话模型 {CHAT_MODEL}，请在 PowerShell 里运行：ollama pull {CHAT_MODEL}")

    client = MilvusClient(uri=MILVUS_URI)
    try:
        ready = client.has_collection(COLLECTION) and client.get_collection_stats(COLLECTION)["row_count"] > 0
    except Exception:
        raise SystemExit("连不上 Milvus：请先双击 E:/GLM/luj/aitop_23535/milvus/start_milvus.bat")
    finally:
        client.close()
    if not ready:
        raise SystemExit("知识库还是空的：请先运行 step5_milvus.py")


# ---------- 检索器：连上 step5 建好的知识库 ----------
vector = Milvus(
    embedding_function=embeddings,
    connection_args={"uri": MILVUS_URI},
    collection_name=COLLECTION,
    # 和建库时（step5）保持一致，不然读不回页码这些信息
    enable_dynamic_field=True,
)
retriever = vector.as_retriever(search_kwargs={"k": 2})  # 每次取最相关的 2 块

# ---------- 把检索器包装成工具 ----------
# 工具的名字和说明是给模型看的，模型根据说明决定什么时候调用
retriever_tool = create_retriever_tool(
    retriever,
    name="travel_knowledge_base",
    description="当你搜索旅游相关的知识的时候你就可以调用该工具查询旅游知识库",
    # 除了给模型看的文字，把检索到的 Document 原样也带回来，打印时能标出来源页码
    response_format="content_and_artifact",
)

SYSTEM_PROMPT = (
    "你是峨眉山景区的讲解员。回答问题前先用工具检索知识库，"
    "只能根据检索到的内容回答；检索不到就如实说知识库里没有，不要编造。"
    "数字、日期、等级这类事实要照原文写，不要改写，也不要补充原文没有的内容。回答要简短。"
)

agent = create_agent(model=MODEL, tools=[retriever_tool], system_prompt=SYSTEM_PROMPT)


def print_result(result: dict) -> None:
    for message in result["messages"]:
        msg_type = getattr(message, "type", "")
        if msg_type == "human":
            print(f"\n[用户] {message.content}")
        elif msg_type == "ai":
            calls = getattr(message, "tool_calls", None)
            if calls:
                for call in calls:
                    print(f"[AI 调工具] {call['name']}({call['args']})")
            elif message.content:
                print(f"\n[回答] {message.content}")
        elif msg_type == "tool":
            docs = getattr(message, "artifact", None) or []
            print(f"[工具返回] 检索到 {len(docs)} 块：")
            for i, doc in enumerate(docs, 1):
                print(f"  {i}. 第 {doc.metadata.get('page_number')} 页："
                      f"{doc.page_content[:36].replace(chr(10), ' ')} ...")
            if not docs:
                print("  ", message.content[:200])


if __name__ == "__main__":
    check_env()
    question = input("请输入问题（直接回车用示例）：").strip()
    if not question:
        question = "峨眉山有哪些景点？"

    start = time.time()
    try:
        result = agent.invoke({"messages": [("user", question)]})
    except Exception as exc:
        # Ollama 加载模型时申请不到内存，会报 CUDA_Host buffer 或 mem_buffer 的错
        if "buffer" in str(exc):
            raise SystemExit(
                "内存不够，Ollama 加载模型失败。\n"
                "第 6 步要同时加载对话模型和词嵌入模型，占内存比较多。可以这样做：\n"
                "1. 关掉一些占内存的程序（浏览器标签页、其他大模型软件等），再重新运行\n"
                "2. 双击 E:/GLM/luj/aitop_23535/milvus/free_wsl_cache.bat，清掉 Docker 虚拟机占着的缓存"
            )
        raise
    print_result(result)
    print(f"\n（用时 {time.time() - start:.1f} 秒）")

    asyncio.run(vector._async_milvus_client.close())  # 关闭连接
