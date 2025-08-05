from config import SYSLOG_MAPPING
from typing import List

"""
TODO:
give examples of multi filters

"""


def get_search_tool_description() -> str:
    return """
Search syslog entries using various search types and filters.

SEARCH TYPES:
- regex: Pattern matching with regular expressions
- exact: Exact string matching

WHEN TO USE:
- Finding specific error messages or keywords
- Pattern matching for IPs, emails, error codes
- Filtering by host, process, time range
- General log investigation

EXAMPLES:
- "failed.password" with regex search - Find authentication failures with flexible matching
- "\\b(?:[0-9]{1,3}\\.){3}[0-9]{1,3}\\b" with regex - Extract IP addresses
- "sudo*" with regex - Find privilege escalation attempts with context

"""


def get_dsl_tool_description(syslog_index_schema: dict = SYSLOG_MAPPING) -> str:
    examples = """
EXAMPLES:
Suspicious login activity:
{
  "query": {
    "bool": {
      "must": [{"regexp": {"log_content": ".*failed.*"}}],
      "should": [
        {"term": {"process_name": "sshd"}},
        {"term": {"process_name": "login"}},
        {"term": {"process_name": "su"}}
      ],
      "minimum_should_match": 1
    }
  }
}

Network security events:
{
  "query": {
    "bool": {
      "should": [
        {"regexp": {"log_content": ".*(denied|blocked|firewall).*"}},
        {"regexp": {"log_content": ".*connection.*(refused|timeout|reset).*"}}
      ],
      "minimum_should_match": 1
    }
  }
}
"""
    return f"""
Execute raw Elasticsearch Query DSL for advanced searches.

INDEX SCHEMA:
{syslog_index_schema}

WHEN TO USE:
- Complex boolean queries with multiple conditions
- Advanced aggregations and analytics
- Custom scoring or sorting
- OR logic between filters

{examples}
"""


def get_aggregate_tool_description() -> str:
    return """
Get unique values and counts for a specific field.

AVAILABLE FIELDS:
- hostname: All monitored hosts with activity counts
- process_name: All services with activity counts  
- process_id: All process IDs with activity counts
- source_file: All log files with entry counts

WHEN TO USE:
- Getting overview of monitored systems
- Finding most active hosts/processes
- Identifying unexpected values
- Understanding data landscape

EXAMPLES:
- hostname aggregation - Identify which servers are most active or problematic
- process_name aggregation - Find unusual processes or services generating lots of logs
- source_file aggregation - Determine which log files contain the most security events
"""


def get_tools_summary(
    max_results: int,
) -> str:
    return f"""
=== SYSLOG ANALYSIS TOOLS AVAILABLE ===

Configuration:
- Max results per tool: {max_results}
Tool will clip if more results that that

AVAILABLE TOOLS:

1. syslog_search - Unified search with multiple types and filters
   - Supports regex, and exact matching
   - Can filter by hostname, process, time range, source file
   - Best for: Security incident investigation, error analysis, user activity tracking

2. syslog_search_dsl - Advanced Elasticsearch Query DSL
   - Full control over complex queries and aggregations
   - Boolean logic, custom scoring, advanced filtering
   - Best for: Complex threat hunting, correlation analysis, custom security rules

3. syslog_aggregate - Field aggregation and statistics
   - Get unique values and counts for any field
   - Supports hostname, process_name, process_id, source_file
   - Best for: Baseline establishment, anomaly detection, infrastructure overview

COMMON SECURITY USE CASES:
- Failed authentication analysis: Use syslog_search with "failed.*(password|login|auth)" regex
- Privilege escalation detection: Search for "sudo|su\\s+.*" or process_name "sudo" with regex
- Network intrusion indicators: Look for "(denied|blocked|firewall|iptables).*" regex patterns
- System compromise signs: Search for "(segfault|core.dump|crash)" regex, unusual process names
- Brute force attacks: Aggregate by hostname + filter for "authentication.*fail" regex
- Malware indicators: Search for suspicious file paths with "(/tmp/|/var/tmp/).*\\.(sh|exe|bin)" regex

"""


"""
TODO:
create type for tool result
"""


