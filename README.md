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
golden-hour simulate --city bengaluru --ambulances 12
golden-hour compare --city london
pytest
```

The first command prints:

```text
Ambulance: KA-02 (5.0 min) via ring_road > lake > market
Hospital: Campus Trauma Centre (7.1 min) via market > station > campus
Total driving time: 12.1 min
```

The example city is made up. It is not real hospital or ambulance data.

## Which dispatch rule works best?

- **nearest**: serve calls in order of arrival and send the closest suitable crew.
- **priority**: same, but life-threatening calls jump the queue.
- **reserve**: priority queue, and a patient who does not need an advanced life support crew
  gets a basic one unless that takes over 10 minutes longer.

Pooled over 20 random seeds of 7 days each, with 12 ambulances and about 80 calls a day
(`golden-hour compare`). P1 means life-threatening and P3 means the call can safely wait.

| Bengaluru profile | P1 mean | P1 90th percentile | P1 within 20 min | All calls mean | P3 mean |
|---|---:|---:|---:|---:|---:|
| nearest | 18.9 min | 45.6 min | 73.7% | 11.6 min | 7.4 min |
| priority | 17.4 min | 41.0 min | 73.9% | 11.6 min | 7.4 min |
| reserve | 15.4 min | 31.2 min | 78.4% | 11.1 min | 8.0 min |

Jumping the queue alone helps little, because P1 patients mostly wait for one of the few
advanced crews. Keeping those crews free cuts the P1 90th percentile by about a third and
costs P3 patients about half a minute. Penalties from 5 to 30 minutes, tried on separate
seeds, all beat no penalty, with little gain beyond 10.

The same rule wins in all three Indian cities. P1 calls with the same settings:

| City | Mean, nearest | Mean, reserve | Within 20 min, nearest | Within 20 min, reserve |
|---|---:|---:|---:|---:|
| Mumbai | 14.2 min | 11.8 min | 83.0% | 88.2% |
| Delhi | 11.7 min | 9.5 min | 86.9% | 92.4% |
| Bengaluru | 18.9 min | 15.4 min | 73.7% | 78.4% |

All three use the same grid, calls and crews, so the gaps between them come only from
traffic speed.

Abroad the trade-off is less clear:

| City (target) | P1 mean, nearest | P1 mean, reserve | P1 in target, nearest | P1 in target, reserve | All calls mean, nearest | All calls mean, reserve |
|---|---:|---:|---:|---:|---:|---:|
| London (15 min) | 10.6 min | 10.1 min | 77.8% | 80.9% | 8.4 min | 9.1 min |
| New York (8 min) | 9.3 min | 8.9 min | 51.5% | 49.1% | 7.4 min | 8.2 min |

These profiles assume 30% of crews are advanced, against one in six in India. Advanced
crews are less scarce, so holding them back gains less and slows the average call. In New
York it even lowers the share of P1 calls reached within the strict 8-minute target.

## How many ambulances are enough?

The same 2,421 calls over 30 days in the Bengaluru profile, using the nearest rule
(`golden-hour simulate --ambulances N --days 30`):

| Ambulances (advanced) | Mean response | 90th percentile | Within 20 min |
|---:|---:|---:|---:|
| 8 (1) | 53.8 min | 152.1 min | 70.5% |
| 10 (2) | 14.2 min | 27.7 min | 84.5% |
| 12 (2) | 12.4 min | 21.8 min | 88.0% |
| 15 (2) | 11.2 min | 20.5 min | 90.0% |
| 18 (3) | 7.1 min | 13.3 min | 96.2% |

The big steps come when an advanced crew is added, not just any crew.

These cities use a made-up 10 by 10 street grid with typical local speeds. Call volume, the
mix of priorities, base locations and the London and New York crew mix are assumptions. Read the results
as a comparison between rules, not as a forecast for any city.

## How it works

One reverse search from the patient gives the arrival time of every ambulance at once,
so the cost does not grow with one full search per vehicle. One forward search does the
same for hospitals. The ambulance leg and the hospital leg share only the patient's
location, so picking the fastest of each also gives the lowest total driving time.

A* uses the straight-line distance at the fastest speed in the network. That estimate is
never too high, so the route it returns is still the fastest one.

The simulation keeps a heap of events: a call arrives, a crew returns to base, a bed frees
up. After each event it tries the waiting calls, in the order the policy sets. A call that needs something
unavailable, such as an advanced crew, does not hold up the calls behind it.

## Limits

- Travel times use fixed all-day average speeds for ordinary traffic. Rush hour, live
  traffic and sirens are not modelled.
- A basic crew is never sent ahead to start care while an advanced crew is on its way.
- Crews take a new call only after returning to base.
- Time on scene, handover time and bed stay are fixed values.
- This is a learning project, not a certified emergency system.

## Planned

- Road import from OpenStreetMap
- HTTP API and live map
