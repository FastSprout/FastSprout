"""Find a failing pod in a read-only table with Vim keys.

Install `fastsprout[tui,testing-data]`.
Run `python pods.py`, press `/`, type `worker` and press Enter.
Press Enter again for details. Run `python pods.py pods` to print alerts.
The snapshot lives in temporary SQLite.

Run: python pods.py pods
"""

import asyncio

from fastsprout.actions import DataS
from fastsprout.boot import Boot
from fastsprout.core import BaseSchema, Field, ReadField
from fastsprout.data.backend.sql import SQLEntity, SQLField
from fastsprout.interfaces.cli import CLI, cli
from fastsprout.interfaces.common import Console
from fastsprout.interfaces.tui import (
    TUI,
    ComposeResult,
    DataTable,
    Text,
    TUIApp,
    View,
)
from fastsprout.modular import Facade, Module
from fastsprout.testing.data import TestSQLite


class PodEntity(SQLEntity[int]):
    id: ReadField[int] = SQLField(primary_key=True)
    namespace: Field[str]
    name: Field[str]
    ready: Field[str]
    status: Field[str]
    restarts: Field[int]
    node: Field[str]


class AlertSchema(BaseSchema):
    name: str
    status: str
    restarts: int


class PodsService(DataS[PodEntity]):
    @cli
    async def alerts(self) -> list[AlertSchema]:
        """Show pods that are not running."""
        return [
            AlertSchema(name=pod.name, status=pod.status, restarts=pod.restarts)
            for pod in (await self.list()).items
            if pod.status != "Running"
        ]


class ClusterFacade(Facade):
    pods: PodsService

    @classmethod
    def __help__(cls) -> str:
        return "Browse the local pod snapshot or list pods that need attention."


class PodBrowser(View):
    def compose(self) -> ComposeResult:
        pods = self.get(ClusterFacade).pods
        yield pods.list
        yield pods.get


class ClusterApp(TUIApp):
    TITLE = "Pods"
    CSS = """
    Screen, DataTable { background: #0c111b; color: #a4d5ff; }
    Header, Footer, #history, #prompt, .details { display: none; }
    #status { dock: top; height: 3; margin: 0 1; color: #d7e3ef; }
    Records, Records:focus-within {
        border: solid #6985ac; border-title-color: #9cdeff; border-title-align: center;
    }
    Records .controls { color: #a4bad2; }
    DataTable > .datatable--header { background: #0c111b; color: #f0f3fa; text-style: bold; }
    DataTable:focus > .datatable--cursor { background: #89d3ff; color: #07121e; }
    Detail VerticalScroll { border: solid #6985ac; padding: 0 1; }
    """

    async def on_ready(self) -> None:
        table = self.query_one(DataTable)
        table.cursor_type = "row"
        assert self.view is not None
        alerts = await self.view.get(ClusterFacade).pods.alerts()
        self.query_one(
            "Records"
        ).border_title = f" pods(all)[{table.row_count}] "
        self.status.update(
            "[#85ceff]Context:[/] [bold #ffc477]read-only[/]  [#85ceff]<j/k>[/] Move     [#85ceff]<enter>[/] Describe\n"
            f"[#85ceff]Alerts: [/] {len(alerts):<11} [#85ceff]</>[/]   Search   [#85ceff]<n/N>[/]   Next/Prev\n"
            "[#85ceff]Source: [/] snapshot    [#85ceff]<?>[/]   Actions  [#85ceff]<ctrl-q>[/] Quit"
        )
        self.fit_columns()

    def on_resize(self) -> None:
        self.call_after_refresh(self.fit_columns)

    def fit_columns(self) -> None:
        for table in self.screen_stack[0].query(DataTable):
            columns = table.ordered_columns
            if columns:
                available = (
                    self.size.width - 6 - sum(c.content_width for c in columns)
                )
                table.cell_padding = max(1, available // (2 * len(columns)))

    def on_data_table_row_highlighted(self) -> None:
        table = self.query_one(DataTable)
        for column in table.ordered_columns:
            if column.label.plain == "status":
                for status in table.get_column(column.key):
                    status.style = (
                        "bold #ff857a"
                        if status.plain != "Running"
                        else "#76dfbf"
                    )

    def render_result(self, value: object) -> Text:
        result = Text()
        if not isinstance(value, dict):
            return result
        result.append(
            f"Describe({value['namespace']}/{value['name']})", "bold #9cdeff"
        )
        result.append("  |  Esc Back\n\n", "#b6c8dd")
        for field in ("name", "namespace", "node"):
            result.append(f"{field.title():<16}", "#9cdeff")
            result.append(f"{value[field]}\n")
        result.append("\nContainer\n", "bold")
        for field in ("ready", "status", "restarts"):
            result.append(f"  {field.title():<14}", "#9cdeff")
            result.append(f"{value[field]}\n")
        result.append("\nEvents\n", "bold")
        if value["status"] == "CrashLoopBackOff":
            result.append("  Warning   BackOff    ", "bold #ff857a")
            result.append("Restart delayed after repeated container exits.")
        else:
            result.append("  Normal    Started    ", "#76dfbf")
            result.append("Container is running.")
        return result


async def main() -> None:
    async with TestSQLite(PodEntity):
        snapshot = PodsService()
        for pod_id, name, namespace, status, restarts, node in (
            (1, "api", "store", "Running", 0, "node-02"),
            (2, "worker", "store", "CrashLoopBackOff", 7, "node-03"),
            (3, "metrics", "ops", "Running", 1, "node-01"),
            (4, "checkout", "store", "Running", 0, "node-02"),
            (5, "postgres", "store", "Running", 0, "node-03"),
            (6, "redis", "store", "Running", 0, "node-01"),
            (7, "gateway", "edge", "Running", 0, "node-02"),
            (8, "collector", "ops", "Running", 2, "node-03"),
            (9, "scheduler", "ops", "Running", 0, "node-01"),
            (10, "dns", "system", "Running", 0, "node-02"),
        ):
            await snapshot.create(
                snapshot.create_schema(
                    id=pod_id,
                    name=name,
                    namespace=namespace,
                    ready="1/1" if status == "Running" else "0/1",
                    status=status,
                    restarts=restarts,
                    node=node,
                )
            )
        terminal = Console(CLI(), TUI(PodBrowser, app=ClusterApp, vim=True))
        terminal.include(Module(ClusterFacade))
        await Boot(terminal).run()


if __name__ == "__main__":
    asyncio.run(main())
