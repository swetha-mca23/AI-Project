# Movie Ticket Assistant

A Streamlit chatbot that answers movie-ticket questions from a read-only SQLite
database, using Groq's chat completions API.

## Setup

Use Python 3.10 or newer:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

Create or edit `.env` in the project folder (the same folder as `app.py`) and
add your rotated Groq key:

```text
GROQ_API_KEY=your-rotated-groq-api-key
```

Do not add quotes around the value or commit this file. The app loads `.env`
automatically at startup; restart it after changing the file.

By default, the app looks for `movie_booking.db` beside `app.py`, then at the
database location supplied with this project. To use a different file, set:

```powershell
$env:MOVIE_DB_PATH = "C:\path\to\movie_booking.db"
```

The requested model is the default. Override it if that model is not enabled for
your Groq account:

```powershell
$env:GROQ_MODEL = "qwen/qwen3.8-27b"
```

Start the app:

```powershell
streamlit run app.py
```

The app can create, update, and delete ticket bookings in the SQLite `tickets`
table. The booking manager creates the database and table if they do not exist.
Ticket IDs must be unique; movie and customer names are required. The assistant
can look up a ticket ID, optionally checking the customer name, and answer
general movie-booking questions. Its lookup uses parameterized SQL against a
read-only connection; the model cannot issue arbitrary SQL. Booking management
works without a Groq API key; the key is only needed for the assistant tab.

Run the focused database tests with:

```powershell
python -m unittest discover -s tests
```
