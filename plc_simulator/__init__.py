"""FactoryVision AI PLC simulator package.

Simulates the industrial control side of the inspection cell for
development and demonstration:

  * conveyor belt with product tracking slots,
  * inspection-station handshake with the AI platform,
  * reject actuation (pneumatic pusher, simulated),
  * event validation (structured inspection events),
  * PASS/FAIL/reject counters and status reporting.

SAFETY MODEL (non-negotiable): AI results are advisory inputs only. The
simulated controller keeps the authority to accept/reject advisory data and
always applies its own validation before any actuation. A real deployment
must use a safety-rated PLC, independent interlocks and fail-safe behavior.
See docs/PLC_INTEGRATION.md.
"""
