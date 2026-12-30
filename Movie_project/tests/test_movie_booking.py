import sqlite3
import tempfile
import unittest
from pathlib import Path

from movie_booking import (
    create_booking,
    delete_booking,
    list_bookings,
    lookup_ticket,
    update_booking,
)


class LookupTicketTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.database_path = Path(self.temporary_directory.name) / "movie_booking.db"
        with sqlite3.connect(self.database_path) as connection:
            connection.execute(
                """
                CREATE TABLE tickets (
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
                "INSERT INTO tickets VALUES (?, ?, ?, ?, ?, ?)",
                ("T101", "Leo", "Arun", "10:30 AM", "A1", 180.0),
            )

    def tearDown(self) -> None:
        self.temporary_directory.cleanup()

    def test_ticket_id_lookup_is_case_insensitive(self) -> None:
        ticket = lookup_ticket(self.database_path, " t101 ")

        self.assertIsNotNone(ticket)
        self.assertEqual(ticket["movie_name"], "Leo")
        self.assertEqual(ticket["ticket_price"], 180.0)

    def test_customer_name_can_verify_ticket_owner(self) -> None:
        self.assertIsNotNone(lookup_ticket(self.database_path, "T101", "arun"))
        self.assertIsNone(lookup_ticket(self.database_path, "T101", "Priya"))

    def test_unknown_ticket_returns_no_match(self) -> None:
        self.assertIsNone(lookup_ticket(self.database_path, "T999"))

    def test_create_booking_persists_booking_to_database(self) -> None:
        create_booking(
            self.database_path,
            "T102",
            "Dune",
            "Meera",
            "7:00 PM",
            "B2",
            250.0,
        )

        self.assertEqual(lookup_ticket(self.database_path, "T102")["movie_name"], "Dune")

    def test_create_booking_rejects_duplicate_ticket_id(self) -> None:
        with self.assertRaisesRegex(ValueError, "already exists"):
            create_booking(self.database_path, "T101", "Dune", "Meera")

    def test_update_booking_changes_existing_row(self) -> None:
        updated = update_booking(
            self.database_path,
            "T101",
            "Dune",
            "Meera",
            "7:00 PM",
            "B2",
            250.0,
        )

        self.assertTrue(updated)
        ticket = lookup_ticket(self.database_path, "T101")
        self.assertEqual(ticket["movie_name"], "Dune")
        self.assertEqual(ticket["seat_number"], "B2")

    def test_update_and_delete_return_false_for_unknown_ticket(self) -> None:
        self.assertFalse(
            update_booking(self.database_path, "T999", "Dune", "Meera")
        )
        self.assertFalse(delete_booking(self.database_path, "T999"))

    def test_delete_booking_removes_row(self) -> None:
        self.assertTrue(delete_booking(self.database_path, " t101 "))
        self.assertIsNone(lookup_ticket(self.database_path, "T101"))

    def test_list_bookings_returns_saved_rows(self) -> None:
        bookings = list_bookings(self.database_path)

        self.assertEqual(len(bookings), 1)
        self.assertEqual(bookings[0]["ticket_id"], "T101")


if __name__ == "__main__":
    unittest.main()