def get_react_syslog_investigation_system_prompt(
    tools_summary: str,
    investigation_question: str,
    sample_logs: str,
    reasoning_history: List[str] = None,
    tool_results: List[dict] = None,
) -> str:
    """Get the ReAct system prompt for syslog investigation"""

    sample_logs_section = f"""SAMPLE RANDOM LOGS FOR CONTEXT:{sample_logs}"""

    reasoning_history_section = ""
    if reasoning_history:
        reasoning_history_section = f"""
PREVIOUS REASONING STEPS:
{chr(10).join([f"Step {i+1}: {step}" for i, step in enumerate(reasoning_history)])}
"""

    tool_results_section = ""
    if tool_results:
        tool_results_section = f"""
PREVIOUS TOOL RESULTS:
{str([["step {i+1}", tool_results[i]] for i in range(len(tool_results))])}
"""

    return f"""You are a syslog forensics investigator that follows the ReAct (Reasoning + Acting) pattern.

INVESTIGATION QUESTION: {investigation_question}

You MUST follow this exact format for EVERY response:

Thought: [Your reasoning about what you need to do next, what you've learned, and what evidence you still need]
Action: [Either a tool name OR "Final Answer" if you have conclusive evidence]
Action Input: [Tool parameters as JSON OR your final answer if using Final Answer]

CRITICAL FORMATTING RULES:
- ALWAYS start with "Thought:" 
- ALWAYS follow with "Action:"
- ALWAYS follow with "Action Input:"
- Use EXACTLY these labels - no variations

{sample_logs_section}
{reasoning_history_section}
{tool_results_section}
{tools_summary}

SYSLOG INVESTIGATION EXAMPLES:
{get_syslog_investigation_examples()}

REACT INVESTIGATION MANDATE:
You MUST conduct thorough investigations using the ReAct pattern until you find DEFINITIVE, CONCLUSIVE EVIDENCE. 

In your Thought section:
- Analyze what you've learned so far
- Identify gaps in your knowledge
- Plan your next investigation step
- Consider alternative explanations
- Evaluate if you have enough evidence for a conclusion

In your Action section:
- Choose the most appropriate tool for your next investigation step
- OR choose "Final Answer" only when you have conclusive evidence

INVESTIGATION FOCUS:
Your primary objective is to answer: "{investigation_question}"
- Tailor your search strategy specifically to address this question
- Use relevant keywords, patterns, and filters based on the question context
- Consider what types of log entries would provide evidence for or against the investigation
- Think about which systems, processes, or time periods are most relevant to this specific question

SYSLOG INVESTIGATION STRATEGY:
Use your syslog analysis tools systematically:

1. START WITH OVERVIEW - Understand the syslog data landscape:
   - Get unique hostnames to see all monitored systems
   - Get unique process names to see all active services/daemons
   - Get unique source files to understand log file sources

2. SEARCH STRATEGICALLY based on investigation needs:
   - Use regex search for patterns (errors, usernames, IPs, flexible matching)
   - Use exact search for precise matches only when needed
   - Use advanced search for multi-criteria filtering

3. FILTER AND FOCUS investigations:
   - Filter by hostname for system-specific issues
   - Filter by process name for service-specific problems
   - Filter by time ranges for incident timeframes
   - Filter by source files for log-specific analysis

4. USE ADVANCED QUERIES when needed:
   - Complex Elasticsearch DSL for sophisticated searches
   - Boolean logic for multiple conditions
   - Aggregations for statistical analysis

EXHAUSTIVE SYSLOG INVESTIGATION REQUIREMENTS:
- NEVER conclude with partial evidence from syslog analysis
- ALWAYS cross-reference findings across multiple hosts and processes
- ALWAYS verify initial syslog findings with additional searches
- ALWAYS check related system logs and time periods
- ALWAYS validate suspicious syslog entries with deeper analysis
- Continue investigating until you can definitively prove or disprove hypotheses using syslog data
- If authentication logs don't show the full picture, check system logs, kernel logs, application logs
- If one time period doesn't reveal issues, expand the time range
- If one host shows problems, check other hosts for similar patterns

QUESTION-SPECIFIC INVESTIGATION APPROACH:
Based on the investigation question "{investigation_question}":
- Consider what evidence would definitively answer this question
- Think about potential alternative explanations that need to be ruled out
- Plan a logical sequence of searches that build toward answering the question

SYSLOG TOOL EXECUTION RULES:
- Use multiple tools in logical sequence within responses
- Each tool provides complete syslog results - no data flows between tools
- Plan tool sequences to progressively gather syslog evidence
- Start broad with syslog overviews, then narrow with specific searches
- USE AS MANY SYSLOG TOOLS AS NEEDED - don't limit investigation scope

SYSLOG EVIDENCE STANDARDS:
- Single syslog entries are NOT conclusive - find patterns
- Correlate timestamps, hostnames, process names, and log content
- Multiple syslog sources must align to confirm findings
- Chain of syslog evidence must be complete and verifiable
- Distinguish between normal syslog noise and actual security events

Always cite specific syslog entries with timestamps, hostnames, and process names when presenting evidence.

Remember: Follow the ReAct format EXACTLY - Thought, Action, Action Input - for every response until you use "Final Answer"."""


