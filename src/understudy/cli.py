"""The understudy command line. Every command is listed here; its code is in commands/."""

import typer

from understudy.commands.agent import agent_command, ingest_command
from understudy.commands.calls import import_command, review_command
from understudy.commands.data import (
    check_command,
    curate_command,
    generate_command,
    teach_command,
    train_command,
)
from understudy.commands.demo import demo_export
from understudy.commands.improve import improve_command
from understudy.commands.mining import mine_command
from understudy.commands.router import replay_command, serve
from understudy.commands.scan import scan_command
from understudy.commands.scoring import (
    eval_command,
    freeze_exam_command,
    gate_command,
    report_command,
)

app = typer.Typer(help="Train a small model to replace a big one on one narrow job.")

DATA = "1. Make training data, then train"
SCORING = "2. Judge a model"
SERVING = "3. Serve traffic"
LOOP = "4. Learn from real traffic"

app.command("generate", rich_help_panel=DATA)(generate_command)
app.command("teach", rich_help_panel=DATA)(teach_command)
app.command("check", rich_help_panel=DATA)(check_command)
app.command("curate", rich_help_panel=DATA)(curate_command)
app.command("train", rich_help_panel=DATA)(train_command)

app.command("eval", rich_help_panel=SCORING)(eval_command)
app.command("report", rich_help_panel=SCORING)(report_command)
app.command("gate", rich_help_panel=SCORING)(gate_command)
app.command("freeze-exam", rich_help_panel=SCORING)(freeze_exam_command)

app.command("serve", rich_help_panel=SERVING)(serve)
app.command("replay", rich_help_panel=SERVING)(replay_command)
app.command("demo-export", rich_help_panel=SERVING)(demo_export)

app.command("import", rich_help_panel=LOOP)(import_command)
app.command("scan", rich_help_panel=LOOP)(scan_command)
app.command("review", rich_help_panel=LOOP)(review_command)
app.command("agent", rich_help_panel=LOOP)(agent_command)
app.command("ingest", rich_help_panel=LOOP)(ingest_command)
app.command("mine", rich_help_panel=LOOP)(mine_command)
app.command("improve", rich_help_panel=LOOP)(improve_command)
