# Weather-Aware Truck Routing

Helps a truck driver choose the safest of three routes, based on the weather, the load weight and the travel time.

**Status:** you can search for US places, and the risk rules are in place. Routes and weather come next.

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

Then open http://localhost:5173 and type a city. If you see suggestions, both parts are working.

## How the place search works

React sends the typed text to Django (`/api/places/?q=dall`). Django asks [Photon](https://photon.komoot.io), a free search service built on OpenStreetMap data, and sends back up to six US places with their positions.

- The search starts after three letters and a short pause in typing.
- Names look for cities first. Text with a number, such as a ZIP code or an address, searches everything.
- Django remembers each search for up to a day, because Photon is a shared public server that asks for fair use.
- Some states have several towns with the same name, such as three Oakwoods in Ohio, so each suggestion shows its county.
- Photon doesn't know short forms such as "NYC". Type "New York" instead.

The code is in `backend/trips/services/places.py` and `frontend/src/components/PlaceInput.tsx`.

## How risk is worked out

| Level | Wind (mph) | Rain (in/hr) | Snow (in/hr) |
|---|---|---|---|
| Low | under 25 | under 0.10 | under 0.5 |
| Moderate | 25 to under 35 | 0.10 to under 0.25 | 0.5 to under 1.0 |
| High | 35 to under 45 | 0.25 to under 0.50 | 1.0 to under 2.0 |
| Severe | 45 to under 55 | 0.50 to 1.00 | 2.0 to 3.0 |
| No Travel | 55 or more | over 1.00 | over 3.0 |

A checkpoint takes the worst of the three. The load rules can then raise it, but never lower it:

- Wind of 45 to under 55 mph with more than 30,000 lb is No Travel.
- Wind of 35 to under 45 mph with more than 40,000 lb is Severe.

The ranges in the assessment share their edges, so this app never rounds, and a value on a shared edge takes the riskier level. For example, 34.7 mph is Moderate, and exactly 0.25 in/hr of rain is High.

The rules are in `backend/trips/services/risk.py`.

## Tests

```
cd backend
.venv\Scripts\python manage.py test
```
