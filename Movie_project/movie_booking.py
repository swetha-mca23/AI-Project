from __future__ import annotations

import json
import os
import sqlite3
from contextlib import closing
from pathlib import Path
from typing import Any

from groq import Groq

MODEL_NAME = "qwen/qwen3.8-27b"
SYSTEM_PROMPT = """You are a helpful movie-ticket support assistant.
Use the lookup_ticket tool whenever an answer needs information about a ticket.
Never guess ticket details. If the user has not provided a ticket ID, ask for it.
If the ticket lookup returns no match, say so plainly. When the customer name is
provided, the lookup checks it against the ticket before returning details.
Only answer general questions about movie bookings. The available system does
not support ticket cancellation or changes, so do not claim to perform them.
Keep replies concise and do not expose information beyond the returned ticket."""

TICKET_TOOL: dict[str, Any] = {
    "type": "function",
    "function": {
        "name": "lookup_ticket",
        "description": "Read movie and customer details for one ticket ID.",
        "parameters": {
            "type": "object",
            "properties": {
                "ticket_id": {
                    "type": "string",
                    "description": "Ticket identifier, for example T101.",
                },
                "customer_name": {
                    "type": "string",
                    "description": "Optional customer name used to verify the ticket owner.",
                },
            },
            "required": ["ticket_id"],
            "additionalProperties": False,
        },
    },
}


def get_database_path() -> Path:
    configured_path = os.getenv("MOVIE_DB_PATH")
    if configured_path:
        return Path(configured_path).expanduser()

    project_database = Path(__file__).with_name("movie_booking.db")
    if project_database.is_file():
        return project_database

    supplied_database = Path.home() / "Downloads" / "movie_booking.db"
    if supplied_database.is_file():
        return supplied_database

    return project_database


def _validated_booking(
    ticket_id: str,
    movie_name: str,
    customer_name: str,
    show_time: str | None,
    seat_number: str | None,
    ticket_price: float | None,
) -> tuple[str, str, str, str | None, str | None, float | None]:
    normalized_ticket_id = ticket_id.strip()
    normalized_movie_name = movie_name.strip()
    normalized_customer_name = customer_name.strip()
    if not normalized_ticket_id:
        raise ValueError("A ticket ID is required.")
    if not normalized_movie_name:
        raise ValueError("A movie name is required.")
    if not normalized_customer_name:
        raise ValueError("A customer name is required.")
    if ticket_price is not None and ticket_price < 0:
        raise ValueError("Ticket price cannot be negative.")

    return (
        normalized_ticket_id,
        normalized_movie_name,
        normalized_customer_name,
        show_time.strip() if show_time and show_time.strip() else None,
        seat_number.strip() if seat_number and seat_number.strip() else None,
        ticket_price,
    )


def initialize_database(database_path: str | Path) -> None:
    try:
        with closing(sqlite3.connect(database_path)) as connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS tickets (
                    ticket_id TEXT PRIMARY KEY,
                    movie_name TEXT NOT NULL,
                    customer_name TEXT NOT NULL,
                    show_time TEXT,
                    seat_number TEXT,
                    ticket_price REAL
                )
                """
            )
            connection.execute(
                """
                CREATE UNIQUE INDEX IF NOT EXISTS tickets_ticket_id_nocase
                ON tickets(ticket_id COLLATE NOCASE)
                """
            )
            connection.commit()
    except sqlite3.Error as error:
        raise RuntimeError(f"Unable to initialize the movie booking database: {error}") from error


def list_bookings(database_path: str | Path) -> list[dict[str, Any]]:
    initialize_database(database_path)
    try:
        with closing(sqlite3.connect(database_path)) as connection:
            connection.row_factory = sqlite3.Row
            rows = connection.execute(
                """
                SELECT ticket_id, movie_name, customer_name, show_time,
                       seat_number, ticket_price
                FROM tickets
                ORDER BY ticket_id COLLATE NOCASE
                """
            ).fetchall()
    except sqlite3.Error as error:
        raise RuntimeError(f"Unable to read the movie booking database: {error}") from error
    return [dict(row) for row in rows]


def create_booking(
    database_path: str | Path,
    ticket_id: str,
    movie_name: str,
    customer_name: str,
    show_time: str | None = None,
    seat_number: str | None = None,
    ticket_price: float | None = None,
) -> None:
    booking = _validated_booking(
        ticket_id, movie_name, customer_name, show_time, seat_number, ticket_price
    )
    initialize_database(database_path)
    try:
        with closing(sqlite3.connect(database_path)) as connection:
            connection.execute(
                """
                INSERT INTO tickets (
                    ticket_id, movie_name, customer_name, show_time,
                    seat_number, ticket_price
                )
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                booking,
            )
            connection.commit()
    except sqlite3.IntegrityError as error:
        raise ValueError(f"A booking with ticket ID {booking[0]} already exists.") from error
    except sqlite3.Error as error:
        raise RuntimeError(f"Unable to create the movie booking: {error}") from error


