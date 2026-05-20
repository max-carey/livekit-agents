"""
---
title: Podcast Agent
category: basics
tags: [audio, playback, podcast, resume]
difficulty: intermediate
description: Minimal agent that plays a pre-recorded podcast with resume support.
---
"""
import asyncio
import logging
import wave
from pathlib import Path
from dotenv import load_dotenv
from livekit.agents import JobContext, WorkerOptions, cli
from livekit.agents.llm import function_tool
from livekit.agents.voice import Agent, AgentSession, RunContext
from livekit.agents.utils.audio import audio_frames_from_file
from livekit.plugins import silero

PLAYBACK_SAMPLE_RATE = 48000
PLAYBACK_CHANNELS = 1
RESUME_REWIND_SECONDS = 3  # Netflix-style: rewind a bit so resume isn't past where the user actually heard

logger = logging.getLogger("podcast-agent")
logger.setLevel(logging.INFO)

load_dotenv(dotenv_path=Path(__file__).parent.parent / '.env')

PODCAST_PATH = Path(__file__).parent / "podcasts" / "building_the_future.wav"

PODCAST_TEXT = """Building the Future – Behind the Scenes

Welcome to Building the Future, where we pull back the curtain on the projects shaping our built environment. I'm your host, and today we're taking an exclusive look at our latest venture.

We're sitting down to talk about the backbone of this development—the project that is currently moving from planning to reality. Whether you're interested in construction logistics, sustainable design, or the sheer coordination required to pull off a project of this scale, you're in the right place.

Now, at the heart of any successful build is a solid administrative foundation. We're looking at a rigorous set of project requirements, from coordinating supervisory personnel to managing detailed progress schedules and meeting agendas. It's not just about putting up walls; it's about the precision of the process.

One of the most exciting aspects of this build is our commitment to performance. We are strictly adhering to LEED green building rating system standards. This means everything from our site selection and sediment control to how we manage stormwater and interior air quality is being held to a high environmental bar. We're building not just for today, but for a sustainable tomorrow.

And for those curious about the technical side—the how of the construction—we're setting industry-leading standards. We're utilizing mock-ups as our primary comparison for quality workmanship, and we're working closely with manufacturers to ensure every component, from equipment start-up to final balancing, meets our exacting specifications.

We've got an incredible team working behind the scenes, and as we move forward, we'll be keeping you updated on the milestones as they happen.

Thanks for joining us for this quick look under the hood. Join us next time as we dive deeper into the site construction and the phase-by-phase development of this incredible space.

(Outro Music: Fades out)

Building the Future is a production of our project team. Stay tuned."""


def _compute_total_samples() -> int:
    """Total samples at PLAYBACK_SAMPLE_RATE — scaled from the WAV's native rate."""
    if not PODCAST_PATH.exists():
        return 0
    with wave.open(str(PODCAST_PATH), "rb") as wav:
        return int(wav.getnframes() * PLAYBACK_SAMPLE_RATE / wav.getframerate())


class PodcastAgent(Agent):
    def __init__(self) -> None:
        super().__init__(
            instructions="""
                You play one podcast: "Building the Future - Behind the Scenes".

                Tools:
                - play_podcast(): start from the beginning (resets position)
                - resume_podcast(): continue from where the user last paused
                - podcast_status(): report current playback position

                If the user interrupts playback, the position is saved
                automatically. They can later ask to resume. Keep your replies
                short.
            """,
            stt="assemblyai/universal-streaming",
            llm="openai/gpt-4.1-mini",
            tts="elevenlabs/eleven_turbo_v2_5:Xb7hH8MSUJpSbSDYk0k2",
            vad=silero.VAD.load(),
        )
        self.position_samples = 0
        self.total_samples = _compute_total_samples()

    async def _stream_from_offset(self, start_samples: int):
        """Yield frames starting at start_samples; updates self.position_samples
        every frame and paces the generator to real-time so the saved offset
        reflects what was actually heard (not what was buffered ahead)."""
        elapsed = 0
        async for frame in audio_frames_from_file(
            str(PODCAST_PATH),
            sample_rate=PLAYBACK_SAMPLE_RATE,
            num_channels=PLAYBACK_CHANNELS,
        ):
            frame_samples = frame.samples_per_channel
            if elapsed + frame_samples <= start_samples:
                elapsed += frame_samples
                continue
            self.position_samples = elapsed
            elapsed += frame_samples
            yield frame
            # Real-time pacing — without this the decoder yields the whole file
            # in seconds and the buffered playback finishes long after we lose
            # track of position.
            await asyncio.sleep(frame_samples / PLAYBACK_SAMPLE_RATE)
        self.position_samples = elapsed

    async def _play_from(self, start_samples: int) -> str:
        if not PODCAST_PATH.exists():
            return f"Podcast file not found at {PODCAST_PATH}"

        if self.total_samples == 0:
            self.total_samples = _compute_total_samples()

        duration_s = self.total_samples / PLAYBACK_SAMPLE_RATE
        start_s = start_samples / PLAYBACK_SAMPLE_RATE
        logger.info(f"Playing podcast from {start_s:.1f}s of {duration_s:.1f}s")

        # TODO: file an issue with livekit-agents — docs say `text` is optional
        # when `audio` is provided, but the Python signature requires it.
        await self.session.say(
            "",
            audio=self._stream_from_offset(start_samples),
            add_to_chat_ctx=False,
        )

        played_s = self.position_samples / PLAYBACK_SAMPLE_RATE
        pct = 100 * played_s / duration_s if duration_s else 0

        # Within 1 second of the end = finished naturally; reset for next play
        if self.position_samples >= self.total_samples - PLAYBACK_SAMPLE_RATE:
            logger.info(f"Podcast finished: {played_s:.1f}s / {duration_s:.1f}s")
            self.position_samples = 0
            return "Episode finished."

        logger.info(
            f"Podcast stopped at {played_s:.1f}s / {duration_s:.1f}s ({pct:.1f}%)"
        )
        return f"Paused at {played_s:.1f}s of {duration_s:.1f}s."

    @function_tool
    async def play_podcast(self, context: RunContext):
        """Play the podcast from the beginning."""
        self.position_samples = 0
        return None, await self._play_from(0)

    @function_tool
    async def resume_podcast(self, context: RunContext):
        """Resume the podcast from where it was last paused."""
        if self.position_samples == 0:
            return None, "Nothing to resume — starting from the beginning."
        rewind_samples = RESUME_REWIND_SECONDS * PLAYBACK_SAMPLE_RATE
        start_samples = max(0, self.position_samples - rewind_samples)
        return None, await self._play_from(start_samples)

    @function_tool
    async def podcast_status(self, context: RunContext):
        """Report the current playback position."""
        if self.total_samples == 0:
            return None, "Podcast not loaded."
        total_s = self.total_samples / PLAYBACK_SAMPLE_RATE
        if self.position_samples == 0:
            return None, f"Not started. Total duration: {total_s:.1f}s."
        played_s = self.position_samples / PLAYBACK_SAMPLE_RATE
        pct = 100 * played_s / total_s
        return None, f"At {played_s:.1f}s of {total_s:.1f}s ({pct:.1f}%)."

    async def on_enter(self):
        await self.session.say(
            "Welcome. Say 'play the podcast' to start, or 'resume' if you paused earlier."
        )


async def entrypoint(ctx: JobContext):
    session = AgentSession()
    await session.start(agent=PodcastAgent(), room=ctx.room)


if __name__ == "__main__":
    cli.run_app(WorkerOptions(entrypoint_fnc=entrypoint))
