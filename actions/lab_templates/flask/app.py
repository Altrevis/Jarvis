"""Modèle Flask du labo : une petite API de notes et sa page d'accueil.

Lance-le avec ▶ SERVEUR : Jarvis lui dit où écouter (LAB_SOCKET, ou LAB_HOST
et LAB_PORT) et l'ouvre sur http://127.0.0.1:<port>, sur ce PC seulement.

Essaie : GET /api/notes, puis
    curl -X POST -H "Content-Type: application/json" -d '{"texte": "salut"}' <adresse>api/notes
"""
import os

from flask import Flask, jsonify, request
from markupsafe import escape

app = Flask(__name__)
NOTES = ["Bienvenue dans le labo Flask"]      # en mémoire : repart à zéro à chaque lancement


@app.get("/")
def accueil():
    items = "".join(f"<li>{escape(note)}</li>" for note in NOTES)
    return (f"<h1>Labo Flask</h1><ul>{items}</ul>"
            f"<p>API : <a href='/api/notes'>/api/notes</a></p>")


@app.get("/api/notes")
def lister():
    return jsonify(NOTES)


@app.post("/api/notes")
def ajouter():
    texte = str((request.get_json(silent=True) or {}).get("texte", "")).strip()
    if not texte:
        return jsonify(erreur="le champ « texte » est vide"), 400
    NOTES.append(texte)
    return jsonify(NOTES), 201


if __name__ == "__main__":
    socket_file = os.environ.get("LAB_SOCKET")
    if socket_file:                               # labo coupé du réseau : un fichier socket
        app.run(host=f"unix://{socket_file}")
    else:
        app.run(host=os.environ.get("LAB_HOST", "127.0.0.1"),
                port=int(os.environ.get("LAB_PORT", "5000")))
