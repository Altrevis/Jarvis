// Serveur de développement du labo React : Vite branché sur un serveur http à
// soi, pour écouter là où Jarvis le demande — un fichier socket (LAB_SOCKET)
// quand le labo est coupé du réseau, sinon 127.0.0.1:LAB_PORT. Le
// rechargement à chaud passe par la même connexion.
//
// Lance-le avec ▶ SERVEUR, puis modifie src/App.jsx : la page suit.
import http from "node:http";
import { createServer } from "vite";

const server = http.createServer();
const vite = await createServer({
  server: { middlewareMode: true, hmr: { server } },
  appType: "spa",
});
server.on("request", vite.middlewares);

const pret = () => console.log("Vite prêt");
if (process.env.LAB_SOCKET) {
  server.listen(process.env.LAB_SOCKET, pret);
} else {
  server.listen(Number(process.env.LAB_PORT || 5173), process.env.LAB_HOST || "127.0.0.1", pret);
}
