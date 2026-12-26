# Weather-Aware Truck Routing

Helps a truck driver choose the safest of three routes, based on the weather, the load weight and the travel time.

**Try it online:** https://safest-truck-route.netlify.app

![The page with a trip from Sacramento to Reno. The map shows three routes with their time and distance, colored by risk. Around them is a weather heatmap, and below it a 48-hour slider.](docs/screenshot.jpg)

- It finds up to three truck routes that are really different from each other.
- It checks the forecast every 10, 25 or 50 miles, for the hour in which the truck gets there.
- It gives every checkpoint a risk level, ranks the routes and says why one is better.
- It shows everything on one map: the routes with their time and distance, and the checkpoints with their arrival time and risk level.
- It draws the weather along the trip as a heatmap, with a slider for the 48 hours after departure.

**Built with** Django and Django REST Framework, React, TypeScript and MapLibre GL.

## Run it on your computer

You need Python 3.12 or newer and Node 22.12 or newer. The commands are for Windows. On macOS or Linux, use `.venv/bin/python` instead of `.venv\Scripts\python`, and `cp` instead of `copy`.

**1. Get the code**

```
git clone https://github.com/mohith7655/truck-weather-routing.git
cd truck-weather-routing
```

**2. Backend (Django)**

```
cd backend
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
copy .env.example .env
.venv\Scripts\python manage.py runserver
```

Open `.env` and replace `change-me` with any long random text.

**3. Frontend (React)**, in a second terminal

```
cd frontend
npm install
npm run dev
```

Then open http://localhost:5173 and compare the routes of a trip.

**4. TomTom key (optional)**

The app works without any key. It then uses a free routing server run by volunteers, which refuses trips over about 930 miles in a straight line. For longer trips, make a free key at https://my.tomtom.com and put it in `backend/.env` after `TOMTOM_API_KEY=`. Then restart Django.

**Tests**

```
cd backend
.venv\Scripts\python manage.py test
```

## How it works

```mermaid
flowchart LR
    page["React page"] -- "places, trip, heatmap" --> django["Django API"]
    django -- "place names" --> photon["Photon"]
    django -- "truck routes" --> routing["TomTom or Valhalla"]
    django -- "hourly forecasts" --> weather["Open-Meteo"]
    page -- "map background" --> tiles["OpenFreeMap"]
```

When the driver presses **Compare routes**, this happens:

1. React sends the trip to Django as one request, `POST /api/trip/`.
2. Django asks the routing service for truck routes and keeps up to three that are different.
3. It places checkpoints along each road and works out when the truck reaches each one.
4. It asks for the forecasts of all checkpoints together, and picks the hour of arrival for each.
5. It gives each checkpoint a risk level, adds up the miles at each level and ranks the routes.
6. React shows the routes. Only then does it send `POST /api/heatmap/`, which returns all 49 hours of weather around the routes at once. From here on, the slider only redraws the picture.

### Where things are

| Folder or file | What it does |
|---|---|
| `backend/config/` | Django's settings and web addresses |
| `backend/trips/views.py` | The four API endpoints |
| `backend/trips/serializers.py` | Checks what the page sends |
| `backend/trips/services/` | The logic, with one file for each job |
| &nbsp;&nbsp;`trip.py` | Runs the steps above in order. **Start reading here.** |
| &nbsp;&nbsp;`routing.py`, `tomtom.py`, `valhalla.py` | Three different truck routes |
| &nbsp;&nbsp;`checkpoints.py` | Checkpoints, arrival times and time zones |
| &nbsp;&nbsp;`weather.py` | Forecasts, asked for in groups and remembered |
| &nbsp;&nbsp;`risk.py` | The risk and load rules |
| &nbsp;&nbsp;`ranking.py` | Compares the routes and writes the reasons |
| &nbsp;&nbsp;`heatmap.py` | The weather grid around the routes |
| `backend/trips/tests/` | The tests |
| `frontend/src/App.tsx` | The page and everything it has to remember |
| `frontend/src/heatmap.ts` | Turns the weather grid into a picture for any moment |
| `frontend/src/mapLayers.ts`, `labels.ts` | The roads and checkpoints on the map, and a clear place for each route's label |
| `frontend/src/components/` | The form, map, slider, route cards and checkpoint table |
| `netlify.toml`, `Dockerfile` | How the page and Django go online |

### The API

| Request | Answer |
|---|---|
| `GET /api/places/?q=dallas` | Up to six US places |
| `POST /api/trip/` | The ranked routes with their checkpoints, weather, risk and reasons |
| `POST /api/heatmap/` | Wind, rain and snow at each grid point for 49 hours |
| `GET /api/health/` | `{"status": "ok"}`, for the hosting service |

