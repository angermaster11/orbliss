from pathlib import Path
import configparser

import boto3

from rich.console import Console
from rich.prompt import Prompt

console = Console()

AWS_DIR = Path.home() / ".aws"

def setup_aws():
    access_key = Prompt.ask("AWS Access Key ID")
    secret_key = Prompt.ask("AWS Secret Access Key")
    region = Prompt.ask(
        "Default Region",
        default="ap-south-1"
    )

    AWS_DIR.mkdir(exist_ok=True)

    credentials_path = AWS_DIR / "credentials"
    config_path = AWS_DIR / "config"

    credentials = configparser.ConfigParser()

    credentials["default"] = {
        "aws_access_key_id": access_key,
        "aws_secret_access_key": secret_key
    }

    with open(credentials_path, "w") as f:
        credentials.write(f)

    config = configparser.ConfigParser()

    config["default"] = {
        "region": region,
        "output": "json"
    }

    with open(config_path, "w") as f:
        config.write(f)

    console.print(
        "\n[bold green]✓ AWS credentials saved[/bold green]"
    )

    check_aws_status()

def check_aws_status():
    try:
        sts = boto3.client("sts")

        identity = sts.get_caller_identity()

        console.print(
            "\n[bold green]✓ AWS Connected[/bold green]"
        )

        console.print(
            f"[cyan]Account:[/cyan] {identity['Account']}"
        )

        console.print(
            f"[cyan]ARN:[/cyan] {identity['Arn']}"
        )

    except Exception as e:
        console.print(
            "\n[bold red]AWS Not Connected[/bold red]"
        )

        console.print(f"[red]{e}[/red]")

def logout_aws():
    credentials_path = AWS_DIR / "credentials"
    config_path = AWS_DIR / "config"

    if credentials_path.exists():
        credentials_path.unlink()

    if config_path.exists():
        config_path.unlink()

    console.print(
        "\n[bold green]✓ AWS Logged Out[/bold green]"
    )