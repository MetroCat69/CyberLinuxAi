from dataclasses import dataclass, field


@dataclass
class ElasticsearchConfig:
    host: str = "localhost"
    port: int = 9200
    index_name: str = "syslog"
    max_result_size: int = 25
    default_sort: str = (
        "-timestamp"  # fuck es clients default sort for rows (none agrigate values)
    )


@dataclass
class SyslogElasticsearchConfig(ElasticsearchConfig):
    pass


@dataclass
class LLMConfig:
    model_name: str
    temperature: float


@dataclass
class AgentConfig:
    max_tool_calls: int = 10
    max_results_per_tool: int = 25
    n_sample_logs: int = 15
    include_context_logs: bool = True
    investigator_llm: LLMConfig = field(
        default_factory=lambda: LLMConfig(
            model_name="gpt-4.1-nano-2025-04-14", temperature=0.1
        )
    )
    final_analysis_llm: LLMConfig = field(
        default_factory=lambda: LLMConfig(
            model_name="gpt-4.1-nano-2025-04-14", temperature=0.1
        )
    )


SYSLOG_MAPPING = {
    "mappings": {
        "properties": {
            "timestamp": {"type": "date"},
            "hostname": {"type": "keyword"},
            "uptime": {"type": "text"},
            "process_name": {"type": "keyword"},
            "process_id": {"type": "integer"},
            "log_content": {"type": "keyword"},  # ELSE CANT RUN REGEX (TEXT)
            "source_file": {"type": "keyword"},
        }
    }
}


class SyslogPatterns:
    STANDARD_SYSLOG = r"(?P<timestamp>\w+\s+\d+ [\d:]+)\s+(?P<hostname>\S+)\s+(?P<process_name>\S+?)(?:\[(?P<process_id>\d+)\])?\:(?:\s+\[\s+(?P<uptime>\d+\.\d+)\])?\s+(?P<log_content>.+)"
    KERNEL_LOG = r"(?P<timestamp>\w+\s+\d+ [\d:]+)\s+(?P<hostname>\S+)\s+kernel:\s*\[(?P<uptime>\d+\.\d+)\]\s*(?P<process_name>\w+):\s*(?P<log_content>.+)"
    ISO_TIMESTAMP = r"(?P<timestamp>\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?)(?:[+-]\d{2}:\d{2})?\s+(?P<hostname>\S+)\s+(?P<process_name>\S+?)(?:\[(?P<process_id>\d+)\])?\:(?:\s+\[\s+(?P<uptime>\d+\.\d+)\])?\s+(?P<log_content>.+)"
    ALL_PATTERNS = [STANDARD_SYSLOG, KERNEL_LOG, ISO_TIMESTAMP]
