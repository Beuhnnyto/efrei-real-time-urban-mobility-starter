# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users

Primary: the EFREI M2 DE2 jury and course instructor evaluating an individual CI/CD project. They watch a 10-minute demo on a desktop screen or projector, then may open the deployed app themselves. Their job: verify, quickly and without guidance, that every requirement of the brief is present, works on real data, and is understood by the student.

Secondary (the product's fictional operator): a Dott fleet supervisor in Paris who decides where to send recharge and rebalancing teams.

## Product Purpose

Voltaire supervises the Dott e-bike fleet in Paris from the public GBFS feed, enriched with Open-Meteo weather: current state in PostgreSQL, history in a 3-node Cassandra cluster (RF=3), exposed by a FastAPI API and a React dashboard. Success: a jury member finds each required indicator, chart, map behaviour and filter in seconds, and trusts that the numbers come from the live pipeline.

## Positioning

Built on what the public feed really says, not on what a template expects: rentable vehicles only (Dott never publishes disabled or reserved bikes), identifiers that rotate after each trip (so departures and arrivals between two collections are observable), 13,199 virtual parking spots with capacities, and geofencing rules. The original features are the suggested recharge route (priority cells) and the battery history per bike.

## Operating Context

- Demo and evaluation on desktop (large screen, projector); light ambient conditions likely in a classroom.
- Data refreshes every 5 minutes (feed ttl); the UI auto-refreshes every 60 s.
- The app runs on a K3s VPS with no public port; access through an SSH tunnel and port-forward.
- The interface language is French.

## Capabilities and Constraints

Required by the brief (must stay present and findable): KPIs (total, available, average battery, critical < 20 %, disabled, reserved, average range, plus an eighth), charts (battery levels, range distribution, average battery over time, critical over time, status breakdown), interactive Paris map coloured by battery with a detail card on click, filters (battery threshold, range, availability, vehicle type, period), auto/manual refresh with last-ingestion time, and the "battery < 20 %" use case. Battery colour bands: < 20 % critical (red), 20–40 % low (orange), ≥ 40 % OK (green). Data must come from the pipeline and API, never hard-coded.

Data truths the UI must reflect honestly: disabled and reserved counts are always 0 in Dott's public feed and must be explained, not shown as a meaningful measurement; availability is an estimate, not a commercial guarantee.

Stack: React 19 + Vite, Recharts, React Leaflet, FastAPI backend (existing codebase).

## Brand Commitments

None binding. The current name "Voltaire" and lightning mark may be kept or evolved; the user only requires that every brief requirement is satisfied.

## Evidence on Hand

Live data from the Dott Paris GBFS feeds (free_bike_status, vehicle_types, station_information, station_status, geofencing_zones, system_pricing_plans) and Open-Meteo. No real customers, testimonials or commercial claims exist; none may be invented.

## Product Principles

1. Every brief requirement is visible and findable in seconds by someone who has never seen the app.
2. Show the data's truth, including its limits; explain a zero instead of displaying it as a finding.
3. One operational question drives the layout: which bikes to recharge, where, and how urgently.
4. Real-time is visible: freshness, changes since the last collection, and history are first-class.

## Accessibility & Inclusion

WCAG 2.2 AA; battery colour always doubled by a text label; reduced-motion support.
