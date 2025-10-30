import os
import asyncio
import inspect
import logging
import logging.config
from openai import OpenAI
from ragas import Dataset, experiment
from ragas.llms import instructor_llm_factory
from ragas.metrics import DiscreteMetric
from lightrag import LightRAG, QueryParam
from lightrag.llm.openai import openai_complete_if_cache
from lightrag.llm.ollama import ollama_embed
from lightrag.utils import EmbeddingFunc, logger, set_verbose_debug
from lightrag.kg.shared_storage import initialize_pipeline_status
from dotenv import load_dotenv

load_dotenv(dotenv_path=".env", override=False)

WORKING_DIR = "./rag_storage"

openai_client = OpenAI(api_key=os.getenv("LLM_BINDING_API_KEY", "https://api.deepseek.com"),base_url=os.getenv("LLM_BINDING_HOST", "https://api.deepseek.com"))
llm = instructor_llm_factory("openai", model="qwen3-next", client=openai_client)


def configure_logging():
    """Configure logging for the application"""

    # Reset any existing handlers to ensure clean configuration
    for logger_name in ["uvicorn", "uvicorn.access", "uvicorn.error", "lightrag"]:
        logger_instance = logging.getLogger(logger_name)
        logger_instance.handlers = []
        logger_instance.filters = []

    # Get log directory path from environment variable or use current directory
    log_dir = os.getenv("LOG_DIR", os.getcwd())
    log_file_path = os.path.abspath(
        os.path.join(log_dir, "lightrag_ragas_demo.log")
    )

    print(f"\nLightRAG RAGAS demo log file: {log_file_path}\n")
    os.makedirs(os.path.dirname(log_dir), exist_ok=True)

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


if not os.path.exists(WORKING_DIR):
    os.mkdir(WORKING_DIR)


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


async def print_stream(stream):
    async for chunk in stream:
        if chunk:
            print(chunk, end="", flush=True)


async def initialize_rag():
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


def load_dataset():
    dataset = Dataset(
        name="test_dataset",
        backend="local/csv",
        root_dir=".",
    )

    data_samples = [
        {
            "question": "机床开机后，系统始终处于“急停”或“未准备好”状态且无法通过复位键解除。如何从硬件急停回路的完整性、PLC复位逻辑的满足性以及各驱动单元的“准备好”信号三个层面，构建一个完整的故障排查流程？",
            "grading_notes": "- 硬件急停回路：首先确认所有物理急停按钮均已复位。- 使用万用表，按照电气原理图逐点检查由急停按钮、行程限位开关、门锁开关等常闭触点串联组成的硬件安全回路是否导通。- PLC复位逻辑：进入PLC状态监控界面，检查程序中设定的所有允许系统复位的逻辑条件是否满足。重点监控伺服/主轴驱动器“准备好”、液压气压正常、各运动部件在原位等关键输入信号的状态。- * 驱动单元“准备好”信号：观察所有伺服和主轴驱动器本身有无报警代码显示。任何驱动器的内部故障（如过压、过流）或未接收到来自CNC的“使能”信号，都会导致其“准备好”（Ready）信号无法输出，从而使整个系统无法复位。"
        },
        {
            "question": "当数控机床出现运动异常（如振动、爬行）时，如何有效地区分故障源于机械传动系统还是电气伺服系统？请提供至少三种基于“解耦”思想的诊断策略。",
            "grading_notes": "- 脱开负载法：断开伺服电机与滚珠丝杠的联轴器，让电机空载运行。若异常现象消失，则故障在机械传动系统（如润滑不良、导轨过紧、轴承损坏）；若电机空载时仍振动，则故障在电气伺服部分（电机本身、编码器或驱动器）。- 信号监测法：在系统诊断界面监测故障轴的负载电流。若空载或轻载时电流就异常高或剧烈波动，表明机械阻力大。同时用示波器观察编码器速度反馈信号，若信号本身不稳定或有干扰，则是电气问题。- 部件交换法：对于多轴机床，将故障轴与正常轴的伺服驱动器、电机或电缆进行交换。如果故障随部件转移，则说明该电气部件损坏；如果故障仍在原坐标轴上，则可确定是机械问题。"
        },
        {
            "question": "一台加工中心的Z轴（垂直轴）在打开急停开关后出现自动下滑现象。请分析此故障与伺服电机抱闸、机械平衡装置及PLC控制时序之间的关联，并提出具体的排查与解决步骤。",
            "grading_notes": "- 故障关联分析：此故障是由于在伺服电机建立足够的保持力矩之前，电磁抱闸就被过早释放，导致滑台在重力作用下下滑。它与机械平衡装置失效（导致电机负载增大）和PLC控制时序不当（抱闸释放过早）直接相关。\n* 排查与解决步骤：\n   1. 机械平衡检查：首先检查配重平衡装置（如液压缸、氮气弹簧或配重块）是否工作正常、压力是否足够。\n   2. 抱闸机构检查：确认伺服电机的电磁抱闸本身机械部分没有损坏，且供电正常。\n   3. PLC时序调整：检查并修改PLC程序。确保在发出伺服使能信号后，增加一个适当的延时（例如几百毫秒），待伺服电机建立起足够的保持力矩后，再发出松开抱闸的指令。"
        }
    ]

    for sample in data_samples:
        row = {"question": sample["question"], "grading_notes": sample["grading_notes"]}
        dataset.append(row)

    # make sure to save it
    dataset.save()
    return dataset


