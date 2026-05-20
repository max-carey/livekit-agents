# Podcast Agent

Minimal LiveKit agent that plays a single pre-recorded podcast episode on demand.

Splits the podcast-playback functionality out of `recording-studio/` so we can iterate on playback state (pause, resume, position tracking) without dragging along the voice-switching and recording logic.

## Quick Start

```bash
# 1. Install
uv sync

# 2. Reuses .env in the parent directory
# (LIVEKIT_URL, LIVEKIT_API_KEY, LIVEKIT_API_SECRET)

# 3. Run
uv run agent.py console
```

## Usage

Just one command:

- "Play the podcast"

The agent loads `podcasts/building_the_future.wav` and streams it via `session.say(audio=...)`. Interrupting (speaking over playback) stops it — that's LiveKit's default behavior; no extra handling yet.
