from typing import TypedDict, List, Dict, Any, Literal, Tuple, Optional, Callable
from langgraph.graph import StateGraph, END
from langchain_core.messages import (
    HumanMessage,
    BaseMessage,
    SystemMessage,
    ToolMessage,
    AIMessage,
    ToolCall,
)
from langchain_core.tools import BaseTool
from langchain_core.language_models import BaseChatModel
from llm import get_llm, call_llm
from tools import create_syslog_tools
from config import AgentConfig
from tool_formatters import (
    format_search_results,
    format_aggregation_results,
    format_dsl_results,
)
from prompts import (
    get_react_syslog_investigation_system_prompt,
    get_final_analysis_prompt,
)
from prompts import get_tools_summary
from logger import get_logger
from syslog_es_client import SyslogElasticsearchClient
from models import ToolName, FormatterFunction, SearchResult, ToolResult
import re

logger = get_logger()


class AgentState(TypedDict):
    messages: List[BaseMessage]
    question: str
    tool_calls_made: int
    max_tool_calls: int
    tool_results: List[ToolResult]
    reasoning_steps: List[str]
    final_answer: str


WorkflowDecision = Literal["tools", "reasoning", "final_analysis"]


def format_tool_result(result: Any, tool_name: str) -> str:
    formatters: Dict[str, FormatterFunction] = {
        ToolName.SYSLOG_SEARCH: format_search_results,
        ToolName.SYSLOG_SEARCH_DSL: format_dsl_results,
        ToolName.SYSLOG_AGGREGATE: format_aggregation_results,
    }
    formatter: FormatterFunction = formatters.get(tool_name, str)
    return formatter(result)


def execute_tool_calls(
    tools: List[BaseTool], tool_calls: List[ToolCall]
) -> Tuple[List[ToolMessage], List[ToolResult]]:
    tool_messages: List[ToolMessage] = []
    tool_results: List[ToolResult] = []

    for tool_call in tool_calls:
        tool_name: str = tool_call["name"]
        tool_args: Dict[str, Any] = tool_call["args"]

        tool: Optional[BaseTool] = next((t for t in tools if t.name == tool_name), None)

        if tool:
            logger.info(f"Executing tool: {tool_name} with args: {tool_args}")
            result: Any = tool._run(**tool_args)
            formatted_result: str = format_tool_result(
                result=result, tool_name=tool_name
            )

            tool_messages.append(
                ToolMessage(content=formatted_result, tool_call_id=tool_call["id"])
            )

            tool_results.append(
                ToolResult(
                    tool_name=tool_name, tool_args=tool_args, result=formatted_result
                )
            )
        else:
            error_msg: str = f"Tool {tool_name} not found"
            tool_messages.append(
                ToolMessage(content=error_msg, tool_call_id=tool_call["id"])
            )

    return tool_messages, tool_results


