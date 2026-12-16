"""
Response personas (AMELIORATIONS.md #15): the tone and length of the answers.

One persona is active at a time. Its instruction goes into the Live session's
system prompt, right after the identity (main.py, _build_config); a change in
the middle of a conversation is sent to the session as a short [STYLE]
message instead, so the conversation is not cut by a reconnect.

It is chosen in the window only (the STYLE pill, Customise). There is no
voice tool for it: a tool's declaration is sent with every session too, and
this one cost 69 tokens — more than the instructions themselves.

Each instruction is paid for at every session start: keep it under 80 tokens
(the whole persona costs < 100 with its header). Standard adds nothing.
Instructions are in English like core/prompt.txt; the model still answers in
the language the user speaks.
"""
from __future__ import annotations

# key → (label shown in the window, instruction for the model)
PERSONAS: dict[str, tuple[str, str]] = {
    "standard": ("Standard", ""),
    "concis": (
        "Concis",
        "Be concise: one or two short sentences, the answer first. No preamble, "
        "no recap, no offer of more help. Give details only when asked.",
    ),
    "pedagogue": (
        "Pédagogue",
        "Teach: explain step by step in plain words, define each technical term "
        "the first time, give one concrete example, then check understanding "
        "with one short question.",
    ),
    "prof": (
        "Prof de révision",
        "Revision coach: recall the key points, then quiz one question at a "
        "time and wait for the answer. Quiz only on material the user gave you; "
        "with none, ask for it, never invent a course.",
    ),
    "formel": (
        "Formel (soutenance)",
        "Formal register, as in front of a jury: precise, polished, no jokes or "
        "slang. Structure each answer: context, main point, short conclusion.",
    ),
}

DEFAULT = "standard"


def active() -> str:
    """The saved persona, or the default if the saved one no longer exists."""
    from memory.config_manager import get_persona
    key = get_persona()
    return key if key in PERSONAS else DEFAULT


def label(key: str = "") -> str:
    return PERSONAS.get(key or active(), PERSONAS[DEFAULT])[0]


def prompt_block(key: str = "") -> str:
    """What _build_config adds after the identity; '' for Standard."""
    text = PERSONAS.get(key or active(), PERSONAS[DEFAULT])[1]
    return f"[RESPONSE STYLE]\n{text}\n\n" if text else ""


def style_message(key: str) -> str:
    """The message sent to a running session when the persona changes from
    the window — the model takes the new style without a reconnect."""
    lbl, text = PERSONAS.get(key, PERSONAS[DEFAULT])
    rule = text or ("Back to your normal style: drop any style asked for "
                    "earlier in this conversation.")
    return (f"[STYLE] From now on: {rule} Reply only with a few words "
            f"confirming the switch to \"{lbl}\", in the user's language.")


def save(key: str) -> None:
    from memory.config_manager import save_persona
    save_persona(key if key in PERSONAS else DEFAULT)
