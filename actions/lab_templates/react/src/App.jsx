// Composant principal du labo : une liste de notes. Modifie-le, la page se
// recharge toute seule.
import React, { useState } from "react";

export default function App() {
  const [notes, setNotes] = useState(["Bienvenue dans le labo React"]);
  const [texte, setTexte] = useState("");

  function ajouter(event) {
    event.preventDefault();
    const propre = texte.trim();
    if (propre) {
      setNotes([...notes, propre]);
      setTexte("");
    }
  }

  return (
    <main>
      <h1>Labo React + Vite</h1>
      <form onSubmit={ajouter}>
        <input value={texte} onChange={(e) => setTexte(e.target.value)} placeholder="Une note…" />
        <button type="submit">Ajouter</button>
      </form>
      <ul>
        {notes.map((note, i) => (
          <li key={i}>{note}</li>
        ))}
      </ul>
    </main>
  );
}
