from pydantic import BaseModel, Field
from typing import List, Optional
from datetime import datetime
from models import SearchType


class LogFilter(BaseModel):
    """Filters for narrowing down log entries (exact matches)."""

    hostname: Optional[str] = Field(None, description="Filter by exact hostname")
    process_name: Optional[str] = Field(
        None, description="Filter by exact process name"
    )
    process_id: Optional[int] = Field(None, description="Filter by exact process ID")
    source_file: Optional[str] = Field(
        None, description="Filter by exact source file path"
    )
    start_time: Optional[datetime] = Field(
        None, description="Earliest log timestamp (inclusive)"
    )
    end_time: Optional[datetime] = Field(
        None, description="Latest log timestamp (inclusive)"
    )


class TextSearchCriteria(BaseModel):
    """Criteria for full-text search within log fields."""

    query: str = Field(description="Text pattern to search for")
    search_type: SearchType = Field(
        description="Matching algorithm: regex, exact",
    )
    fields: List[str] = Field(
        default=["log_content"],
        description="Log fields to search in (e.g., 'log_content', 'metadata')",
    )


class LogSearchRequest(BaseModel):
    """Composite request combining text search and filters."""

    text_search: Optional[TextSearchCriteria] = Field(
        None, description="Optional full-text search criteria"
    )
    filters: Optional[LogFilter] = Field(
        None, description="Optional exact-match filters for logs"
    )


class RawQueryRequest(BaseModel):
    """Direct Elasticsearch Query DSL input (advanced users)."""

    query_dsl: str = Field(
        ..., description="Elasticsearch Query DSL as a JSON-encoded string"
    )


class AggregationRequest(BaseModel):
    """Request for aggregating log data by a field with optional filtering."""

    field: str = Field(
        ...,
        description="Field to aggregate by (e.g., 'hostname', 'process_name', 'process_id', 'source_file')",
    )
    text_search: Optional[TextSearchCriteria] = Field(
        None, description="Optional text search to filter logs before aggregation"
    )
    filters: Optional[LogFilter] = Field(
        None, description="Optional exact-match filters to apply before aggregation"
    )