def update_booking(
    database_path: str | Path,
    ticket_id: str,
    movie_name: str,
    customer_name: str,
    show_time: str | None = None,
    seat_number: str | None = None,
    ticket_price: float | None = None,
) -> bool:
    booking = _validated_booking(
        ticket_id, movie_name, customer_name, show_time, seat_number, ticket_price
    )
    initialize_database(database_path)
    try:
        with closing(sqlite3.connect(database_path)) as connection:
            cursor = connection.execute(
                """
                UPDATE tickets
                SET movie_name = ?, customer_name = ?, show_time = ?,
                    seat_number = ?, ticket_price = ?
                WHERE ticket_id = ? COLLATE NOCASE
                """,
                (*booking[1:], booking[0]),
            )
            connection.commit()
    except sqlite3.Error as error:
        raise RuntimeError(f"Unable to update the movie booking: {error}") from error
    return cursor.rowcount > 0


def delete_booking(database_path: str | Path, ticket_id: str) -> bool:
    normalized_ticket_id = ticket_id.strip()
    if not normalized_ticket_id:
        raise ValueError("A ticket ID is required.")
    initialize_database(database_path)
    try:
        with closing(sqlite3.connect(database_path)) as connection:
            cursor = connection.execute(
                "DELETE FROM tickets WHERE ticket_id = ? COLLATE NOCASE",
                (normalized_ticket_id,),
            )
            connection.commit()
    except sqlite3.Error as error:
        raise RuntimeError(f"Unable to delete the movie booking: {error}") from error
    return cursor.rowcount > 0


def lookup_ticket(
    database_path: str | Path,
    ticket_id: str,
    customer_name: str | None = None,
) -> dict[str, Any] | None:
    normalized_ticket_id = ticket_id.strip()
    if not normalized_ticket_id:
        raise ValueError("A ticket ID is required.")

    path = Path(database_path).expanduser().resolve()
    database_uri = f"{path.as_uri()}?mode=ro"
    try:
        with closing(sqlite3.connect(database_uri, uri=True)) as connection:
            connection.row_factory = sqlite3.Row
            row = connection.execute(
                """
                SELECT ticket_id, movie_name, customer_name, show_time,
                       seat_number, ticket_price
                FROM tickets
                WHERE ticket_id = ? COLLATE NOCASE
                """,
                (normalized_ticket_id,),
            ).fetchone()
    except sqlite3.Error as error:
        raise RuntimeError(f"Unable to read the movie booking database: {error}") from error

    if row is None:
        return None

    ticket = dict(row)
    if customer_name and ticket["customer_name"].strip().casefold() != customer_name.strip().casefold():
        return None
    return ticket


def _tool_arguments(arguments: str) -> dict[str, str]:
    try:
        parsed_arguments = json.loads(arguments)
    except json.JSONDecodeError as error:
        raise ValueError("The model returned invalid ticket lookup arguments.") from error

    if not isinstance(parsed_arguments, dict):
        raise ValueError("The model returned invalid ticket lookup arguments.")
    ticket_id = parsed_arguments.get("ticket_id")
    customer_name = parsed_arguments.get("customer_name")
    if not isinstance(ticket_id, str) or (
        customer_name is not None and not isinstance(customer_name, str)
    ):
        raise ValueError("The model returned invalid ticket lookup arguments.")

    result = {"ticket_id": ticket_id}
    if customer_name is not None:
        result["customer_name"] = customer_name
    return result


def answer_question(
    client: Groq,
    model: str,
    database_path: str | Path,
    user_message: str,
    history: list[dict[str, str]],
) -> str:
    messages: list[dict[str, Any]] = [
        {"role": "system", "content": SYSTEM_PROMPT},
        *history,
        {"role": "user", "content": user_message},
    ]
    response = client.chat.completions.create(
        model=model,
        messages=messages,
        tools=[TICKET_TOOL],
        tool_choice="auto",
        temperature=0.2,
    )
    assistant_message = response.choices[0].message
    if not assistant_message.tool_calls:
        if not assistant_message.content:
            raise RuntimeError("The AI returned an empty response.")
        return assistant_message.content

    messages.append(assistant_message.model_dump(exclude_none=True))
    for tool_call in assistant_message.tool_calls:
        if tool_call.function.name != "lookup_ticket":
            raise RuntimeError(f"The AI requested an unsupported tool: {tool_call.function.name}")

        arguments = _tool_arguments(tool_call.function.arguments)
        ticket = lookup_ticket(
            database_path,
            arguments["ticket_id"],
            arguments.get("customer_name"),
        )
        messages.append(
            {
                "role": "tool",
                "tool_call_id": tool_call.id,
                "content": json.dumps({"ticket": ticket}),
            }
        )

    final_response = client.chat.completions.create(
        model=model,
        messages=messages,
        temperature=0.2,
    )
    final_content = final_response.choices[0].message.content
    if not final_content:
        raise RuntimeError("The AI returned an empty response.")
    return final_content


def create_client(api_key: str) -> Groq:
    return Groq(api_key=api_key, timeout=30.0, max_retries=2)


def get_model_name() -> str:
    return os.getenv("GROQ_MODEL", MODEL_NAME)
