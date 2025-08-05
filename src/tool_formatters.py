from typing import List, Dict
from models import Row, CountResult, SyslogDslSearchResult


def final_format_tool_results(formatted_results: List[str]):
    return "results: \n\n\n\n" + "\n".join(formatted_results)


def format_search_results(results: List[Row]) -> str:
    if not results or len(results) == 0:
        return "No syslog entries found."

    formatted_results = []

    for i, row in enumerate(results, 1):
        entry = f"{i}. [{row.timestamp}] {row.hostname} {row.process_name}"
        if row.process_id:
            entry += f"[{row.process_id}]"
        entry += f": {row.log_content}"
        if row.source_file:
            entry += f" (source: {row.source_file})"
        formatted_results.append(entry)
    return final_format_tool_results(formatted_results=formatted_results)


def format_aggregation_results(results: CountResult) -> str:

    formatted_results = []

    for value, count in results.items():
        formatted_results.append(f"  {value}: {count} entries")

    return final_format_tool_results(formatted_results=formatted_results)


def format_dsl_results(results: SyslogDslSearchResult) -> str:
    if isinstance(results, list):
        return format_search_results(results)
    elif isinstance(results, dict):
        return f"DSL Query aggregation results:\n{results}"
    else:
        return f"DSL Query results: {results}"
