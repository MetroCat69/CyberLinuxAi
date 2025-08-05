from pydantic import BaseModel, Field, validator
from typing import List, Optional, Dict, Any, TypedDict, Union, Callable
from datetime import datetime
from enum import Enum


class EsOperators(str, Enum):
    MUST = "must"
    SHOULD = "should"
    MUST_NOT = "must_not"


class SearchType(str, Enum):
    REGEX = "regex"
    EXACT = "exact"


class ToolName(str, Enum):
    SYSLOG_SEARCH = "syslog_search"
    SYSLOG_SEARCH_DSL = "syslog_search_dsl"
    SYSLOG_AGGREGATE = "syslog_aggregate"


class ToolResult(TypedDict):
    tool_name: str
    tool_args: Dict[str, Any]
    result: str


class Row(BaseModel):
    timestamp: datetime = Field(..., description="Parsed timestamp of the log entry")
    hostname: str = Field(..., description="Hostname of the machine")
    uptime: Optional[str] = Field(
        None, description="Uptime of the machine when log occurred"
    )
    process_name: str = Field(
        ..., description="Name of the process that generated the log"
    )
    process_id: Optional[int] = Field(
        None, descriptWion="Process ID of the logging process"
    )
    log_content: str = Field(..., description="The actual log message content")
    source_file: Optional[str] = Field(
        None, description="Source file path of the log entry"
    )

    @validator("timestamp", pre=True)
    def parse_timestamp(cls, v):
        if isinstance(v, str):
            formats = [
                "%b %d %H:%M:%S",
                "%Y-%m-%d %H:%M:%S",
                "%Y-%m-%dT%H:%M:%S",
                "%Y-%m-%dT%H:%M:%S.%f",
                "%b %d %Y %H:%M:%S",
            ]
            current_year = datetime.now().year

            for fmt in formats:
                try:
                    parsed = datetime.strptime(v, fmt)
                    if parsed.year == 1900:
                        parsed = parsed.replace(year=current_year)
                    return parsed
                except ValueError:
                    continue
            raise ValueError(f"Unable to parse timestamp: {v}")
        return v


class Syslog(BaseModel):
    rows: List[Row] = Field(default_factory=list, description="List of syslog entries")


CountResult = Dict[str, int]
EsResponse = Dict[str, Any]
EsSort = List[Dict[str, Any]]
SyslogDslSearchResult = Union[List[Row], Dict]
FormatterFunction = Callable[[Any], str]

SearchResult = TypedDict(
    "SearchResult",
    {
        "hits": List[Any],
    },
)
