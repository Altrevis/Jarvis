// Modèle API Express du labo : une petite API de notes en JSON.
//
// Lance-le avec ▶ SERVEUR : Jarvis lui dit où écouter (LAB_SOCKET, ou
// LAB_HOST et LAB_PORT) et l'ouvre sur http://127.0.0.1:<port>, sur ce PC
// seulement.
const express = require("express");

const app = express();
app.use(express.json());

const notes = ["Bienvenue dans le labo Express"]; // en mémoire seulement

app.get("/", (req, res) => {
  res.json({ message: "Labo Express", notes: notes.length, api: "/api/notes" });
});

app.get("/api/notes", (req, res) => res.json(notes));

app.post("/api/notes", (req, res) => {
  const texte = String(req.body?.texte ?? "").trim();
  if (!texte) {
    return res.status(400).json({ erreur: "le champ « texte » est vide" });
  }
  notes.push(texte);
  res.status(201).json(notes);
});

const pret = () => console.log("Express prêt");
if (process.env.LAB_SOCKET) {
  app.listen(process.env.LAB_SOCKET, pret); // labo coupé du réseau : un fichier socket
} else {
  app.listen(Number(process.env.LAB_PORT || 3000), process.env.LAB_HOST || "127.0.0.1", pret);
}
