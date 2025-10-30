"""
LightRAG 查询 Demo - 使用已有的 rag_storage 数据
从 data/rag_storage 目录读取已有的知识图谱数据进行查询
"""
import asyncio
import os
import inspect
import logging
import logging.config
from lightrag import LightRAG, QueryParam
from lightrag.llm.ollama import ollama_model_complete, ollama_embed
from lightrag.llm.openai import openai_complete_if_cache
from lightrag.utils import EmbeddingFunc, logger, set_verbose_debug
from lightrag.kg.shared_storage import initialize_pipeline_status

from dotenv import load_dotenv

load_dotenv(dotenv_path=".env", override=False)

# 使用已有的数据目录
WORKING_DIR = "./rag_storage"


def configure_logging():
    """Configure logging for the application"""

    # Reset any existing handlers to ensure clean configuration
    for logger_name in ["uvicorn", "uvicorn.access", "uvicorn.error", "lightrag"]:
        logger_instance = logging.getLogger(logger_name)
        logger_instance.handlers = []
        logger_instance.filters = []

    # Get log directory path from environment variable or use current directory
    log_dir = os.getenv("LOG_DIR", os.getcwd())
    log_file_path = os.path.abspath(os.path.join(log_dir, "rag_query_demo.log"))

    print(f"\nLightRAG RAG查询Demo log文件: {log_file_path}\n")
    os.makedirs(os.path.dirname(log_file_path), exist_ok=True)

    # Get log file max size and backup count from environment variables
    log_max_bytes = int(os.getenv("LOG_MAX_BYTES", 10485760))  # Default 10MB
    log_backup_count = int(os.getenv("LOG_BACKUP_COUNT", 5))  # Default 5 backups

    logging.config.dictConfig(
        {
            "version": 1,
            "disable_existing_loggers": False,
            "formatters": {
                "default": {
                    "format": "%(levelname)s: %(message)s",
                },
                "detailed": {
                    "format": "%(asctime)s - %(name)s - %(levelname)s - %(message)s",
                },
            },
            "handlers": {
                "console": {
                    "formatter": "default",
                    "class": "logging.StreamHandler",
                    "stream": "ext://sys.stderr",
                },
                "file": {
                    "formatter": "detailed",
                    "class": "logging.handlers.RotatingFileHandler",
                    "filename": log_file_path,
                    "maxBytes": log_max_bytes,
                    "backupCount": log_backup_count,
                    "encoding": "utf-8",
                },
            },
            "loggers": {
                "lightrag": {
                    "handlers": ["console", "file"],
                    "level": "INFO",
                    "propagate": False,
                },
            },
        }
    )

    # Set the logger level to INFO
    logger.setLevel(logging.INFO)
    # Enable verbose debug if needed
    set_verbose_debug(os.getenv("VERBOSE_DEBUG", "false").lower() == "true")


def check_data_files():
    """检查数据文件是否存在"""
    if not os.path.exists(WORKING_DIR):
        print(f"错误: 数据目录 {WORKING_DIR} 不存在")
        return False

    required_files = [
        "graph_chunk_entity_relation.graphml",
        "kv_store_doc_status.json",
        "kv_store_text_chunks.json",
        "vdb_chunks.json",
        "vdb_entities.json",
        "vdb_relationships.json",
    ]

    missing_files = []
    existing_files = []

    for file in required_files:
        file_path = os.path.join(WORKING_DIR, file)
        if os.path.exists(file_path):
            existing_files.append(file)
        else:
            missing_files.append(file)

    print(f"数据目录: {WORKING_DIR}")
    print(f"存在的文件: {len(existing_files)} 个")
    for file in existing_files:
        print(f"  ✓ {file}")

    if missing_files:
        print(f"缺失的文件: {len(missing_files)} 个")
        for file in missing_files:
            print(f"  ✗ {file}")
    else:
        print("所有必要文件都存在!")

    return len(existing_files) > 0

async def llm_model_func(
    prompt, system_prompt=None, history_messages=[], keyword_extraction=False, **kwargs
) -> str:
    return await openai_complete_if_cache(
        os.getenv("LLM_MODEL", "deepseek-chat"),
        prompt,
        system_prompt=system_prompt,
        history_messages=history_messages,
        api_key=os.getenv("LLM_BINDING_API_KEY") or os.getenv("OPENAI_API_KEY"),
        base_url=os.getenv("LLM_BINDING_HOST", "https://api.deepseek.com"),
        **kwargs,
    )


async def initialize_rag():
    """从已有数据初始化 LightRAG"""
    rag = LightRAG(
        working_dir=WORKING_DIR,
        llm_model_func=llm_model_func,
        embedding_func=EmbeddingFunc(
            embedding_dim=int(os.getenv("EMBEDDING_DIM", "1024")),
            max_token_size=int(os.getenv("MAX_EMBED_TOKENS", "8192")),
            func=lambda texts: ollama_embed(
                texts,
                embed_model=os.getenv("EMBEDDING_MODEL", "bge-m3:latest"),
                host=os.getenv("EMBEDDING_BINDING_HOST", "http://localhost:11434"),
            ),
        ),
    )

    await rag.initialize_storages()
    await initialize_pipeline_status()

    return rag


