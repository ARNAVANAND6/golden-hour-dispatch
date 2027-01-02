# Golden Hour Dispatch

After a serious injury, the first hour matters most. This project works out which
ambulance should go to a patient, and which hospital they should be taken to, using
travel time on a road network instead of straight-line distance.

It is built for India first. India's National Ambulance Services guideline sets a response
time of [up to 20 minutes, moving towards 10](https://nhm.gov.in/New-Update-2025-26/NAS-Guidline/NAS-guidline-June-2026.pdf),
while in 2025 an average 10 km drive took [36 minutes in Bengaluru](https://www.tomtom.com/traffic-index/city/bengaluru),
[29 in Mumbai](https://www.tomtom.com/traffic-index/city/mumbai) and
[24 in Delhi](https://www.tomtom.com/traffic-index/city/new-delhi).
City profiles hold everything local, so the same engine works for other countries. London
and New York are included as examples from abroad.

## What works today

- Directed road graph with one-way streets and per-road speeds
- Real main roads and hospital locations for Mumbai, Delhi, Bengaluru, London and New York
- A* routing, checked against plain Dijkstra on random graphs
- Ambulance choice by crew level (basic or advanced life support) and availability
- Hospital choice by free beds and service, such as trauma or cardiac
- Simulation of whole days of calls, including queues, busy crews and full hospitals
- City profiles with sources for speeds, targets and crew mix: Mumbai, Delhi, Bengaluru
  (default), London and New York
- Three dispatch policies, compared on identical calls
- A command line tool for single dispatches, simulations and policy comparisons

## Try it

```bash
pip install -e ".[dev]"
golden-hour plan examples/small_city.json
golden-hour simulate --city mumbai --ambulances 20
golden-hour compare --city delhi
pytest
```

The first command prints:

```text
Ambulance: KA-02 (5.0 min) via ring_road > lake > market
Hospital: Campus Trauma Centre (7.1 min) via market > station > campus
Total driving time: 12.1 min
```

That example is a tiny made-up city. The other two commands use the real maps.

## Which dispatch rule works best?

- **nearest**: serve calls in order of arrival and send the closest suitable crew.
- **priority**: same, but life-threatening calls jump the queue.
- **reserve**: priority queue, and a patient who does not need an advanced life support crew
  gets a basic one unless that takes over 10 minutes longer.

Each row pools 20 random seeds of 7 days, with 20 ambulances and about 80 calls a day on the
real street map (`golden-hour compare --city NAME`). P1 means life-threatening. The target is
20 minutes in India, 15 in London and 8 in New York.

| City | P1 mean, nearest | P1 mean, reserve | P1 in target, nearest | P1 in target, reserve | All calls mean, nearest | All calls mean, reserve |
|---|---:|---:|---:|---:|---:|---:|
| Mumbai | 16.0 min | 14.8 min | 73.1% | 76.5% | 10.5 min | 10.4 min |
| Delhi | 11.6 min | 10.8 min | 84.6% | 87.5% | 7.7 min | 7.8 min |
| Bengaluru | 20.9 min | 19.6 min | 61.9% | 63.9% | 13.7 min | 13.5 min |
| London | 11.1 min | 11.0 min | 76.4% | 77.2% | 9.0 min | 9.7 min |
| New York | 11.9 min | 11.8 min | 37.9% | 35.0% | 9.6 min | 10.2 min |

- **reserve** gets to P1 patients sooner in all three Indian cities, at almost no cost to
  the average call. P1 patients often need one of the few advanced crews, so it pays to keep
  those free.
- **priority** alone barely differs from nearest here (Mumbai P1 mean 15.8 min), because with
  20 crews there is rarely a queue to jump. With 15 crews in Bengaluru it cuts the P1 mean
  from 38.5 to 34.4 minutes.
- In London and New York, reserve slows the average call for little gain. Those profiles
  assume 30% of crews are advanced, against one in six in India, so they are less scarce. In
  New York it even lowers the share reached within the strict 8-minute target.

## How many ambulances are enough?

The same 2,405 calls over 30 days in Bengaluru with the nearest rule
(`golden-hour simulate --ambulances N --days 30`):

| Ambulances (advanced) | Mean response | 90th percentile | Within 20 min |
|---:|---:|---:|---:|
| 15 (2) | 22.0 min | 39.3 min | 66.9% |
| 20 (3) | 14.9 min | 29.2 min | 77.4% |
| 30 (5) | 10.4 min | 20.4 min | 89.6% |
| 40 (7) | 8.7 min | 17.6 min | 92.7% |

Doubling from 15 to 30 more than halves the mean. The next 10 save under two minutes.

These are comparisons between rules, not forecasts for the real services. Roads, hospital
locations and average speeds are real. Call volume and locations, the mix of priorities,
ambulance bases, free beds, and the London and New York crew mix are assumptions.

## Map data

Each map covers a central area about 10 to 14 km across, with 1,700 to 3,500 junctions. The
roads and hospital locations come from [Overture Maps](https://docs.overturemaps.org/attribution), release
2026-12-16.0, and are **© OpenStreetMap contributors, available under the
[Open Database License](https://www.openstreetmap.org/copyright)**. The map files in
`src/golden_hour/maps` stay under that licence.

To rebuild them, or after adding a city to `tools/fetch_maps.py`:

```bash
pip install -e ".[maps]"
python tools/fetch_maps.py 2026-12-16.0 mumbai
```

The import reads only the parts of the public files that overlap the city. It then cuts roads
at junctions, applies one-way rules, keeps the largest area where every place can reach every
other, and merges pieces of the same road. Speeds by road type are scaled so that an average
trip matches the city's published speed.

## How it works

For a single dispatch, one reverse search from the patient gives the arrival time of every
ambulance at once, and one forward search does the same for hospitals. The two legs share
only the patient's location, so picking the fastest of each also gives the lowest total
driving time.

A* uses the straight-line distance at the fastest speed in the network. That estimate is
never too high, so its route is still the fastest. Over 200 random trips it visited 48% fewer
junctions than Dijkstra in Mumbai, 38% fewer in Delhi and 42% fewer in Bengaluru.

A simulation does not search per call at all. Every drive starts or ends at a base or a
hospital, so one search from each of those at the start covers every later lookup.

The simulation keeps a heap of events: a call arrives, a crew returns to base, a bed frees
up. After each event it tries the waiting calls, in the order the policy sets. A call that
needs something unavailable, such as an advanced crew, does not hold up the calls behind it.

## Limits

- Travel times use fixed all-day average speeds for ordinary traffic. Rush hour, live
  traffic and sirens are not modelled.
- Only main roads are mapped, so the last stretch along small streets is not counted, and
  turn restrictions are ignored.
- The hospitals were picked by hand. Whether each takes emergencies at all hours is unchecked.
- A basic crew is never sent ahead to start care while an advanced crew is on its way.
- Crews take a new call only after returning to base.
- Time on scene, handover time and bed stay are fixed values.
- This is a learning project, not a certified emergency system.

## Planned

- HTTP API and live map
