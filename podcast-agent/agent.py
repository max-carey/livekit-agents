"""
---
title: Podcast Agent
category: basics
tags: [audio, playback, podcast]
difficulty: beginner
description: Minimal agent that plays a pre-recorded podcast on demand.
---
"""
import logging
from pathlib import Path
from dotenv import load_dotenv
from livekit.agents import JobContext, WorkerOptions, cli
from livekit.agents.llm import function_tool
from livekit.agents.voice import Agent, AgentSession, RunContext
from livekit.agents.utils.audio import audio_frames_from_file
from livekit.plugins import silero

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


class PodcastAgent(Agent):
    def __init__(self) -> None:
        super().__init__(
            instructions="""
                You are a podcast playback assistant. You have one episode available:
                "Building the Future - Behind the Scenes".

                When the user asks to play, hear, or start the podcast, call
                play_podcast(). After it finishes, briefly confirm playback is done.
                Keep your own replies short.
            """,
            stt="assemblyai/universal-streaming",
            llm="openai/gpt-4.1-mini",
            tts="elevenlabs/eleven_turbo_v2_5:Xb7hH8MSUJpSbSDYk0k2",
            vad=silero.VAD.load(),
        )

    @function_tool
    async def play_podcast(self, context: RunContext):
        """Play the 'Building the Future' podcast episode."""
        if not PODCAST_PATH.exists():
            return None, f"Podcast file not found at {PODCAST_PATH}"

        logger.info(f"Playing podcast: {PODCAST_PATH}")
        # TODO: file an issue with livekit-agents — docs say `text` is optional
        # when `audio` is provided, but the Python signature requires it. Passing
        # "" as a workaround so this stays an audio-only playback.
        await self.session.say(
            "",
            audio=audio_frames_from_file(
                str(PODCAST_PATH), sample_rate=48000, num_channels=1
            ),
            add_to_chat_ctx=False,
        )
        return None, "Podcast playback complete."

    async def on_enter(self):
        await self.session.say(
            "Welcome. Say 'play the podcast' anytime to start the episode."
        )


async def entrypoint(ctx: JobContext):
    session = AgentSession()
    await session.start(agent=PodcastAgent(), room=ctx.room)


if __name__ == "__main__":
    cli.run_app(WorkerOptions(entrypoint_fnc=entrypoint))
