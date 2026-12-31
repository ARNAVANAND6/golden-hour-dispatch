# Golden Hour Dispatch

After a serious injury, the first hour matters most. This project works out which
ambulance should go to a patient, and which hospital they should be taken to, using
travel time on a road network instead of straight-line distance.

## What works today

- Directed road graph with one-way streets and per-road speeds
- A* routing, checked against plain Dijkstra on random graphs
- Ambulance choice by crew level (basic or advanced life support) and availability
- Hospital choice by free beds and service, such as trauma or cardiac
- Simulation of whole days of calls, including queues, busy crews and full hospitals
- A command line tool for single dispatches and simulations

## Try it

```bash
pip install -e ".[dev]"
golden-hour plan examples/small_city.json
golden-hour simulate --ambulances 8 --days 30
pytest
```

The first command prints:

```text
Ambulance: KA-02 (5.0 min) via ring_road > lake > market
Hospital: Campus Trauma Centre (7.1 min) via market > station > campus
Total driving time: 12.1 min
```

The example city is made up. It is not real hospital or ambulance data.

## How many ambulances are enough?

Same 2,473 calls over 30 simulated days, on a 10 by 10 grid of streets 0.8 km apart, with
only the number of ambulances changed (`golden-hour simulate --ambulances N --days 30`):

| Ambulances | Mean response | 90th percentile | Reached within 10 min |
|---:|---:|---:|---:|
| 4 | 74.7 min | 203.4 min | 30.0% |
| 5 | 21.9 min | 61.1 min | 54.2% |
| 6 | 12.3 min | 32.9 min | 72.1% |
| 8 | 8.7 min | 17.8 min | 84.4% |
| 10 | 5.0 min | 8.6 min | 93.5% |
| 12 | 4.0 min | 7.5 min | 97.6% |

With 4 crews, callers mostly wait for someone to become free, so delays pile up. Going from
4 to 6 cuts the mean by over 80%, while going from 10 to 12 saves about a minute. The city,
base locations and call pattern are made up and come from a single random seed, so read
the shape of the curve, not the exact numbers.

## How it works

One reverse search from the patient gives the arrival time of every ambulance at once,
so the cost does not grow with one full search per vehicle. One forward search does the
same for hospitals. The ambulance leg and the hospital leg share only the patient's
location, so picking the fastest of each also gives the lowest total driving time.

A* uses the straight-line distance at the fastest speed in the network. That estimate is
never too high, so the route it returns is still the fastest one.

The simulation keeps a heap of events: a call arrives, a crew returns to base, a bed frees
up. After each event it tries the waiting calls, oldest first. A call that needs something
unavailable, such as an advanced crew, does not hold up the calls behind it.

## Limits

- Travel times use fixed road speeds. There is no live traffic yet.
- Each emergency is planned alone, without holding crews back for later calls.
- Crews take a new call only after returning to base, and calls have no severity order.
- Time on scene, handover time and bed stay are fixed values.
- This is a learning project, not a certified emergency system.

## Planned

- Comparison of dispatch policies on response time
- Road import from OpenStreetMap
- HTTP API and live map