my_metric = DiscreteMetric(
    name="correctness",
    prompt="Check if the response contains points mentioned from the grading notes and return 'pass' or 'fail'.\nResponse: {response} Grading Notes: {grading_notes}",
    allowed_values=["pass", "fail"],
)


@experiment()
async def run_experiment(row,mode = "naive",rag_instance=None):
    # 传入rag_instance后在复数次查询会出现bug
    query_modes = ["naive", "local", "global", "hybrid"]
    if mode not in query_modes:
        raise ValueError("query_mode must be one of {}".format(query_modes))
    if rag_instance is None:
        rag_instance = await initialize_rag()

    # Use LightRAG query with different modes for comprehensive evaluation

    responses = {}


    try:
        resp = await rag_instance.aquery(
            row["question"],
            param=QueryParam(mode=mode, stream=False,enable_rerank=False),
        )
        if inspect.isasyncgen(resp):
            # Handle streaming response
            response_text = ""
            async for chunk in resp:
                if chunk:
                    response_text += chunk
            responses[mode] = response_text
        else:
            responses[mode] = resp
    except Exception as e:
        print(f"Error in {mode} mode: {e}")
        responses[mode] = f"Error in {mode} mode: {str(e)}"

    # Combine responses or use the best one (you can customize this logic)
    combined_response = responses.get(mode)

    score = my_metric.score(
        llm=llm,
        response=combined_response,
        grading_notes=row["grading_notes"],
    )

    experiment_view = {
        **row,
        "response": combined_response,
        "score": score.value,
        "responses_by_mode": responses,
        "log_file": "lightrag_ragas_demo.log",
    }
    return experiment_view


async def main():
    try:
        # Configure logging
        configure_logging()

        # Initialize RAG instance

        rag = await initialize_rag()
        dataset = load_dataset()
        print("dataset loaded successfully", dataset)

        # Run experiments with LightRAG instance
        experiment_results = await run_experiment.arun(dataset)
        print("Experiment completed successfully!")
        print("Experiment results:", experiment_results)
        print(type(experiment_results))
    except Exception as e:
        print(f"An error occurred: {e}")
    finally:
        if 'rag' in locals():
            await rag.finalize_storages()


if __name__ == "__main__":
    asyncio.run(main())
    print("\nDone!")