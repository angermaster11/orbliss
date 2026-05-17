from openai import OpenAI
from rich.console import Console
import threading
import itertools
import time
import sys

from ..storage import load_config

console = Console()

client = None


def get_client():
    global client

    if client is None:
        config = load_config()

        if not config:
            raise Exception(
                "Orbliss not initialized. Run 'orbliss init' first."
            )

        client = OpenAI(
            api_key=config.get("openai_api_key"),
            base_url=config.get("openai_api_url"),
        )

    return client


def spinner(stop_event):
    for frame in itertools.cycle(
        ["::", ":::", "::::", ":::::"]
    ):
        if stop_event.is_set():
            break

        sys.stdout.write(
            f"\rOrbliss Thinking {frame}"
        )

        sys.stdout.flush()

        time.sleep(0.2)

    sys.stdout.write("\r" + " " * 50 + "\r")
    sys.stdout.flush()


def stream_response(messages):
    client = get_client()

    stop_event = threading.Event()

    spinner_thread = threading.Thread(
        target=spinner,
        args=(stop_event,),
        daemon=True
    )

    spinner_thread.start()

    full_response = ""

    try:
        stream = client.chat.completions.create(
            model="gpt-4.1-mini",
            messages=messages,
            stream=True,
            max_completion_tokens=200
        )

        first_chunk = True

        for chunk in stream:

            if not chunk.choices:
                continue

            delta = chunk.choices[0].delta

            if not delta:
                continue

            content = getattr(delta, "content", None)

            if not content:
                continue

            if first_chunk:
                stop_event.set()
                first_chunk = False
                print("\r", end="")

            print(content, end="", flush=True)

            full_response += content

        print()

        return full_response

    except Exception as e:
        stop_event.set()

        console.print(
            f"\n[bold red]LLM Error:[/bold red] {str(e)}"
        )

        return None