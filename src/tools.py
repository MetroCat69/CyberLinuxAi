from typing import Optional, List, Type
from es_client import (
    SearchCriteria,
    ExactMatchCriteria,
    RegexCriteria,
    RangeCriteria,
    CompoundCriteria,
)
from tools_models import (
    TextSearchCriteria,
    LogFilter,
    AggregationRequest,
    LogSearchRequest,
    RawQueryRequest,
)
from pydantic import BaseModel, Field
from logger import get_logger
from langchain.tools import BaseTool
from syslog_es_client import SyslogElasticsearchClient
from prompts import (
    get_dsl_tool_description,
    get_search_tool_description,
    get_aggregate_tool_description,
)
from models import Row, CountResult, EsOperators, SearchType, ToolName
import json

logger = get_logger()


def convert_text_search_to_criteria(text_search: TextSearchCriteria) -> SearchCriteria:
    search_type = text_search.search_type.lower()

    # For multi-field searches, create compound criteria
    if len(text_search.fields) > 1:
        criteria_list = []
        for field in text_search.fields:

            if search_type == SearchType.REGEX:
                criteria_list.append(
                    RegexCriteria(pattern=text_search.query, field=field)
                )
            elif search_type == SearchType.EXACT:
                criteria_list.append(
                    ExactMatchCriteria(field=field, value=text_search.query)
                )

        return CompoundCriteria(
            criteria_list=criteria_list,
            operator=EsOperators.SHOULD,
            minimum_should_match=1,
        )

    # Single field search
    field = text_search.fields[0]
    if search_type == SearchType.REGEX:
        return RegexCriteria(pattern=text_search.query, field=field)
    elif search_type == SearchType.EXACT:
        return ExactMatchCriteria(field=field, value=text_search.query)
    else:
        raise ValueError(f"Unsupported search type: {search_type}")


def convert_log_filter_to_criteria(log_filter: LogFilter) -> Optional[SearchCriteria]:
    criteria_list = []

    if log_filter.hostname:
        criteria_list.append(
            ExactMatchCriteria(field="hostname", value=log_filter.hostname)
        )
    if log_filter.process_name:
        criteria_list.append(
            ExactMatchCriteria(field="process_name", value=log_filter.process_name)
        )
    if log_filter.process_id:
        criteria_list.append(
            ExactMatchCriteria(field="process_id", value=log_filter.process_id)
        )
    if log_filter.source_file:
        criteria_list.append(
            ExactMatchCriteria(field="source_file", value=log_filter.source_file)
        )

    if log_filter.start_time or log_filter.end_time:
        criteria_list.append(
            RangeCriteria(
                field="timestamp", gte=log_filter.start_time, lte=log_filter.end_time
            )
        )

    if not criteria_list:
        return None

    if len(criteria_list) == 1:
        return criteria_list[0]

    return CompoundCriteria(criteria_list=criteria_list, operator=EsOperators.MUST)


def build_criteria_from_request(request) -> Optional[SearchCriteria]:
    criteria_list = []

    if hasattr(request, "text_search") and request.text_search:
        text_criteria = convert_text_search_to_criteria(text_search=request.text_search)
        criteria_list.append(text_criteria)

    if hasattr(request, "filters") and request.filters:
        filter_criteria = convert_log_filter_to_criteria(log_filter=request.filters)
        if filter_criteria:
            criteria_list.append(filter_criteria)

    if not criteria_list:
        return None

    if len(criteria_list) == 1:
        return criteria_list[0]

    return CompoundCriteria(criteria_list=criteria_list, operator=EsOperators.MUST)


class BaseSyslogTool(BaseTool):
    """Base class for Syslog tools to share common initialization"""

    """technical debt to langchains retarded use of serialzable where everything is a pydantic object"""
    client: SyslogElasticsearchClient = Field(default=None)

    def __init__(self, client: SyslogElasticsearchClient):
        super().__init__()
        self.client = client


class SyslogSearchTool(BaseSyslogTool):

    name: ToolName = ToolName.SYSLOG_SEARCH
    description: str = get_search_tool_description()
    args_schema: Type[BaseModel] = LogSearchRequest

    def _run(
        self,
        text_search: Optional[TextSearchCriteria] = None,
        filters: Optional[LogFilter] = None,
    ) -> List[Row]:

        request = LogSearchRequest(text_search=text_search, filters=filters)
        criteria = build_criteria_from_request(request=request)

        if not criteria:
            raise ValueError("Unable to build search criteria from request")

        results = self.client.search(criteria=criteria)

        return results


class SyslogDslTool(BaseSyslogTool):
    name: ToolName = ToolName.SYSLOG_SEARCH_DSL
    description: str = get_dsl_tool_description()
    args_schema: Type[BaseModel] = RawQueryRequest

    def _run(self, query_dsl: str) -> List[Row] | dict:
        query_dict = json.loads(query_dsl)
        return self.client.search_dsl(query_body=query_dict)


class SyslogAggregateTool(BaseSyslogTool):

    name: ToolName = ToolName.SYSLOG_AGGREGATE
    description: str = get_aggregate_tool_description()
    args_schema: Type[BaseModel] = AggregationRequest

    def _run(
        self,
        field: str,
        text_search: Optional[TextSearchCriteria] = None,
        filters: Optional[LogFilter] = None,
    ) -> CountResult:

        request = AggregationRequest(
            field=field, text_search=text_search, filters=filters
        )

        filter_criteria = build_criteria_from_request(request=request)

        results = self.client.count_by_field(
            field=field, filter_criteria=filter_criteria
        )

        return results


def create_syslog_tools(client: SyslogElasticsearchClient) -> List[BaseTool]:
    return [
        SyslogSearchTool(client),
        SyslogDslTool(client),
        SyslogAggregateTool(client),
    ]