async def print_stream(stream):
    """打印流式输出"""
    async for chunk in stream:
        print(chunk, end="", flush=True)


async def print_data_stats():
    """打印数据统计信息"""
    print("\n" + "="*60)
    print("数据统计信息")
    print("="*60)

    import json

    # 检查文档状态
    doc_status_path = os.path.join(WORKING_DIR, "kv_store_doc_status.json")
    if os.path.exists(doc_status_path):
        try:
            with open(doc_status_path, 'r', encoding='utf-8') as f:
                doc_status = json.load(f)

            print(f"文档数量: {len(doc_status)}")
            for doc_id, info in doc_status.items():
                file_path = info.get('file_path', 'Unknown')
                status = info.get('status', 'Unknown')
                print(f"  - {file_path}: {status}")
                if status == 'failed':
                    print(f"错误: {info.get('error_msg', 'Unknown error')}")
        except Exception as e:
            print(f"读取文档状态失败: {e}")

    # 检查文本块数量
    chunks_path = os.path.join(WORKING_DIR, "kv_store_text_chunks.json")
    if os.path.exists(chunks_path):
        try:
            with open(chunks_path, 'r', encoding='utf-8') as f:
                chunks = json.load(f)
            print(f"文本块数量: {len(chunks)}")
        except Exception as e:
            print(f"读取文本块失败: {e}")

    # 检查向量数据
    vdb_chunks_path = os.path.join(WORKING_DIR, "vdb_chunks.json")
    if os.path.exists(vdb_chunks_path):
        try:
            with open(vdb_chunks_path, 'r', encoding='utf-8') as f:
                vdb_chunks = json.load(f)
            print(f"向量数据 (chunks): {len(vdb_chunks)}")
        except Exception as e:
            print(f"读取向量数据失败: {e}")


async def main():
    """主函数"""
    try:
        # 检查数据文件
        if not check_data_files():
            print("数据文件检查失败，Demo无法继续运行")
            return

        # 打印数据统计
        await print_data_stats()

        # 初始化 RAG 实例
        print(f"\n正在初始化 LightRAG...")
        rag = await initialize_rag()

        # 测试嵌入函数
        test_text = ["测试文本嵌入功能"]
        try:
            embedding = await rag.embedding_func(test_text)
            embedding_dim = embedding.shape[1]
            print("\n=======================")
            print("测试嵌入函数")
            print("========================")
            print(f"测试文本: {test_text}")
            print(f"检测到嵌入维度: {embedding_dim}\n\n")
        except Exception as e:
            print(f"嵌入函数测试失败: {e}")

        # 示例查询
        queries = [
            "数控机床常见的故障有哪些？",
            "FANUC系统的维修方法是什么？",
            "华中数控系统的故障诊断流程",
            "如何处理数控系统的电源故障？"
        ]

        for query in queries:
            print("\n" + "="*60)
            print(f"查询问题: {query}")
            print("="*60)

            # Naive 模式查询
            print("\n--- 查询模式: NAIVE ---")
            try:
                resp = await rag.aquery(
                    query,
                    param=QueryParam(mode="naive", stream=True),
                )
                if inspect.isasyncgen(resp):
                    await print_stream(resp)
                else:
                    print(resp)
            except Exception as e:
                print(f"Naive 查询失败: {e}")

            # Local 模式查询
            print("\n--- 查询模式: LOCAL ---")
            try:
                resp = await rag.aquery(
                    query,
                    param=QueryParam(mode="local", stream=True),
                )
                if inspect.isasyncgen(resp):
                    await print_stream(resp)
                else:
                    print(resp)
            except Exception as e:
                print(f"Local 查询失败: {e}")

            # Global 模式查询
            print("\n--- 查询模式: GLOBAL ---")
            try:
                resp = await rag.aquery(
                    query,
                    param=QueryParam(mode="global", stream=True),
                )
                if inspect.isasyncgen(resp):
                    await print_stream(resp)
                else:
                    print(resp)
            except Exception as e:
                print(f"Global 查询失败: {e}")

            # Hybrid 模式查询
            print("\n--- 查询模式: HYBRID ---")
            try:
                resp = await rag.aquery(
                    query,
                    param=QueryParam(mode="hybrid", stream=True),
                )
                if inspect.isasyncgen(resp):
                    await print_stream(resp)
                else:
                    print(resp)
            except Exception as e:
                print(f"Hybrid 查询失败: {e}")

    except Exception as e:
        print(f"运行出错: {e}")
        import traceback
        traceback.print_exc()
    finally:
        if 'rag' in locals():
            await rag.llm_response_cache.index_done_callback()
            await rag.finalize_storages()


if __name__ == "__main__":
    # Configure logging before running the main function
    configure_logging()
    asyncio.run(main())
    print("\nDemo运行完成!")