class ReActSyslogInvestigationAgent:

    def __init__(
        self, syslog_client: SyslogElasticsearchClient, config: AgentConfig
    ) -> None:
        self.syslog_client: SyslogElasticsearchClient = syslog_client
        self.config: AgentConfig = config
        self.syslog_client.config.max_result_size = self.config.max_results_per_tool
        self.tools: List[BaseTool] = create_syslog_tools(client=self.syslog_client)

        investigation_llm_config = self.config.investigator_llm
        self.investigation_llm: BaseChatModel = get_llm(
            temperature=investigation_llm_config.temperature,
            model=investigation_llm_config.model_name,
        ).bind_tools(self.tools)

        final_analysis_llm_config = self.config.final_analysis_llm
        self.analysis_llm: BaseChatModel = get_llm(
            temperature=final_analysis_llm_config.temperature,
            model=final_analysis_llm_config.model_name,
        )

        self.workflow = self._create_workflow()

    def _create_workflow(self):
        workflow: StateGraph = StateGraph(AgentState)
        workflow.add_node("react_agent", self._react_agent_step)
        workflow.add_node("tools", self._tools_step)
        workflow.add_node("final_analysis", self._final_analysis_step)

        workflow.set_entry_point("react_agent")
        workflow.add_conditional_edges(
            source="react_agent",
            path=self._should_continue,
            path_map={
                "tools": "tools",
                "reasoning": "react_agent",
                "final_analysis": "final_analysis",
            },
        )
        workflow.add_edge("tools", "react_agent")
        workflow.add_edge("final_analysis", END)

        return workflow.compile()

    def _should_continue(self, state: AgentState) -> WorkflowDecision:
        last_message: BaseMessage = state["messages"][-1]

        if (
            isinstance(last_message, AIMessage)
            and "Action: Final Answer" in last_message.content
        ):
            return "final_analysis"

        if (
            hasattr(last_message, "tool_calls")
            and last_message.tool_calls
            and state["tool_calls_made"] < state["max_tool_calls"]
        ):
            return "tools"

        if state["tool_calls_made"] >= state["max_tool_calls"]:
            logger.warning(f"Reached max tool calls limit: {state['max_tool_calls']}")
            return "final_analysis"

        return "reasoning"

    def _get_sample_logs(self) -> str:
        random_results: SearchResult = self.syslog_client.get_random_sample(
            n=self.config.n_sample_logs,
            parse_func=self.syslog_client._parse_es_response_to_rows,
        )
        return format_search_results(results=random_results["hits"])

    def _build_context_messages(self, state: AgentState) -> List[BaseMessage]:

        if len(state["messages"]) < 2:
            tools_summary: str = get_tools_summary(
                max_results=self.config.max_results_per_tool
            )
            sample_logs: str = self._get_sample_logs()

            system_prompt: str = get_react_syslog_investigation_system_prompt(
                tools_summary=tools_summary,
                investigation_question=state["question"],
                sample_logs=sample_logs,
                reasoning_history=state["reasoning_steps"],
                tool_results=[result.__dict__ for result in state["tool_results"]],
            )

            messages = [
                SystemMessage(content=system_prompt),
                HumanMessage(content=state["question"]),
            ]

        else:
            messages = state["messages"]

        return messages

    def _react_agent_step(self, state: AgentState):
        logger.info("react state")
        context_messages = self._build_context_messages(state=state)

        response: AIMessage = call_llm(
            llm=self.investigation_llm, messages=context_messages, logger=logger
        )

        logger.info("ReAct LLM response received")

        reasoning = response.content

        new_reasoning_steps = state["reasoning_steps"].copy()
        if reasoning:
            new_reasoning_steps.append(reasoning)
        messages = context_messages + [response]
        return {
            "messages": messages,
            "reasoning_steps": new_reasoning_steps,
        }

    def _tools_step(self, state: AgentState):
        logger.info("tool step")
        messages: List[BaseMessage] = state["messages"]
        last_message: BaseMessage = messages[-1]

        if not hasattr(last_message, "tool_calls") or not last_message.tool_calls:
            return state

        tool_calls: List[ToolCall] = last_message.tool_calls

        tool_messages, new_tool_results = execute_tool_calls(self.tools, tool_calls)
        # TODO make clearner
        return {
            "messages": state["messages"] + tool_messages,
            "tool_calls_made": state["tool_calls_made"] + len(tool_messages),
            "tool_results": state["tool_results"] + new_tool_results,
        }

    def _final_analysis_step(self, state: AgentState) -> AgentState:
        sample_logs: str = self._get_sample_logs()

        analysis_prompt: str = get_final_analysis_prompt(
            question=state["question"],
            tool_results=state["tool_results"],
            random_logs=sample_logs,
            reasoning_steps="\n".join(state["reasoning_steps"]),
        )

        final_answer: str = call_llm(
            llm=self.analysis_llm,
            messages=[HumanMessage(content=analysis_prompt)],
            logger=logger,
        ).content

        logger.info("Generated final analysis")

        return {"final_answer": final_answer}

    def investigate(self, question: str) -> Dict[str, Any]:
        initial_messages: List[BaseMessage] = []

        initial_state: AgentState = AgentState(
            messages=initial_messages,
            question=question,
            tool_calls_made=0,
            max_tool_calls=self.config.max_tool_calls,
            tool_results=[],
            reasoning_steps=[],
            final_answer="",
        )

        result: AgentState = self.workflow.invoke(initial_state)

        logger.info(
            f"ReAct investigation completed with {result['tool_calls_made']} tool calls"
        )

        return {
            "final_answer": result["final_answer"],
            "tool_calls_made": result["tool_calls_made"],
            "conversation": result["messages"],
        }


def analyze_with_agent(
    syslog_client: SyslogElasticsearchClient,
    question: str,
    max_tool_calls: int = 10,
    **kwargs: Any,
) -> Dict[str, Any]:
    config: AgentConfig = AgentConfig(max_tool_calls=max_tool_calls, **kwargs)
    agent: ReActSyslogInvestigationAgent = ReActSyslogInvestigationAgent(
        syslog_client=syslog_client, config=config
    )
    return agent.investigate(question=question)
