import os
import json
import time
import threading
from datetime import datetime
from typing import List, Tuple, Optional

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

try:
    from rich.console import Console
    from rich.panel import Panel
    from rich.table import Table
    from rich.prompt import Prompt, Confirm
    from rich.progress_bar import ProgressBar
    from rich.align import Align
    from rich.text import Text
    from rich import box
    from rich.columns import Columns
    from rich.live import Live
    HAS_RICH = True
except ImportError:
    HAS_RICH = False

try:
    import pyfiglet
    HAS_FIGLET = True
except ImportError:
    HAS_FIGLET = False

USER_AGENT = "VeltryxAccGen/2.0"
GAME_ENDPOINTS = {
    "codm": "https://veltryxgen.ai.studio/api/pop/codm",
    "mlbb": "https://veltryxgen.ai.studio/api/pop/mlbb",
    "netflix": "https://veltryxgen.ai.studio/api/pop/netflix",
}
GAME_LABELS = {
    "codm": "Call of Duty: Mobile",
    "mlbb": "Mobile Legends: Bang Bang",
    "netflix": "Netflix",
}
MAX_LINES_PER_WINDOW = 250
WINDOW_SECONDS = 180
RATE_HISTORY_FILE = "veltryx_rate_history.json"
DAILY_CREDITS = 3000
CREDIT_HISTORY_FILE = "veltryx_credits.json"

_history_lock = threading.Lock()
_credit_lock = threading.Lock()

if not HAS_RICH:
    class Console:
        def print(self, *args, **kwargs):
            print(*args)
        def input(self, prompt=""):
            return input(prompt)
    console = Console()
else:
    console = Console()

