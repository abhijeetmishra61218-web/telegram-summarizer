"""
Provider-agnostic summarization entry point.

LLM calls go through app.services.llm_router, which tries multiple free-tier
providers in order and falls back automatically if one is rate-limited.
"""

from dataclasses import dataclass
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from app.services.llm_router import call_llm, AllProvidersExhaustedError

IST = ZoneInfo("Asia/Kolkata")
TIMESTAMP_GAP_MINUTES = 20


@dataclass
class SummaryRequest:
    chat_title: str
    messages: list[dict]  # each: {sender, text, sent_at (optional datetime)}
    summary_type: str
    language: str


def _format_ist(dt: datetime) -> str:
    return dt.astimezone(IST).strftime("%I:%M %p").lstrip("0") + " IST"


def _format_messages_for_prompt(messages: list[dict]) -> str:
    lines = []
    last_sent_at: datetime | None = None

    for m in messages:
        sender = m["sender"] or "Unknown"
        text = m["text"] or ""
        if not text.strip():
            continue

        sent_at = m.get("sent_at")
        if sent_at and last_sent_at and (sent_at - last_sent_at) >= timedelta(minutes=TIMESTAMP_GAP_MINUTES):
            lines.append(f"[Time gap — next message sent at {_format_ist(sent_at)}]")

        lines.append(f"{sender}: {text}")
        if sent_at:
            last_sent_at = sent_at

    return "\n".join(lines)


async def _call_llm(prompt: str, max_tokens: int = 1024) -> str:
    try:
        return await call_llm(prompt, max_tokens=max_tokens)
    except AllProvidersExhaustedError:
        return (
            "All my free AI providers are busy right now — please try again "
            "in a minute or two."
        )


async def generate_summary(request: SummaryRequest) -> str:
    if not request.messages:
        return "I don't have any messages stored yet for this range."

    depth_instructions = {
        "quick": "Give a very short overview of only the most important things that happened.",
        "mbm": (
            "This must be a genuinely DETAILED, message-by-message narration, not a condensed "
            "summary. Walk through the conversation in full — every distinct exchange, topic "
            "change, and back-and-forth, in the order it happened, grouping only messages that "
            "are literally part of the same exchange. Do not compress multiple separate exchanges "
            "into one sentence. If in doubt, err toward longer and more thorough rather than "
            "shorter — this should read like someone who was there is walking a friend through "
            "everything that was said, not like a 3-line recap."
        ),
    }

    conversation_text = _format_messages_for_prompt(request.messages)

    if request.summary_type == "mbm":
        max_tokens = min(4096, 600 + len(request.messages) * 25)
    else:
        max_tokens = 500

    prompt = (
        f"You are summarizing a Telegram group chat called '{request.chat_title}'.\n"
        f"Respond ONLY in: {request.language}. Do not mix in English unless the language is Hinglish.\n"
        f"{depth_instructions.get(request.summary_type, depth_instructions['quick'])}\n"
        "Match the group's actual tone and register — this is a casual Indian friend-group chat, not a "
        "corporate memo. Keep slang, casual/friendly cursing, and playful insults between members "
        "exactly as they'd naturally come up in a spoken recap — don't sanitize, formalize, or censor "
        "them out. This only applies to the normal banter/roasting register of a friend group; if the "
        "messages contain genuine harassment or targeted abuse rather than friendly banter, summarize "
        "that neutrally instead of repeating it verbatim.\n"
        "These messages are Hinglish (Hindi/Urdu written in Roman script mixed with English). Common "
        "Hindi/Urdu slang and abuse words are sometimes spelled the same as unrelated English words "
        "(e.g. 'sale' usually means 'saale', an abusive/friendly term of address, NOT a discount sale; "
        "'kal' means yesterday/tomorrow, not a name). Always read words in their Hindi/Hinglish sense "
        "first, based on context, rather than defaulting to the English meaning.\n"
        "Sender names may have extra junk mixed in — emojis, promotional text, bot tags like "
        "'@somebot', ad slogans, etc. — because that's what the person set as their Telegram display "
        "name, not because they typed it in chat. Extract and use only the actual person's real name, "
        "and silently ignore the promotional/bot-tag junk around it.\n"
        "Every so often (not every time, and not the same way twice — keep it varied and natural, not "
        "a pattern) you can playfully add a light honorific or nickname flavor when mentioning someone "
        "by name (like adding 'ji' after a surname), just for fun and to keep the recap entertaining — "
        "but don't force it onto every single name mention, that gets boring fast.\n"
        "The conversation below occasionally includes a bracketed marker like "
        "'[Time gap — next message sent at 9:20 PM IST]' right before a message. That marker means a "
        "noticeable gap (about 20+ minutes) passed before that message was sent. When you hit one of "
        "these markers, briefly note that time passed before continuing (e.g. 'then, about 20 minutes "
        "later at 9:20 PM IST, ...'), using the exact time given in the marker. Do NOT mention, invent, "
        "or estimate any other timestamps or clock times anywhere else in your response — only the "
        "times given in these markers, and only right where they appear. Everywhere else, narrate the "
        "sequence naturally using words like 'first', 'then', 'after that', 'later'.\n"
        "Write in natural spoken sentences, not bullet points or headers, since this may be read aloud.\n"
        "Never state something happened unless it's clearly present in the messages below. "
        "Distinguish between someone suggesting, discussing, and actually deciding something.\n\n"
        f"Messages (in chronological order):\n{conversation_text}"
    )

    return await _call_llm(prompt, max_tokens=max_tokens)


@dataclass
class VibeRequest:
    person_name: str
    chat_title: str
    messages: list[str]
    language: str


async def generate_vibe(request: VibeRequest) -> str:
    if not request.messages:
        return f"I don't have any messages from {request.person_name} yet in this group."

    messages_text = "\n".join(f"- {m}" for m in request.messages if m.strip())

    prompt = (
        f"You are giving a fun, punchy 'vibe check' on a member of the Telegram group "
        f"'{request.chat_title}' named {request.person_name}, based only on their own messages "
        f"below.\n"
        f"Respond ONLY in: {request.language}. Do not mix in English unless the language is Hinglish.\n"
        "Write a short, energetic, roast-adjacent personality recap — funny, a bit teasing, full "
        "of personality, the kind of thing that makes the group laugh and say 'haha true'. "
        "Base it on real patterns you notice in their messages (what they talk about, their "
        "energy, habits, catchphrases, running jokes, whatever stands out).\n"
        "Hard limits: no sexual content or sexual insults, no slurs, nothing designed to actually "
        "humiliate or demean the person — keep the teasing affectionate and clearly good-natured, "
        "the kind of roast a close friend would find funny, not hurtful. If you don't have enough "
        "to go on, say so briefly instead of making things up.\n"
        "Write 3-5 sentences, natural spoken style, no bullet points or headers.\n\n"
        f"{request.person_name}'s messages:\n{messages_text}"
    )

    return await _call_llm(prompt, max_tokens=350)
