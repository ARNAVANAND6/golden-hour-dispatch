# Golden Hour Dispatch

After a serious injury, the first hour matters most. This project works out which
ambulance should go to a patient, and which hospital they should be taken to, using
travel time on a road network instead of straight-line distance.

## What works today

- Directed road graph with one-way streets and per-road speeds
- A* routing, checked against plain Dijkstra on random graphs
- Ambulance choice by crew level (basic or advanced life support) and availability
- Hospital choice by free beds and service, such as trauma or cardiac
- A command line tool that plans a dispatch from a JSON scenario

## Try it

```bash
pip install -e ".[dev]"
golden-hour examples/small_city.json
pytest
```

```text
Ambulance: KA-02 (5.0 min) via ring_road > lake > market
Hospital: Campus Trauma Centre (7.1 min) via market > station > campus
Total driving time: 12.1 min
```

The example city is made up. It is not real hospital or ambulance data.

## How it works

One reverse search from the patient gives the arrival time of every ambulance at once,
so the cost does not grow with one full search per vehicle. One forward search does the
same for hospitals. The ambulance leg and the hospital leg share only the patient's
location, so picking the fastest of each also gives the lowest total driving time.

A* uses the straight-line distance at the fastest speed in the network. That estimate is
never too high, so the route it returns is still the fastest one.

## Limits

- Travel times use fixed road speeds. There is no live traffic yet.
- Each emergency is planned alone, without holding crews back for later calls.
- This is a learning project, not a certified emergency system.

## Planned

- Discrete-event simulation of a full day of calls
- Comparison of dispatch policies on response time
- Road import from OpenStreetMap
- HTTP API and live map