def _load_history():
    if not os.path.exists(RATE_HISTORY_FILE):
        return []
    try:
        with open(RATE_HISTORY_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        if not isinstance(data, list):
            return []
        history = []
        for item in data:
            if isinstance(item, (list, tuple)) and len(item) == 2:
                ts, count = item
                if isinstance(ts, (int, float)) and isinstance(count, (int, float)):
                    history.append((float(ts), int(count)))
        return history
    except Exception:
        return []

def _save_history(history):
    try:
        with open(RATE_HISTORY_FILE, "w", encoding="utf-8") as f:
            json.dump(history, f)
    except Exception:
        pass

def _prune_history(history, now=None):
    if now is None:
        now = time.time()
    cutoff = now - WINDOW_SECONDS
    return [(ts, c) for ts, c in history if ts > cutoff]

def record_fetch(count):
    now = time.time()
    with _history_lock:
        history = _load_history()
        history.append((now, count))
        history = _prune_history(history, now)
        _save_history(history)

def lines_used_in_window():
    now = time.time()
    with _history_lock:
        history = _load_history()
        history = _prune_history(history, now)
        return sum(c for _, c in history)

def get_reset_time():
    now = time.time()
    with _history_lock:
        history = _load_history()
        history = _prune_history(history, now)
        if not history:
            return now
        oldest_ts = min(ts for ts, _ in history)
        return oldest_ts + WINDOW_SECONDS

def _load_credits():
    if not os.path.exists(CREDIT_HISTORY_FILE):
        return {"date": datetime.now().strftime("%Y-%m-%d"), "used": 0}
    try:
        with open(CREDIT_HISTORY_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        if not isinstance(data, dict):
            return {"date": datetime.now().strftime("%Y-%m-%d"), "used": 0}
        return data
    except Exception:
        return {"date": datetime.now().strftime("%Y-%m-%d"), "used": 0}

def _save_credits(credit_data):
    try:
        with open(CREDIT_HISTORY_FILE, "w", encoding="utf-8") as f:
            json.dump(credit_data, f)
    except Exception:
        pass

def get_credits_used_today():
    today = datetime.now().strftime("%Y-%m-%d")
    with _credit_lock:
        data = _load_credits()
        if data.get("date") != today:
            data = {"date": today, "used": 0}
            _save_credits(data)
        return data.get("used", 0)

def add_credits_used(amount):
    today = datetime.now().strftime("%Y-%m-%d")
    with _credit_lock:
        data = _load_credits()
        if data.get("date") != today:
            data = {"date": today, "used": 0}
        data["used"] = data.get("used", 0) + amount
        _save_credits(data)

def credits_remaining_today():
    used = get_credits_used_today()
    return max(0, DAILY_CREDITS - used)

def create_session(retries=3, backoff_factor=0.5):
    session = requests.Session()
    retry_strategy = Retry(
        total=retries,
        read=retries,
        connect=retries,
        backoff_factor=backoff_factor,
        status_forcelist=[429, 500, 502, 503, 504],
    )
    adapter = HTTPAdapter(max_retries=retry_strategy)
    session.mount("http://", adapter)
    session.mount("https://", adapter)
    session.headers.update({"User-Agent": USER_AGENT})
    return session

def display_banner():
    if HAS_FIGLET:
        ascii_art = pyfiglet.figlet_format("VELTRYX", font="slant")
        banner_text = Text(ascii_art, style="bold cyan")
        console.print(Panel(banner_text, border_style="cyan", box=box.DOUBLE))
        console.print(Panel(Align.center("ACC GENERATOR"), border_style="cyan", box=box.SIMPLE))
    else:
        console.print(Panel(Align.center("VELTRYX ACC GENERATOR"), border_style="cyan", box=box.DOUBLE))

def show_quota():
    used_rate = lines_used_in_window()
    remaining_rate = MAX_LINES_PER_WINDOW - used_rate
    bar_rate = ProgressBar(total=MAX_LINES_PER_WINDOW, completed=used_rate, width=40, style="cyan", complete_style="green")
    console.print(Panel(bar_rate, title="Rate Limit", border_style="cyan"))
    console.print(f"[dim]Rate: {used_rate}/{MAX_LINES_PER_WINDOW} used, {remaining_rate} remaining[/dim]")
    if used_rate > 0:
        reset = get_reset_time()
        wait = reset - time.time()
        if wait > 0:
            mins = wait // 60
            secs = wait % 60
            console.print(f"[dim]Resets in: {int(mins)}m {int(secs)}s[/dim]")
        else:
            console.print("[dim]Window expired, resetting...[/dim]")

    used_credits = get_credits_used_today()
    remaining_credits = credits_remaining_today()
    bar_credits = ProgressBar(total=DAILY_CREDITS, completed=used_credits, width=40, style="yellow", complete_style="green")
    console.print(Panel(bar_credits, title="Daily Credits", border_style="yellow"))
    console.print(f"[dim]Credits: {used_credits}/{DAILY_CREDITS} used, {remaining_credits} remaining[/dim]")

def check_stock(session, game):
    api_url = GAME_ENDPOINTS[game]
    try:
        params = {"count": 0, "format": "json"}
        response = session.get(api_url, params=params, timeout=15)
        response.raise_for_status()
        data = response.json()
        lines_remaining = data.get("linesRemaining", "N/A")
        total_popped = data.get("totalPopped", "N/A")
        status = data.get("status", "unknown")
        console.print(f"[bold cyan]Stock for {GAME_LABELS[game]}[/bold cyan]")
        console.print(f"[green]Lines remaining: {lines_remaining}[/green]")
        console.print(f"[yellow]Total processed: {total_popped}[/yellow]")
        if status == "empty":
            console.print("[red]Queue is empty![/red]")
    except requests.exceptions.RequestException as e:
        console.print(f"[red]Error checking stock: {e}[/red]")
    except Exception as e:
        console.print(f"[red]Unexpected error: {e}[/red]")

def check_all_stock(session):
    console.print("[bold cyan]Checking stock for all services...[/bold cyan]")
    for game in GAME_ENDPOINTS:
        check_stock(session, game)
        console.print()

def fetch_lines(amount, session, api_url, game):
    if amount <= 0:
        console.print("[yellow]Amount must be positive.[/yellow]")
        return []

    used_rate = lines_used_in_window()
    if used_rate + amount > MAX_LINES_PER_WINDOW:
        remaining = MAX_LINES_PER_WINDOW - used_rate
        reset = get_reset_time()
        wait = reset - time.time()
        wait_min = wait / 60
        console.print(f"[red]✗ Rate limit exceeded! You can fetch at most {remaining} more line(s).[/red]")
        console.print(f"[yellow]Wait {wait_min:.1f} minutes before retrying.[/yellow]")
        return []

    used_credits = get_credits_used_today()
    if used_credits + amount > DAILY_CREDITS:
        remaining_credits = DAILY_CREDITS - used_credits
        console.print(f"[red]✗ Daily credit limit exceeded! You have {remaining_credits} credits left today.[/red]")
        console.print("[yellow]Come back tomorrow for more credits.[/yellow]")
        return []

    if HAS_RICH:
        with console.status(f"[bold cyan]Requesting {amount} line(s) for {GAME_LABELS[game]}...[/bold cyan]", spinner="dots"):
            lines = _fetch_and_parse(amount, session, api_url)
    else:
        print(f"[*] Requesting {amount} line(s)...")
        lines = _fetch_and_parse(amount, session, api_url)

    if not lines:
        return []

    record_fetch(len(lines))
    add_credits_used(len(lines))

    if HAS_RICH:
        table = Table(title=f"Fetched {len(lines)} Line(s) for {GAME_LABELS[game]}", border_style="cyan", header_style="bold magenta", box=box.SIMPLE_HEAVY)
        table.add_column("#", style="dim", width=4)
        table.add_column("Line", style="white")
        for idx, line in enumerate(lines, 1):
            table.add_row(str(idx), line)
        console.print(table)
    else:
        print(f"[+] Fetched {len(lines)} line(s)")

    save_to_file(game, lines)
    return lines

def _fetch_and_parse(amount, session, api_url):
    try:
        params = {"count": amount, "format": "json"}
        response = session.get(api_url, params=params, timeout=15)
        response.raise_for_status()
        data = response.json()

        if data.get("status") == "empty" or (not data.get("line") and not data.get("lines")):
            console.print("[yellow]Queue is empty![/yellow]")
            return []

        lines = data.get("lines", [])
        if not lines and data.get("line"):
            lines = [data.get("line")]

        remaining = data.get("linesRemaining", 0)
        total_popped = data.get("totalPopped", 0)
        console.print(f"[blue]* Remaining on server: {remaining}[/blue]")
        console.print(f"[blue]* Total processed: {total_popped}[/blue]")
        return lines

    except requests.exceptions.Timeout:
        console.print("[red]✗ Request timed out.[/red]")
        return []
    except requests.exceptions.ConnectionError:
        console.print("[red]✗ Connection error.[/red]")
        return []
    except requests.exceptions.HTTPError as e:
        console.print(f"[red]✗ HTTP error: {e}[/red]")
        return []
    except Exception as e:
        console.print(f"[red]✗ Unexpected error: {e}[/red]")
        return []

def save_to_file(game, lines):
    filename = f"result_{game}.txt"
    try:
        with open(filename, "a", encoding="utf-8") as f:
            for line in lines:
                f.write(line + "\n")
        console.print(f"[green]✓ Saved {len(lines)} line(s) to {filename}[/green]")
    except Exception as e:
        console.print(f"[red]✗ Failed to save: {e}[/red]")

def count_saved_files():
    files = {
        "codm": "result_codm.txt",
        "mlbb": "result_mlbb.txt",
        "netflix": "result_netflix.txt",
    }
    counts = {}
    for key, fname in files.items():
        if os.path.exists(fname):
            with open(fname, "r", encoding="utf-8") as f:
                counts[key] = sum(1 for _ in f)
        else:
            counts[key] = 0
    return counts

def view_saved_counts():
    counts = count_saved_files()
    table = Table(title="Saved Accounts Count", border_style="cyan", header_style="bold magenta", box=box.SIMPLE_HEAVY)
    table.add_column("Service", style="bold cyan")
    table.add_column("Saved Lines", style="white")
    for key, count in counts.items():
        table.add_row(GAME_LABELS[key], str(count))
    console.print(table)

def select_game():
    while True:
        console.print("\n[bold cyan]Select Service[/bold cyan]")
        console.print("  [1] Call of Duty: Mobile")
        console.print("  [2] Mobile Legends: Bang Bang")
        console.print("  [3] Netflix")
        choice = Prompt.ask("[bold yellow]Choice[/bold yellow]", choices=["1", "2", "3", "q"], default="1").strip().lower()
        if choice == 'q':
            return None
        if choice == '1':
            return 'codm'
        if choice == '2':
            return 'mlbb'
        if choice == '3':
            return 'netflix'

def main_menu(session):
    while True:
        console.clear()
        display_banner()
        show_quota()
        console.print()
        console.print("[bold]Main Menu[/bold]")
        console.print("  [1] Generate Accounts")
        console.print("  [2] Check Stock")
        console.print("  [3] View Saved Count")
        console.print("  [4] Exit")
        choice = Prompt.ask("[bold yellow]Option[/bold yellow]", choices=["1", "2", "3", "4"], default="1").strip()
        if choice == '4':
            console.print("[cyan]Goodbye![/cyan]")
            break
        elif choice == '1':
            game = select_game()
            if game is None:
                continue
            while True:
                console.clear()
                display_banner()
                show_quota()
                console.print()
                console.print(f"[bold cyan]Selected Service: {GAME_LABELS[game]}[/bold cyan]")
                try:
                    user_input = Prompt.ask("[bold yellow]Amount of lines[/bold yellow] (or 'q' to quit)").strip()
                except (KeyboardInterrupt, EOFError):
                    console.print("\n[yellow]Interrupted. Exiting...[/yellow]")
                    return
                if user_input.lower() in ('q', 'quit', 'exit'):
                    break
                if not user_input.isdigit() or int(user_input) <= 0:
                    console.print("[yellow]Please enter a positive number.[/yellow]")
                    continue
                amount = int(user_input)
                api_url = GAME_ENDPOINTS[game]
                fetch_lines(amount, session, api_url, game)
                again = Confirm.ask("[bold yellow]Fetch more?[/bold yellow]", default=True)
                if not again:
                    break
        elif choice == '2':
            console.clear()
            display_banner()
            show_quota()
            console.print()
            console.print("[bold]Check Stock[/bold]")
            console.print("  [1] Single Service")
            console.print("  [2] All Services")
            sub = Prompt.ask("[bold yellow]Option[/bold yellow]", choices=["1", "2"], default="1").strip()
            if sub == '1':
                game = select_game()
                if game:
                    check_stock(session, game)
            else:
                check_all_stock(session)
            input("Press Enter to continue...")
        elif choice == '3':
            console.clear()
            display_banner()
            show_quota()
            console.print()
            view_saved_counts()
            input("Press Enter to continue...")

if __name__ == "__main__":
    session = create_session()
    try:
        main_menu(session)
    except KeyboardInterrupt:
        console.print("\n[yellow]Interrupted. Exiting...[/yellow]")
    except Exception:
        console.print("[red]Unexpected fatal error.[/red]")
