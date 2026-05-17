import sys
import typer

from orbliss.shell import start_shell
from orbliss.storage import initialize_orbliss
from orbliss.aws import (
    setup_aws,
    logout_aws
)

app = typer.Typer()

aws_app = typer.Typer()

app.add_typer(aws_app, name="aws")

@app.command()
def init():
    initialize_orbliss()

@aws_app.command("setup")
def aws_setup():
    setup_aws()

@aws_app.command("logout")
def aws_logout():
    logout_aws()

def main():
    if len(sys.argv) == 1:
        start_shell()
    else:
        app()

if __name__ == "__main__":
    main()