A trip request looks like this. The departure is the local time at the origin.

```json
{
  "origin": {"lat": 32.776, "lon": -96.797},
  "destination": {"lat": 39.739, "lon": -104.985},
  "departure": "2026-12-28T08:00",
  "load_lb": 42000,
  "interval_miles": 25
}
```

## How a route is chosen

### Three different routes

The routing service suggests a few routes, but some can be near copies. Two routes count as the same when they share 80% or more of their road, and the copy is dropped. If fewer than three are left, the app asks for routes through points beside the middle of the trip. It skips a route that

- takes more than 2.5 times as long as the fastest one,
- drives up a road and back down it, or
- leaves the US, because a truck needs permits for Canada and Mexico. Only a trip to Alaska has no other way.

Looking for other routes takes longer the longer a trip is. So on trips over 800 miles in a straight line, the app asks TomTom for the best route only, and finds the others faster through the points beside it.

Some places simply have fewer than three good truck roads. The page then says so instead of showing a copy. And some have none, because a road on the way doesn't allow a truck that is 72 ft long.

### Checkpoints, arrival times and weather

- There is a checkpoint at the start, after every interval and at the end. All of them lie on the road itself.
- Each checkpoint speaks for the road halfway to its neighbors, so together they cover every mile once.
- Arrival times are added up in UTC and shown in the local time of each checkpoint. This stays correct across time zones and when the clocks change.
- Each checkpoint gets the forecast for its own place and arrival time. A truck that arrives at 2:20 PM gets the rain and snow from 2 to 3 PM. The service gives the wind at every full hour, so the nearest one counts, which is 2 PM.
- If part of the trip is after the last forecast day, those checkpoints say "No forecast" and no route is recommended.
- Checkpoints that would overlap on the map are hidden until the driver zooms in. The riskiest ones come first, and the table always lists all of them.

### Risk levels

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

The ranges in the assessment share their edges. This app never rounds, and a value on a shared edge takes the riskier level. So 34.7 mph is Moderate, and exactly 0.25 in/hr of rain is High.

### Ranking

The routes are compared by these numbers, in this order. The next one only counts when the ones before are equal.

1. Fewest No Travel miles
2. Fewest Severe miles
3. Fewest High miles
4. Lowest average risk, from 0 (Low) to 4 (No Travel), where longer stretches count more
5. Shortest travel time

Miles are compared with one decimal and the average risk with two, exactly as the page shows them.

The first rule is an addition, because the assessment doesn't say how to rank a route with No Travel miles. If every route has some, the page warns not to drive the trip, and the best one is called "Least risky" instead of "Recommended".

## The heatmap

- The weather comes from a grid around the routes. The app picks the finest grid that needs at most 210 points.
- The browser works out the weather between the grid points and between the hours, so both the picture and the slider are smooth. It never goes above or below the forecasts around it.
- Moving the slider sends no requests, and one step takes only a few milliseconds.
- Heavy loads color strong wind darker, just like the load rules.

## Assumptions

The assessment leaves these open. This is what the app does:

| Question | Choice |
|---|---|
| Steady wind or gusts? | Steady wind sets the risk. Gusts are shown next to it. The forecast sometimes lists gusts below the steady wind, and then the page shows the steady wind for both. |
| How fast? | At most 65 mph, even where the limit is higher, because many US fleets limit their trucks to about that speed. Without a TomTom key, the free service uses its own truck speeds, which are similar. |
| Breaks and rest? | Arrival times assume driving without a stop. The page says that US rules require 10 hours off after 11 hours of driving. |
| Where does the slider start? | Hour 0 is the departure. |
| What is "average risk"? | The average over all miles, with Low as 0 and No Travel as 4. |
| Which truck? | A common US semi: 72 ft long, 13.5 ft high, 5 axles and 35,000 lb when empty. Routes are planned for the truck and its load together, up to the usual US limit of 80,000 lb. |
| Which area? | The US only. |

The order in the assessment has one side effect. Travel time comes last, so a long detour can win when it has the same Severe and High miles, because its extra calm miles lower the average.

## Limits

