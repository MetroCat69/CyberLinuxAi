# cli.py
import typer
from pathlib import Path
from rich.console import Console
from rich.panel import Panel
from rich.progress import Progress, SpinnerColumn, TextColumn, BarColumn
from rich.logging import RichHandler
from agent_workflow import analyze_with_agent
from syslog_es_client import SyslogElasticsearchClient
from typing import Annotated
from langchain.globals import set_verbose
from logger import get_logger
import logging
from config import SyslogElasticsearchConfig
import uuid
from langchain_core.messages import AIMessage, ToolMessage

logger = get_logger()
set_verbose(True)

console = Console()
app = typer.Typer(
    name="forensics-cli",
    help="🔍 Digital Forensics Log Analysis Tool with AI Agent",
    rich_markup_mode="rich",
)


class ForensicsCLI:

    def __init__(self):
        self.console = console
        self.syslog_client = None

    def setup_logging(self, verbose: bool = False):
        logging.basicConfig(
            level=logging.INFO if verbose else logging.WARNING,
            format="%(message)s",
            datefmt="[%X]",
            handlers=[RichHandler(console=self.console)],
        )

    def setup_elasticsearch_client(self):

        config = SyslogElasticsearchConfig()
        session_id = str(uuid.uuid4())[:8]
        config.index_name = f"forensics_session_{session_id}"

        self.syslog_client = SyslogElasticsearchClient(config=config)

    def cleanup_elasticsearch_index(self):
        """Clean up the temporary Elasticsearch index"""
        if self.syslog_client:
            try:
                self.syslog_client.es.indices.delete(
                    index=self.syslog_client.index_name
                )
                console.print(
                    f"[dim]🗑️ Cleaned up temporary index: {self.syslog_client.index_name}[/dim]"
                )
            except Exception:
                raise

    def analyze_with_progress(self, file_path: str, question: str) -> bool:

        with Progress(
            SpinnerColumn(),
            TextColumn("[progress.description]{task.description}"),
            BarColumn(),
            TextColumn("[progress.percentage]{task.percentage:>3.0f}%"),
            console=self.console,
            transient=True,
        ) as progress:

            task = progress.add_task("🤖 Initializing agent...", total=100)

            progress.update(
                task, advance=10, description="🔗 Connecting to Elasticsearch..."
            )

            self.setup_elasticsearch_client()

            progress.update(task, advance=15, description="📖 Reading log file...")

            progress.update(
                task, advance=20, description="🔧 Parsing and ingesting syslog data..."
            )

            self.syslog_client.ingest_from_file(file_path)

            progress.update(task, advance=30, description="🕵️ Agent investigating...")

            analysis = analyze_with_agent(
                syslog_client=self.syslog_client, question=question, max_tool_calls=6
            )

            progress.update(task, completed=100, description="✅ Analysis complete!")

        self.display_results(analysis, question, file_path)
        return True

    def display_results(self, analysis: dict, question: str, file_path: str):
        """Display analysis results in a formatted way"""
        console.print("\n" + "=" * 80)
        console.print("[bold blue]🔍 FORENSIC ANALYSIS REPORT[/bold blue]")
        console.print("=" * 80)
        console.print(f"[bold]📋 Question:[/bold] {question}")
        console.print(f"[bold]📄 File:[/bold] {file_path}")
        console.print(f"[bold]🔧 Tools Used:[/bold] {analysis['tool_calls_made']}")
        console.print(f"[bold]🗃️ Index:[/bold] {self.syslog_client.index_name}")
        console.print()

        # Group messages by AI message steps
        if analysis.get("conversation"):
            console.print(
                "[bold cyan]🛠️ TOOL EXECUTION AND REASONING DETAILS:[/bold cyan]"
            )

            messages = analysis["conversation"]
            reasoning_step = 1
            i = 0

            while i < len(messages):
                message = messages[i]

                # Each AI message starts a new reasoning step
                if isinstance(message, AIMessage):
                    message_content = (
                        message.content if hasattr(message, "content") else str(message)
                    )
                    console.print(
                        Panel(
                            message_content,
                            title=f"🧠 Reasoning Step {reasoning_step}",
                            border_style="yellow",
                            padding=(0, 1),
                        )
                    )

                    # Look for corresponding tool messages after this AI message
                    i += 1
                    while i < len(messages) and isinstance(messages[i], ToolMessage):
                        tool_message = messages[i]
                        console.print("[bold blue]TOOL Result:[/bold blue]")
                        console.print(tool_message.dict())
                        i += 1

                    console.print()  # Add spacing between steps
                    reasoning_step += 1
                else:
                    i += 1

        console.print("[bold green]📊 FINAL ANALYSIS:[/bold green]")
        console.print(
            Panel(analysis["final_answer"], border_style="green", padding=(1, 2))
        )
        console.print(
            "\n[dim]💡 The analysis was performed on data indexed in Elasticsearch for fast querying[/dim]"
        )


@app.command()
def analyze(
    file_path: Annotated[str, typer.Argument(help="Path to the log file to analyze")],
    question: Annotated[
        str,
        typer.Option("--question", "-q", help="Specific question about the logs"),
    ] = "Find any suspicious or malicious activity",
    verbose: Annotated[
        bool, typer.Option("--verbose", "-v", help="Enable verbose logging")
    ] = False,
    es_host: Annotated[
        str, typer.Option("--es-host", help="Elasticsearch host")
    ] = "localhost",
    es_port: Annotated[
        int, typer.Option("--es-port", help="Elasticsearch port")
    ] = 9200,
    keep_index: Annotated[
        bool,
        typer.Option("--keep-index", help="Keep Elasticsearch index after analysis"),
    ] = False,
):

    cli = ForensicsCLI()

    cli.setup_logging(verbose)

    if not Path(file_path).exists():
        console.print(f"[red]❌ File not found: {file_path}[/red]")
        raise typer.Exit(1)

    cli.console.print(
        Panel(
            f"🔍 [bold blue]AI Forensics Agent with Elasticsearch[/bold blue]\n"
            f"File: [bold cyan]{file_path}[/bold cyan]\n"
            f"Question: [bold yellow]{question}[/bold yellow]\n"
            f"Elasticsearch: [bold magenta]{es_host}:{es_port}[/bold magenta]",
            border_style="blue",
        )
    )

    success = cli.analyze_with_progress(file_path, question)

    if success and not keep_index:
        cli.cleanup_elasticsearch_index()
    elif success and keep_index:
        console.print(
            f"[green]📦 Index preserved: {cli.syslog_client.index_name}[/green]"
        )
        console.print(
            "[dim]You can query this index directly or reuse it for additional analysis[/dim]"
        )


if __name__ == "__main__":
    import typer

    typer.run(analyze)