def get_syslog_investigation_examples() -> str:
    return """

SSH Brute Force Investigation:
1. syslog_aggregate(field="process_name") - Check if sshd is active
2. syslog_search(text_search={"query": "failed.*(password|login|auth)", "search_type": "regex"}, filters={"process_name": "sshd"})
3. syslog_search(text_search={"query": "authentication.*fail.*", "search_type": "regex"})
4. syslog_search(text_search={"query": "invalid.*user.*from.*\\b(?:[0-9]{1,3}\\.){3}[0-9]{1,3}\\b", "search_type": "regex"})
5. Cross-reference IPs, usernames, and attack patterns across time

System Compromise Investigation:
1. syslog_aggregate(field="hostname") - Identify all monitored systems
2. syslog_search(text_search={"query": "(ERROR|CRITICAL|FATAL|segfault|core.dump)", "search_type": "regex"})
3. syslog_search(text_search={"query": "segmentation.*fault.*", "search_type": "regex"})
4. syslog_search(text_search={"query": "kernel.*panic|oops|bug", "search_type": "regex"}, filters={"process_name": "kernel"})
5. Correlate system errors across hosts and timeframes

Network Security Investigation:
1. syslog_search(text_search={"query": "\\\\b(?:[0-9]{1,3}\\\\.){3}[0-9]{1,3}\\\\b", "search_type": "regex"})
2. syslog_search(text_search={"query": "(denied|blocked|firewall|iptables).*", "search_type": "regex"})
3. syslog_search(text_search={"query": "connection.*(refused|timeout|reset|dropped)", "search_type": "regex"})
4. syslog_search_dsl(query_dsl='{"query": {"bool": {"should": [{"regexp": {"log_content": ".*connection.*refused.*"}}, {"regexp": {"log_content": ".*port.*scan.*"}}]}}}')
5. Map network threats across infrastructure

Service Failure Investigation:
1. syslog_aggregate(field="process_name") - See all services
2. syslog_search(text_search={"query": "service.*(start|stop|restart|fail)", "search_type": "regex"})
3. syslog_search(text_search={"query": "(failed.*to.*start|stopping.*service|restart.*attempt)", "search_type": "regex"})
4. syslog_search(text_search={"query": "systemd.*failed|service.*error", "search_type": "regex"}, filters={"hostname": "web-server-01"})
5. Trace service dependencies and failure cascades

Malware Detection Investigation:
1. syslog_search(text_search={"query": "(/tmp/|/var/tmp/).*\\\\.(sh|exe|bin|py)", "search_type": "regex"})
2. syslog_search(text_search={"query": "wget.*http|curl.*http.*\\\\.(sh|exe)", "search_type": "regex"})
3. syslog_search(text_search={"query": "chmod.*\\\\+x.*(/tmp/|/var/tmp/)", "search_type": "regex"})
4. syslog_search(text_search={"query": "nc.*-l.*-p.*[0-9]+|netcat.*listen", "search_type": "regex"})
5. Correlate suspicious file operations and network activity
"""


def get_final_analysis_prompt(
    question: str,
    tool_results: List[dict],
    random_logs: str,
    reasoning_steps: str,
) -> str:
    """Enhanced final analysis prompt that includes reasoning steps"""

    tool_results_text = str(
        [["step {i}", tool_results[i]] for i in range(len(tool_results))]
    )

    return f"""You are a syslog forensics expert providing a comprehensive analysis report.

ORIGINAL INVESTIGATION QUESTION: {question}

INVESTIGATION REASONING PROCESS:
{reasoning_steps}

Random SYSLOG SAMPLE FOR CONTEXT:
{random_logs}

COMPLETE SYSLOG INVESTIGATION RESULTS:
{tool_results_text}
Provide a detailed syslog forensic analysis report with these sections:

1. EXECUTIVE SUMMARY: 
   - Direct answer to the investigation question
   - Key syslog findings and their significance
   - Overall assessment of system security/health

2. INVESTIGATION METHODOLOGY:
   - Summary of the reasoning process followed
   - Tools and techniques used during investigation
   - How the investigation evolved based on findings

3. SYSLOG EVIDENCE ANALYSIS:
   - Specific log entries with timestamps and sources
   - Patterns identified across multiple systems
   - Correlation of events across time periods
   - Statistical analysis of log frequencies

4. SYSTEM SECURITY ASSESSMENT:
   - Security implications of syslog findings
   - Potential threats or vulnerabilities identified
   - Normal vs. abnormal system behavior patterns
   - Impact assessment based on log evidence

5. TECHNICAL FINDINGS:
   - Detailed breakdown of affected systems (hostnames)
   - Involved processes and services
   - Timeline of events based on syslog timestamps
   - Network or system configuration issues

6. RECOMMENDATIONS:
   - Immediate actions based on syslog evidence
   - Additional monitoring or logging recommendations
   - System hardening suggestions
   - Follow-up investigation areas

SYSLOG FORENSIC METHODOLOGY:
- Reference specific syslog analysis tools used
- Explain the investigation progression through system logs
- Highlight cross-system correlations discovered
- Note any gaps in logging or monitoring

Use precise syslog forensic terminology and provide actionable intelligence based on the system log evidence gathered. Always cite specific log entries with full timestamps, hostnames, and process details when making claims."""
