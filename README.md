# Weather-Aware Truck Routing

Helps a truck driver choose the safest of three routes, based on the weather, the load weight and the travel time.

**Status:** Django and React run and talk to each other. Routing and weather come next.

## Run it on your computer

You need Python 3.12 or newer and Node 22.12 or newer. The commands are for Windows. On macOS or Linux, use `.venv/bin/python` instead of `.venv\Scripts\python`, and `cp` instead of `copy`.

**1. Backend (Django)**

```
cd backend
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
copy .env.example .env
.venv\Scripts\python manage.py runserver
```

Open `.env` and replace `change-me` with any long random text.

**2. Frontend (React)**, in a second terminal

```
cd frontend
npm install
npm run dev
```

Then open http://localhost:5173. The page should say "Connected to Django."

## Tests

```
cd backend
.venv\Scripts\python manage.py test
```
