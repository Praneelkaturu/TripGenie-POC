from contextlib import contextmanager
from datetime import datetime
from typing import Iterable, Optional

from rich.console import Console
from rich.panel import Panel
from rich.progress import Progress, SpinnerColumn, TextColumn
from rich.table import Table
from rich.text import Text

from core.schemas import Recommendation, TripRequest, WeatherReport


console = Console()


def show_banner(data_mode: str, searches_left: int) -> None:
    title = "[bold cyan]TRIPGENIE AI[/bold cyan]"
    details = f"Mode: {data_mode.upper()}\nSearches remaining: {searches_left}"

    if data_mode.lower() == "mock":
        details += "\n\n[bold yellow]SAMPLE DATA[/bold yellow]"

    console.print(Panel(details, title=title, expand=False))


@contextmanager
def progress(steps: list[str]):
    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        console=console,
    ) as task_progress:
        task_ids = [
            task_progress.add_task(step, total=None)
            for step in steps
        ]
        try:
            yield task_progress
        finally:
            for task_id in task_ids:
                task_progress.stop_task(task_id)



def show_trip_summary(req: TripRequest) -> None:
    table = Table(title="Trip Summary", show_header=False)
    table.add_column("Field", style="cyan")
    table.add_column("Value")

    table.add_row("Route", f"{req.origin_iata} → {req.destination_iata}")
    table.add_row("Departure", req.start_date.strftime("%d-%m-%Y"))
    table.add_row("Return", req.end_date.strftime("%d-%m-%Y"))
    table.add_row("Duration", f"{req.nights} nights")
    table.add_row("Adults", str(req.adults))
    table.add_row("Rooms", str(req.rooms))
    table.add_row("Cabin", str(req.cabin_class.value))
    table.add_row("Flight budget", f"INR {req.flight_budget_inr:,}")
    table.add_row("Hotel budget", f"INR {req.hotel_budget_inr:,}")

    if req.total_limit_inr is not None:
        table.add_row("Total limit", f"INR {req.total_limit_inr:,}")

    console.print(table)


def show_weather(
    r: Optional[WeatherReport],
    warnings: list[str],
) -> None:
    if r is None:
        console.print("[yellow]Weather information unavailable.[/yellow]")
        show_warnings(warnings)
        return

    table = Table(title="Weather Information", show_header=False)
    table.add_column("Metric", style="cyan")
    table.add_column("Value")

    table.add_row("Minimum temperature", f"{r.temp_min_c:.1f} °C")
    table.add_row("Maximum temperature", f"{r.temp_max_c:.1f} °C")
    table.add_row("Rain", f"{r.rain_mm_per_day:.1f} mm/day")
    table.add_row("Suitability score", f"{r.suitability_score}/100")
    table.add_row("Confidence", r.confidence.upper())

    if r.kind == "climate_estimate":
        console.print(
            "[yellow]Estimate from past years, not a forecast[/yellow]"
        )

    console.print(table)

    if r.advice_text:
        console.print(r.advice_text)

    show_warnings(warnings)


def show_recommendations(
    recs: list[Recommendation],
    now: datetime,
) -> None:
    table = Table(title="Trip Recommendations")
    table.add_column("Rank", justify="right")
    table.add_column("Label")
    table.add_column("Flight")
    table.add_column("Hotel")
    table.add_column("Total", justify="right")
    table.add_column("Checked at")
    table.add_column("Status")

    for rec in recs:
        flight = rec.combination.flight
        hotel = rec.combination.hotel

        checked_at = max(flight.checked_at, hotel.checked_at)
        stale = (
            flight.status.value == "stale"
            or hotel.status.value == "stale"
        )

        label = rec.label.value.replace("_", " ").title()

        table.add_row(
            str(rec.position),
            label,
            ", ".join(flight.airlines),
            hotel.name,
            f"INR {rec.combination.total_inr:,}",
            checked_at.strftime("%d-%m-%Y %H:%M"),
            "Price may have changed" if stale else "Current",
        )

    console.print(table)
    console.print(f"[dim]Checked at: {now.strftime('%d-%m-%Y %H:%M:%S')}[/dim]")


def show_explanation_stream(chunks: Iterable[str]) -> None:
    for chunk in chunks:
        console.print(chunk, end="")
    console.print()


def show_warnings(warnings: list[str]) -> None:
    if not warnings:
        return

    console.print("[bold yellow]Warnings[/bold yellow]")
    for warning in warnings:
        console.print(f"[yellow]• {warning}[/yellow]")


def show_history(rows: list[dict]) -> None:
    table = Table(title="Trip History")
    table.add_column("Date")
    table.add_column("Route")
    table.add_column("Status")
    table.add_column("Total", justify="right")

    for row in rows:
        table.add_row(
            str(row.get("date", "Unknown")),
            str(row.get("route", "Unknown")),
            str(row.get("status", "Unknown")),
            (
                f"INR {row['total_inr']:,}"
                if row.get("total_inr") is not None
                else "Unknown"
            ),
        )

    console.print(table)


def show_usage(used: int, limit: int = 250) -> None:
    remaining = max(0, limit - used)
    console.print(
        Panel(
            f"Used: {used}/{limit}\nRemaining: {remaining}",
            title="API Search Usage",
            expand=False,
        )
    )
