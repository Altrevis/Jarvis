#!/usr/bin/env node
// Modèle CLI Node du labo : un petit outil en ligne de commande. Ses options
// sont lues par parseArgs, inclus dans Node : rien à installer.
//
// Essaie dans le champ « arguments » : --nom Ada --fois 2 --majuscules
const { parseArgs } = require("node:util");

const { values } = parseArgs({
  options: {
    nom: { type: "string", short: "n", default: "monde" },
    fois: { type: "string", short: "f", default: "1" },
    majuscules: { type: "boolean", short: "m", default: false },
    aide: { type: "boolean", short: "h", default: false },
  },
});

if (values.aide) {
  console.log("Usage : node cli.js [--nom NOM] [--fois N] [--majuscules]");
  process.exit(0);
}

const fois = Number.parseInt(values.fois, 10);
if (!Number.isInteger(fois) || fois < 1) {
  console.error("--fois attend un nombre entier positif");
  process.exit(2);
}

let message = `Bonjour, ${values.nom} !`;
if (values.majuscules) {
  message = message.toUpperCase();
}
for (let i = 0; i < fois; i++) {
  console.log(message);
}
