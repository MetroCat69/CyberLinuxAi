from typing import List, Dict, Optional
import re
from models import Row, Syslog
from es_client import (
    ElasticsearchClient,
    SearchCriteria,
)
from logger import get_logger
from models import EsSort, SyslogDslSearchResult
from elasticsearch.helpers import bulk
from config import SyslogElasticsearchConfig, SYSLOG_MAPPING, SyslogPatterns
from os.path import basename

logger = get_logger()


class SyslogElasticsearchClient(ElasticsearchClient):
    def __init__(self, config: SyslogElasticsearchConfig):
        super().__init__(config)
        self.ensure_index_exists()
        self.syslog_config = self.config

    def ensure_index_exists(self) -> None:
        if not self.es.indices.exists(index=self.index_name):
            self.es.indices.create(index=self.index_name, body=SYSLOG_MAPPING)
            logger.info(f"Created index: {self.index_name}")

    def _get_default_sort(self) -> EsSort:
        return [{"timestamp": {"order": "desc"}}]

    def _parse_es_response_to_rows(self, response) -> List[Row]:
        rows = []
        for hit in response.hits:
            row = Row(
                timestamp=hit["timestamp"],
                hostname=hit["hostname"],
                uptime=hit["uptime"],
                process_name=hit["process_name"],
                process_id=hit["process_id"],
                log_content=hit["log_content"],
                source_file=hit["source_file"],
            )
            rows.append(row)
        return rows

    def search(
        self, criteria: SearchCriteria, sort: Optional[EsSort] = None
    ) -> List[Row]:
        search_result = super().es_search(
            criteria=criteria, parse_func=self._parse_es_response_to_rows, sort=sort
        )
        return search_result["hits"]

    def search_dsl(self, query_body: dict) -> SyslogDslSearchResult:
        response = super().search_dsl(
            query_body=query_body, parse_func=self._parse_es_response_to_rows
        )

        if isinstance(response, dict):
            return response
        else:
            return response.hits

    def bulk_index(self, docs: List[Dict]) -> None:
        bulk(client=self.es, actions=docs)
        self.es.indices.refresh(
            index=self.index_name
        )  # commit else we will querry over stale data without injected stuff

    def parse_syslog_line(
        self, line: str, source_file: Optional[str] = None
    ) -> Optional[Row]:
        for pattern in SyslogPatterns.ALL_PATTERNS:
            match = re.match(pattern=pattern, string=line)
            if match:
                data = match.groupdict()
                return Row(
                    timestamp=data["timestamp"],
                    hostname=data["hostname"],
                    uptime=data.get("uptime"),
                    process_name=data.get("process_name"),
                    process_id=(
                        int(data["process_id"]) if data.get("process_id") else None
                    ),
                    log_content=data["log_content"],
                    source_file=source_file,
                )
        return None

    def ingest_syslog(self, syslog: Syslog) -> None:
        docs = []
        for row in syslog.rows:
            doc = {
                "_index": self.index_name,
                "_source": {
                    "timestamp": row.timestamp.isoformat(),
                    "hostname": row.hostname,
                    "uptime": row.uptime,
                    "process_name": row.process_name,
                    "process_id": row.process_id,
                    "log_content": row.log_content,
                    "source_file": row.source_file,
                },
            }
            docs.append(doc)

        self.bulk_index(docs=docs)
        logger.info(f"Successfully ingested {len(docs)} syslog documents")

    def ingest_from_file(self, file_path: str) -> None:
        rows = []
        file_name = basename(file_path)
        with open(file_path, "r") as f:
            for line_num, line in enumerate(f, 1):
                parsed_row = self.parse_syslog_line(line=line, source_file=file_name)
                if parsed_row:
                    rows.append(parsed_row)
                else:
                    logger.warning(
                        f"Failed to parse line {line_num} in {file_path}: {line.strip()}"
                    )

        syslog = Syslog(rows=rows)
        self.ingest_syslog(syslog=syslog)
