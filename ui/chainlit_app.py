"""Chainlit demo UI. Calls the FastAPI service; keeps the conversation history for follow-ups."""

import os

import chainlit as cl
import httpx

API_URL = os.getenv("API_URL", "http://localhost:8000")
MAX_HISTORY = 4


@cl.on_chat_start
async def start() -> None:
    cl.user_session.set("history", [])


@cl.on_message
async def on_message(message: cl.Message) -> None:
    history: list[str] = cl.user_session.get("history") or []

    async with httpx.AsyncClient(base_url=API_URL, timeout=120) as client:
        try:
            response = await client.post(
                "/ask", json={"question": message.content, "history": history[-MAX_HISTORY:]}
            )
            response.raise_for_status()
        except httpx.HTTPError as exc:
            await cl.Message(content=f"Erreur de l'API : {exc}").send()
            return

    data = response.json()
    history.append(message.content)
    cl.user_session.set("history", history)

    statut = data["statut"]
    badge = "✅" if statut == "RÉPONDU" else "⛔"
    sources = " · ".join(data.get("sources") or []) or "aucune"
    lines = [
        f"{badge} **{statut}**",
        "",
        data["reponse"],
        "",
        f"**Sources :** {sources}",
        f"**Texte appliqué :** {data.get('regime', '-')}",
    ]
    if data.get("question_reformulee"):
        lines.append(f"**Question comprise :** {data['question_reformulee']}")
    if data.get("guardrail_flags"):
        lines.append(f"**Contrôles :** {', '.join(data['guardrail_flags'])}")

    await cl.Message(content="\n".join(lines)).send()
