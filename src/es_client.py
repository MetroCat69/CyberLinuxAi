from typing import List, Optional, Union, Protocol, runtime_checkable
from datetime import datetime
from elasticsearch_dsl import Search, Q, connections
from dataclasses import dataclass
from logger import get_logger
from models import SearchResult, EsSort, CountResult, EsOperators
from config import ElasticsearchConfig


logger = get_logger()


@runtime_checkable
class SearchCriteria(Protocol):
    """Protocol to enforce consistent search parameter structure"""

    def to_elasticsearch_query(self) -> Q:
        """Convert criteria to Elasticsearch DSL Query object"""
        pass


@dataclass
class ExactMatchCriteria:
    field: str
    value: Union[str, int]

    def to_elasticsearch_query(self) -> Q:
        return Q("term", **{self.field: self.value})


@dataclass
class RegexCriteria:
    pattern: str
    field: str

    def to_elasticsearch_query(self) -> Q:
        pattern = self.pattern
        escaped_pattern = pattern.replace(
            "/", r"\/"
        )  # else will cause elastic to fail due to invalid regex string

        query = Q(
            "script",
            script={
                "source": f"doc['{self.field}'].value =~ /{escaped_pattern}/",
            },
        )
        return query


@dataclass
class RangeCriteria:
    field: str
    gte: Optional[Union[datetime, str]] = None
    lte: Optional[Union[datetime, str]] = None

    def to_elasticsearch_query(self) -> Q:
        range_params = {}
        if self.gte:
            range_params["gte"] = (
                self.gte.isoformat() if isinstance(self.gte, datetime) else self.gte
            )
        if self.lte:
            range_params["lte"] = (
                self.lte.isoformat() if isinstance(self.lte, datetime) else self.lte
            )
        return Q("range", **{self.field: range_params})


@dataclass
class CompoundCriteria:
    criteria_list: List[SearchCriteria]
    operator: EsOperators = EsOperators.MUST

    minimum_should_match: int = 1

    def to_elasticsearch_query(self) -> Q:
        queries = [criteria.to_elasticsearch_query() for criteria in self.criteria_list]

        if len(queries) == 1:
            return queries[0]

        if self.operator == EsOperators.MUST:
            return Q("bool", must=queries)
        elif self.operator == EsOperators.SHOULD:
            return Q(
                "bool", should=queries, minimum_should_match=self.minimum_should_match
            )
        elif self.operator == EsOperators.MUST_NOT:
            return Q("bool", must_not=queries)
        else:
            raise ValueError(f"Unsupported operator: {self.operator}")


"""
TODO:
remove unique index creation in cli py
"""


class ElasticsearchClient:
    def __init__(self, config: ElasticsearchConfig):
        self.config = config
        self.index_name = self.config.index_name
        self.size = self.config.max_result_size
        self.default_sort = self.config.default_sort
        self.connection_string = f"http://{self.config.host}:{self.config.port}"
        self.connect()

    def connect(self) -> None:
        """
        store client and test connection
        """
        connections.create_connection(hosts=[self.connection_string], alias="default")
        self.es = connections.get_connection()

        self.es.info()  # test connection

        logger.info(f"Connected to Elasticsearch at {self.connection_string}")

    def _create_base_search(self) -> Search:
        return Search(using="default", index=self.index_name).params(size=self.size)

    def _create_search_result(self, response, parse_func: callable) -> SearchResult:
        rows = parse_func(response)
        return SearchResult(hits=rows)

    def _create_count_result(self, response, agg_name: str) -> CountResult:
        """
        Create a count result, always sort by the highest count
        """
        agg_data = response.aggregations[agg_name]
        count_result = {bucket.key: bucket.doc_count for bucket in agg_data.buckets}

        sorted_results = dict(
            sorted(count_result.items(), key=lambda x: x[1], reverse=True)
        )

        return sorted_results

    def es_search(
        self,
        criteria: SearchCriteria,
        parse_func: callable,
        sort: Optional[EsSort] = None,
    ) -> SearchResult:

        search = self._create_base_search()
        query = criteria.to_elasticsearch_query()
        search = search.query(query)

        if sort:
            search = search.sort(*sort)
        else:
            search = search.sort(self.default_sort)

        response = search.execute()

        return self._create_search_result(response=response, parse_func=parse_func)

    def count_by_field(
        self, field: str, filter_criteria: Optional[SearchCriteria] = None
    ) -> CountResult:

        search = self._create_base_search()

        if filter_criteria:
            query = filter_criteria.to_elasticsearch_query()
            search = search.query(query)

        agg_name = f"unique_{field}"
        search.aggs.bucket(agg_name, "terms", field=field, size=self.size)

        response = search.execute()
        return self._create_count_result(response=response, agg_name=agg_name)

    def search_dsl(
        self,
        search_obj: dict,
        parse_func: callable,
    ) -> Union[SearchResult, dict]:

        raw_search = Search(using="default", index=self.index_name).update_from_dict(
            search_obj
        )
        if not hasattr(raw_search, "_extra") or "size" not in raw_search._extra:
            raw_search = raw_search.extra(size=self.size)

        response = raw_search.execute()

        if hasattr(response, "aggregations") and search_obj.get("size") == 0:
            return response.aggregations.to_dict()

        return self._create_search_result(response=response, parse_func=parse_func)

    def get_random_sample(
        self, n: int, parse_func: callable, seed: int = 42
    ) -> SearchResult:
        search = self._create_base_search()

        function_score_query = {
            "function_score": {
                "query": {"match_all": {}},
                "functions": [{"random_score": {"seed": seed, "field": "_seq_no"}}],
            }
        }  # this is the way you do random search in elastic with this specific field

        search = search.query(function_score_query)
        search = search.params(size=n)

        response = search.execute()

        return self._create_search_result(response=response, parse_func=parse_func)