| Job | Service | Key | Free limit |
|---|---|---|---|
| Truck routes | [TomTom](https://docs.tomtom.com/routing-api/documentation/tomtom-maps/calculate-route) | Free key | 20,000 requests a month, 5 a second |
| Truck routes without a key | [Valhalla](https://valhalla.openstreetmap.de) by FOSSGIS | None | 1 request a second, trips up to 1,500 km |
| Weather | [Open-Meteo](https://open-meteo.com) | None | 600 places a minute, 5,000 an hour, 10,000 a day |
| Place search | [Photon](https://photon.komoot.io) | None | Fair use |
| Map background | [OpenFreeMap](https://openfreemap.org) | None | None |

How the app stays inside them:

- Up to 100 places go into one request, and routes on the same road share its forecasts.
- Trips over about 1,250 miles with a checkpoint every 10 miles would need too many places. Only on those, checkpoints close together share a forecast. From coast to coast, it can come from about 20 miles away.
- Forecasts are remembered for an hour and place searches for a day.
- TomTom gets at most two requests at the same time, and Valhalla one a second.
- Each address may send 120 requests a minute to this app.

What else to know:

- A new trip takes 2 to 15 seconds, and up to 20 from coast to coast. Most of that is waiting for other services.
- A new long trip needs 200 to 590 forecast places, so a second one within a minute can reach the weather limit. The page then says when to try again. If only the heatmap is missing, the page loads it again by itself a minute later.
- The weather service counts requests for each internet address. On shared hosting, other apps at the same address use up the same limit.
- TomTom's terms don't allow storing its routes, so they are never remembered.
- The TomTom part was checked with a real key on more than 70 trips. Its automated tests use a sample answer, so they need no key.
- The heatmap blends nearby forecasts, so close to the edge of a level it can show the next level up or down. The risk always comes from the checkpoints.
- Everything is remembered in the memory of one server process. More processes would need a shared cache, such as Redis.
- The page has no automated tests of its own. It was checked in Chrome and Edge, at desktop and phone sizes.
- This is a demo. It doesn't know about road closures, chain rules or weather warnings.

## Tests

The tests cover every risk threshold just below its edge and exactly on it, every load rule, arrival times across time zones and clock changes, and every step of the ranking. None of them uses the internet.

These real trips were also checked, with TomTom's routes and the forecasts of December 26, 2026:

| Trip | Result |
|---|---|
| Short: Dallas to Fort Worth | All routes have the same risk, so 37 minutes beats 50 |
| Long: Seattle to Salt Lake City, 847 miles | Same risk again, so 13 hours beats 16 |
| Coast to coast: Los Angeles to New York | Three different routes of 2,859 to 3,223 miles. The shortest has High miles, so it comes last. Of the other two, the one with the lower average risk wins |
| Snow: Sacramento to Reno with 42,000 lb | Up to 2.26 in/hr on I-80, which is Severe. The long way around has just as many Severe miles, because its wind of 37 mph is Severe for this load. I-80 has fewer High miles and wins |
| The same snow with 35,000 lb | The same wind is only High for this load. So the long way around has no Severe miles and wins |
| Rain: Norfolk to Nags Head | Up to 0.96 in/hr, and Severe on all three routes. The direct road has the fewest Severe miles and wins |
| Storm: Boston to Provincetown with 42,000 lb | Wind of up to 50 mph. All three routes have No Travel miles, so the page warns not to drive |
| The same storm with 20,000 lb | The load rules no longer apply, and the direct road is recommended |
| Far ahead: Dallas to Denver, leaving on the last evening of the forecast | The forecast ends before the truck arrives, so nothing is recommended |
| Near the border: Detroit to Buffalo | The shortest way goes through Canada. The app stays in the US and says that it found only two routes |
| No truck road: Eureka to San Francisco | The page says that the roads there may not allow a 72 ft truck |
| Too long: Los Angeles to New York without a TomTom key | A clear message instead of a route |

## Put it online

The online version uses two services, because Netlify can't run Python:

- **Netlify** builds the page and sends it to the browser. It passes every request to `/api` on to Django, as `netlify.toml` says. So the browser only talks to one address.
- **Railway** builds the `Dockerfile` and runs Django.

To do the same with your own copy:

1. Make a Railway project from the repository, give it a public address and set the variables below.
2. Put that address into `netlify.toml`.
3. Deploy the repository on Netlify. It reads its settings from `netlify.toml`.

| Variable on Railway | Value |
|---|---|
| `DJANGO_SECRET_KEY` | Any long random text |
| `DJANGO_ALLOWED_HOSTS` | Railway's address, without `https://` |
| `TOMTOM_API_KEY` | Your TomTom key |

The container also serves the page. So any single host that accepts a `Dockerfile` can run the whole app too.

A public site should use TomTom. The volunteers behind the free server ask public sites to show a contact address.

## AI tools used

This project was built with [Claude Code](https://claude.com/claude-code) (Claude Opus 5.6). I gave it the assessment and my own requirements, and approved its plan and the assumptions above. It then wrote the code, the tests and this README, and ran the checks.
