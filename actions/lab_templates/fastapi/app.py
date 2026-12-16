"""Modèle FastAPI du labo : une petite API de notes.

Lance-le avec ▶ SERVEUR : Jarvis lui dit où écouter (LAB_SOCKET, ou LAB_HOST
et LAB_PORT) et l'ouvre sur http://127.0.0.1:<port>, sur ce PC seulement.
La documentation interactive est sur /docs (ton navigateur y charge Swagger UI
depuis internet).
"""
import os

import uvicorn
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

app = FastAPI(title="Labo FastAPI")
NOTES: list[str] = ["Bienvenue dans le labo FastAPI"]   # en mémoire seulement


class Note(BaseModel):
    texte: str


@app.get("/")
def accueil() -> dict:
    return {"message": "Labo FastAPI", "notes": len(NOTES), "documentation": "/docs"}


@app.get("/notes")
def lister() -> list[str]:
    return NOTES


@app.post("/notes", status_code=201)
def ajouter(note: Note) -> list[str]:
    texte = note.texte.strip()
    if not texte:
        raise HTTPException(status_code=400, detail="le texte est vide")
    NOTES.append(texte)
    return NOTES


if __name__ == "__main__":
    socket_file = os.environ.get("LAB_SOCKET")
    if socket_file:                               # labo coupé du réseau : un fichier socket
        uvicorn.run(app, uds=socket_file)
    else:
        uvicorn.run(app, host=os.environ.get("LAB_HOST", "127.0.0.1"),
                    port=int(os.environ.get("LAB_PORT", "8000")))
