from __future__ import annotations

import os
from pathlib import Path

import streamlit as st
from dotenv import load_dotenv
from groq import GroqError

from movie_booking import (
    answer_question,
    create_booking,
    create_client,
    delete_booking,
    get_database_path,
    get_model_name,
    list_bookings,
    update_booking,
)

load_dotenv(Path(__file__).with_name(".env"))

st.set_page_config(
    page_title="Movie Ticket Assistant",
    page_icon="🎬",
    layout="centered",
)

st.title("🎬 Movie Ticket Assistant")
st.caption("Manage movie bookings or ask questions about a ticket.")

api_key = os.getenv("GROQ_API_KEY")
database_path = get_database_path()
model = get_model_name()

with st.sidebar:
    st.subheader("Connected data")
    st.write(f"Database: `{database_path.name}`")
    st.write(f"Model: `{model}`")
    st.caption("Use the booking manager to create, update, or delete bookings.")
    if st.button("Clear conversation"):
        st.session_state.messages = []
        st.rerun()

if "messages" not in st.session_state:
    st.session_state.messages = []

manage_tab, assistant_tab = st.tabs(["Manage bookings", "Ask assistant"])

with manage_tab:
    st.subheader("Create a booking")
    with st.form("create_booking"):
        create_columns = st.columns(2)
        new_ticket_id = create_columns[0].text_input("Ticket ID")
        new_movie_name = create_columns[1].text_input("Movie")
        new_customer_name = create_columns[0].text_input("Customer name")
        new_show_time = create_columns[1].text_input("Show time")
        new_seat_number = create_columns[0].text_input("Seat number")
        new_ticket_price = create_columns[1].number_input(
            "Ticket price", min_value=0.0, step=10.0
        )
        create_submitted = st.form_submit_button("Book movie")

    if create_submitted:
        try:
            create_booking(
                database_path,
                new_ticket_id,
                new_movie_name,
                new_customer_name,
                new_show_time,
                new_seat_number,
                new_ticket_price,
            )
        except (RuntimeError, ValueError) as error:
            st.error(f"Could not create the booking: {error}")
        else:
            st.success(f"Booking {new_ticket_id.strip()} created.")
            st.rerun()

    try:
        bookings = list_bookings(database_path)
    except RuntimeError as error:
        st.error(f"Could not load bookings: {error}")
        bookings = []

    st.subheader("Existing bookings")
    if bookings:
        st.dataframe(bookings, use_container_width=True, hide_index=True)
        booking_by_id = {booking["ticket_id"]: booking for booking in bookings}
        selected_ticket_id = st.selectbox(
            "Choose a booking to update or delete",
            list(booking_by_id),
        )
        selected_booking = booking_by_id[selected_ticket_id]

        with st.form("update_booking"):
            update_columns = st.columns(2)
            updated_movie_name = update_columns[0].text_input(
                "Movie", value=selected_booking["movie_name"]
            )
            updated_customer_name = update_columns[1].text_input(
                "Customer name", value=selected_booking["customer_name"]
            )
            updated_show_time = update_columns[0].text_input(
                "Show time", value=selected_booking["show_time"] or ""
            )
            updated_seat_number = update_columns[1].text_input(
                "Seat number", value=selected_booking["seat_number"] or ""
            )
            updated_ticket_price = update_columns[0].number_input(
                "Ticket price",
                min_value=0.0,
                value=float(selected_booking["ticket_price"] or 0),
                step=10.0,
            )
            update_submitted = st.form_submit_button("Update booking")

        if update_submitted:
            try:
                updated = update_booking(
                    database_path,
                    selected_ticket_id,
                    updated_movie_name,
                    updated_customer_name,
                    updated_show_time,
                    updated_seat_number,
                    updated_ticket_price,
                )
            except (RuntimeError, ValueError) as error:
                st.error(f"Could not update the booking: {error}")
            else:
                if updated:
                    st.success(f"Booking {selected_ticket_id} updated.")
                    st.rerun()
                else:
                    st.warning(f"Booking {selected_ticket_id} no longer exists.")

        with st.form("delete_booking"):
            confirm_delete = st.checkbox(
                f"Confirm permanent deletion of booking {selected_ticket_id}"
            )
            delete_submitted = st.form_submit_button("Delete booking")

        if delete_submitted:
            if not confirm_delete:
                st.warning("Confirm the deletion before continuing.")
            else:
                try:
                    deleted = delete_booking(database_path, selected_ticket_id)
                except (RuntimeError, ValueError) as error:
                    st.error(f"Could not delete the booking: {error}")
                else:
                    if deleted:
                        st.success(f"Booking {selected_ticket_id} deleted.")
                        st.rerun()
                    else:
                        st.warning(f"Booking {selected_ticket_id} no longer exists.")
    else:
        st.info("No bookings yet.")

with assistant_tab:
    if not api_key:
        st.warning("Set GROQ_API_KEY to use the ticket question assistant.")
    else:
        client = create_client(api_key)
        for message in st.session_state.messages:
            with st.chat_message(message["role"]):
                st.markdown(message["content"])

        if user_message := st.chat_input(
            "For example: Which movie did I book? My ticket ID is T101."
        ):
            st.session_state.messages.append({"role": "user", "content": user_message})
            with st.chat_message("user"):
                st.markdown(user_message)

            history = [
                message
                for message in st.session_state.messages[:-1]
                if message["role"] in {"user", "assistant"}
            ]
            with st.chat_message("assistant"):
                with st.spinner("Checking your question..."):
                    try:
                        response = answer_question(
                            client,
                            model,
                            database_path,
                            user_message,
                            history,
                        )
                    except (GroqError, RuntimeError, ValueError) as error:
                        st.error(f"Could not answer that request: {error}")
                        st.stop()
                    st.markdown(response)

            st.session_state.messages.append({"role": "assistant", "content": response})
