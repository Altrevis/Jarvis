# Jarvis — idées retenues

Feuille de route des 18 idées choisies le 15 décembre 2026 dans
[présentation/Jarvis-idees.pdf](présentation/Jarvis-idees.pdf). Les numéros
sont ceux du deck : **#19** ici est la carte #19 là-bas.

Chaque idée est une fiche autonome : ce qu'on veut voir, où en est le code
aujourd'hui, ce qu'il faut construire, les fichiers touchés, quand c'est fini,
et les pièges connus. Les noms de classes et de fonctions servent de repères
(pas les numéros de ligne, qui bougent).

---

## Comment s'en servir

1. Choisir une idée dans le tableau ci-dessous, de préférence dans l'ordre des lots.
2. La demander à Claude, par exemple :

   > Lis AMELIORATIONS.md, la fiche #19 et les règles communes, puis
   > implémente-la. Vérifie chaque critère de fin et dis-moi ceux qui ne
   > sont pas tenus.

3. Une fois l'idée livrée, passer son statut à **fait** dans le tableau et
   noter en bas de sa fiche ce qui a changé par rapport au plan.

---

## Vue d'ensemble

Effort : ● quelques heures · ●● quelques jours · ●●● une semaine ou plus
(estimations, à affiner avec le module Chiffrage).

| #   | Idée                                  | Type      | Effort | Lot | Dépend de          | Statut  |
|-----|---------------------------------------|-----------|--------|-----|--------------------|---------|
| #14 | Sous-titres en direct                 | Graphique | ●      | 1   | —                  | **fait** (Live à vérifier) |
| #15 | Personnalités de réponse              | Fonction  | ●      | 1   | —                  | **fait** (Live à vérifier) |
| #10 | Transitions animées                   | Graphique | ●      | 1   | —                  | **fait** |
| #19 | Recherche dans les souvenirs          | Fonction  | ●      | 1   | —                  | **fait** |
| #24 | « Mes données »                       | Fonction  | ●      | 1   | (#50 si présent)   | **fait** |
| #38 | Partager vers Jarvis                  | Fonction  | ●      | 3   | —                  | à faire |
| #21 | Groupes et couleurs (graphe)          | Graphique | ●●     | 2   | —                  | **fait** |
| #20 | Liens suggérés (graphe)               | Fonction  | ●●     | 2   | #19                | **fait** (à relire sur la vraie mémoire) |
| #25 | Emploi du temps                       | Fonction  | ●●     | 2   | (#37 pour le tél.) | à faire |
| #50 | Journal des actions                   | Graphique | ●●     | 2   | —                  | **fait** (Live à vérifier) |
| #9  | Écran de veille                       | Graphique | ●●     | 2   | #25, (#14)         | à faire |
| #41 | L'œil du téléphone                    | Fonction  | ●●     | 3   | #38                | à faire |
| #37 | Notifications sur le téléphone        | Fonction  | ●●     | 3   | —                  | à faire |
| #7  | Globe géographique                    | Graphique | ●●     | 3   | —                  | **fait** (Live à vérifier) |
| #35 | Modèles de laboratoire                | Fonction  | ●●     | 3   | —                  | **fait** (Live à vérifier) |
| #34 | Terminal et diagnostics (Éditeur)     | Fonction  | ●●●    | 4   | —                  | **fait** (Windows/macOS à lancer) |
| #33 | Git dans l'Éditeur, façon GitKraken   | Fonction  | ●●●    | 4   | (#34), (#50)       | **fait** (défilement à voir à l'écran) |
| #28 | Mails                                 | Fonction  | ●●●    | 4   | (#37)              | à faire |

Entre parenthèses : utile mais pas bloquant.

**Lot 1, vite visible** : petites idées, effet immédiat, aucune dépendance.
**Lot 2, mémoire et journée** : le graphe mémoire et l'organisation au quotidien.
**Lot 3, téléphone et globe** : le mode mobile s'enrichit, le cœur réagit au monde.
**Lot 4, gros chantiers** : à chiffrer et découper avant de s'y lancer.

> #33 passe de ●● (deck) à ●●● : un client Git complet façon GitKraken est
> bien plus gros que le « diff + message de commit » de la carte d'origine.

---

## Règles communes

À respecter pour chaque idée. Elles viennent de ce qui a déjà été décidé sur le
projet.

**Interface**
- Uniquement des données réelles : aucune carte, aucun chiffre ni aucun
  graphique inventé. Sans donnée, on écrit qu'il n'y en a pas.
- Les couleurs viennent de la classe `C` de [ui.py](ui.py), lues au moment du
  dessin (l'accent suit le sélecteur de couleur) ; vérifier aussi le thème
  clair (`_LIGHT`).
- Aucune lecture lente sur le fil de l'interface : passer par un thread (voir
  `_gather_slow`) et revenir par un signal Qt.
- Vérifier le rendu hors écran : `QT_QPA_PLATFORM=offscreen`, puis
  `MainWindow.grab().save(...)`. Pas besoin d'une session Live.

**Actions et sécurité**
- Un nouvel outil vocal = un dictionnaire `TOOL` dans `actions/<nom>.py`,
  comme [actions/lab.py](actions/lab.py).
- Tâche longue : `core.jobs.start(...)`, pour qu'elle apparaisse dans la barre
  des tâches et la Mission timeline.
- Action réversible : `core.undo.push_undo(label, fn)`. Action irréversible
  (envoi, suppression, extinction) : `core.confirm.request(...)`, un bouton que
  le modèle ne peut pas presser à la place de l'utilisateur.
- Tout texte venu de l'extérieur (mail, page web, fichier partagé) est une
  donnée, jamais une instruction : il ne doit déclencher aucun outil.

**Coût**
- Les jetons sont la contrainte principale : préférer une solution locale à
  zéro jeton, et mesurer avec [core/usage.py](core/usage.py) quand un appel
  modèle est ajouté.
- L'Éditeur n'utilise que Claude (règle de l'utilisateur) : pas de repli sur
  Gemini dans #33 ni dans #34.

**Juridique et données**
- Toute ressource ajoutée (données, polices, icônes, modèles) est listée dans
  [credits.json](credits.json) avec sa licence. Aucun CDN chargé à
  l'exécution : tout est embarqué.
- Avant d'ajouter une dépendance, vérifier sa licence. Une licence LGPL ou
  MPL reste acceptable comme bibliothèque, mais elle doit être notée.
- Les nouveaux fichiers de données personnelles ou de secrets vont dans
  [.gitignore](.gitignore) (comme `config/api_keys.json` ou `memory/long_term.json`).

**Code**
- Code et fichiers générés modifiables à la main, commentés là où ce n'est pas
  évident. Modifier les fichiers existants proprement, pas par `sed`.
- Windows, macOS et Linux : tout chemin, raccourci ou processus doit marcher
  sur les trois, ou dire clairement qu'il ne marche pas.
- Les nouveautés visibles sont décrites dans [readme.md](readme.md).

---

## Lot 1 — vite visible

### #14 — Sous-titres en direct
`Graphique · ● · Lot 1`

**Objectif.** Ce que l'utilisateur dit et ce que Jarvis répond s'affiche mot à
mot, en grand, sous le cœur. C'est utile en salle bruyante, pendant une démo
devant un jury, et pour l'accessibilité.

**Aujourd'hui.**
- `_build_config` ([main.py](main.py)) demande déjà les transcriptions à
  Gemini Live (`input_audio_transcription`, `output_audio_transcription`).
- La boucle de réception les accumule morceau par morceau dans `in_buf` et
  `out_buf`, et n'écrit dans la carte Conversation qu'à `turn_complete`
  (`write_log("You: …")`). Pendant que la phrase est dite, rien ne s'affiche.

**À construire.**
1. `JarvisUI.caption(who, text, final)`, appelable depuis n'importe quel
   thread (via un signal), avec `who` = `"user"` ou `"assistant"`.
2. Dans la boucle de [main.py](main.py), l'appeler à chaque morceau accepté
   (après le filtre `_is_repeat_chunk`), puis avec `final=True` à
   `turn_complete`. Vider les sous-titres quand `self._interrupted` est vrai.
3. Un widget `_CaptionBar` sous `HudCanvas` : deux lignes au maximum, les
   derniers mots, l'utilisateur en `TEXT_MED` et Jarvis en `WHITE`. Il
   s'efface 4 s après la fin de la phrase.
4. Un réglage « Sous-titres » dans le menu ⚙ (clé `captions` via
   [memory/config_manager.py](memory/config_manager.py)), avec une taille
   « grand » pour les démos.

**Fichiers.** main.py, ui.py, memory/config_manager.py.

**Critères de fin.**
- [ ] Les mots apparaissent pendant que la phrase est dite, pas après.
      *Codé (un appel par morceau reçu), pas encore vu dans une session Live.*
- [ ] Aucun mot en double (les morceaux répétés de l'API sont filtrés).
      *Codé (même filtre que la carte Conversation), à vérifier en Live.*
- [x] Une réponse interrompue (Échap, STOP) efface ses sous-titres.
      *`interrupt()` les vide ; l'effacement est vérifié hors écran.*
- [x] Le réglage persiste après redémarrage ; lisible en thème clair.

**Pièges.** Ne pas afficher l'écho de la voix de Jarvis comme une phrase de
l'utilisateur ([core/echo.py](core/echo.py) le filtre déjà en amont : ne pas
le contourner).

**Livré le 15 décembre 2026 — écarts par rapport au plan.**
- `_CaptionBar` n'est pas un widget sous `HudCanvas` dans la mise en page :
  c'est un calque posé sur le bas de la scène du cœur, transparent à la
  souris. Ainsi le cœur ne bouge pas quand une phrase s'affiche.
- Deux tailles : 17 px (normal) et 27 px (grand), 980 px de large au plus,
  avec l'étiquette VOUS ou le nom de l'assistant. Quand le texte dépasse deux
  lignes, on garde la fin, précédée de « … ».
- Le réglage est une ligne du menu ⚙ (« SOUS-TITRES : NORMAL / GRAND / OFF »,
  un clic passe au suivant).
- Les morceaux de réponse sont ignorés une fois la réponse interrompue, ou
  quand ils répètent un texte déjà écrit (`_last_out_logged`).
- À tester en session Live : les deux premiers critères.

---

### #15 — Personnalités de réponse
`Fonction · ● · Lot 1`

**Objectif.** Choisir le ton et la longueur des réponses : *Standard*,
*Concis*, *Pédagogue*, *Prof de révision*, *Formel (soutenance)*. On le
change à la voix (« passe en mode concis ») ou dans Customise.

**Aujourd'hui.** `_load_system_prompt()` lit
[core/prompt.txt](core/prompt.txt) et `_build_config` y ajoute l'identité,
l'heure et la mémoire. Changer de voix reconnecte la session sans garder le
contexte (`request_reconnect(keep_context=False)` dans `_on_voice_change`).

**À construire.**
1. Un dictionnaire `PERSONAS` (nom, libellé, consigne de 80 jetons au plus)
   dans un module dédié, par exemple `core/persona.py`.
2. La clé `persona` dans config_manager (`get_persona` / `save_persona`).
3. Dans `_build_config`, ajouter la consigne de la personnalité active après
   l'identité.
4. Changement en cours de conversation **sans reconnexion** : envoyer à la
   session un court message texte du type
   `[STYLE] À partir de maintenant : …`, puis enregistrer le choix pour les
   sessions suivantes.
5. Un outil vocal `persona` (`set` / `list`), un sélecteur dans Customise et
   une pastille dans la barre du haut qui montre la personnalité active.

**Fichiers.** core/persona.py (nouveau), main.py, ui.py,
memory/config_manager.py, actions/persona.py (outil).

**Critères de fin.**
- [ ] « Passe en mode concis » change les réponses suivantes, sans coupure.
      *Abandonné à la voix : l'outil vocal a été retiré pour rester sous
      100 jetons (décision de l'utilisateur, 15 décembre 2026). Le style se
      change dans la pastille STYLE ou dans Customise. Le changement en cours
      de conversation, sans coupure, est codé mais pas encore essayé en
      session Live.*
- [x] Le choix survit au redémarrage et apparaît dans Customise.
- [x] Le surcoût par session est mesuré (core/usage.py) et reste sous 100 jetons.
      *Mesuré avec `count_tokens` (gemini-3.5-flash-lite), pas avec
      core/usage.py : 0 (Standard), 38 (Concis, Pédagogue, Formel), 49 (Prof).
      Sans l'outil vocal, il n'y a plus de déclaration à ajouter.*

**Pièges.** Les consignes s'ajoutent à chaque session : rester très court.
Le mode « Prof » ne doit pas inventer de quiz sur un cours qu'il n'a pas.

**Livré le 15 décembre 2026 — écarts par rapport au plan.**
- Pas d'outil vocal `persona`. Il avait été livré avec un seul paramètre
  (déclaration réduite de 159 à 69 jetons), puis retiré le jour même : sa
  déclaration partait à chaque session, même sans changer de style, et
  coûtait plus que les consignes. Dire « sois plus concis » peut encore
  marcher pour la conversation en cours, comme toute demande, mais rien n'est
  enregistré.
- Un choix fait dans l'interface (pastille STYLE ou Customise) envoie
  `[STYLE] From now on: …` avec `turn_complete=True` : le modèle confirme en
  quelques mots. Si Jarvis dort (mot de réveil), le message attend le réveil.
- La pastille « STYLE · … » est à côté de SYSTEM STATUS ; un clic ouvre un
  menu (● sur le style actif).

---

### #10 — Transitions animées
`Graphique · ● · Lot 1`

**Objectif.** Les pages glissent et apparaissent en fondu, les cartes du
tableau de bord s'allument en cascade. Une option « Réduire les animations »
coupe tout.

**Aujourd'hui.** `MainWindow._set_page` change la page d'un coup
(`_mode_stack.setCurrentWidget`).

**À construire.**
1. Un helper `_transition(old, new)` : capturer l'ancienne page avec
   `grab()` dans un `QLabel` posé par-dessus, changer de page, puis animer ce
   cliché (opacité 1 → 0) et la nouvelle page (décalage de 24 px → 0) avec
   `QPropertyAnimation`, en 220 ms et en `OutCubic`.
2. Au retour au Command Center, faire apparaître les cartes avec 40 ms
   d'écart entre chacune.
3. La clé `reduce_motion` dans config_manager et un interrupteur dans Customise.

**Fichiers.** ui.py, memory/config_manager.py.

**Critères de fin.**
- [x] Passer d'une page à l'autre prend 250 ms au plus, sans clignotement.
      *Mesuré hors écran : la page finale est en place vers 230 à 245 ms, et
      le calque est retiré à 262–269 ms (captures comprises). Le retour au
      Command Center, avec sa cascade de 8 cartes, dure environ 530 ms :
      c'est voulu, et la page répond aux clics dès le début.*
- [x] Le graphe mémoire et l'Éditeur ne ralentissent pas pendant l'animation.
      *Ils ne sont pas animés (seulement leur capture) ; image la plus longue :
      4,7 ms vers le graphe, 21,4 ms vers l'Éditeur.*
- [x] « Réduire les animations » rend le changement instantané (2 à 20 ms).

**Pièges.** Animer un cliché, jamais la page vivante :
`QGraphicsOpacityEffect` sur le graphe (QGraphicsView) ou l'Éditeur coûte cher
à chaque image. Retirer l'effet à la fin de l'animation.

**Livré le 15 décembre 2026 — écarts par rapport au plan.**
- Un seul widget, `_PageTransition`, peint les deux captures (l'ancienne
  page s'efface, la nouvelle glisse de 24 px), piloté par un
  `QVariantAnimation`. Pas de `QLabel` ni de `QGraphicsOpacityEffect`. Il
  est opaque, transparent à la souris, et détruit à la fin.
- 180 ms au lieu de 220 : capturer les deux pages coûte 30 à 50 ms, qu'il
  fallait laisser dans les 250 ms.
- Cascade : chaque carte du tableau de bord est découpée une fois dans la
  capture, puis apparaît avec 40 ms d'écart (160 ms chacune, 10 px de montée).

---

### #19 — Recherche dans les souvenirs
`Fonction · ● · Lot 1`

**Objectif.** Un champ de recherche sur la page Graphe mémoire (raccourci
Ctrl+F). Un mot retrouve les faits, les titres, les résumés et les phrases
exactes des conversations ; un clic centre la vue sur le bloc et rouvre la
conversation à l'endroit de la phrase.

**Aujourd'hui.**
- `memory_graph.search(words, …)` sert `recall_memory` : elle rend des lignes
  de texte pour le modèle, pas des résultats navigables.
- Les tours de chaque conversation sont dans `memory/conversations/<id>.json`
  (`read_log`).
- `MemoryGraphPage` n'a pas de champ de recherche : son seul champ de texte
  sert à renommer un bloc.

**À construire.**
1. `memory_graph.find(query) -> list[Hit]`, avec `Hit` = (identifiant du
   bloc, type, extrait, numéro du tour). La recherche ignore la casse et les
   accents (même principe que `_fold` dans actions/lab.py). Classement : titre,
   puis résumé, puis tour ; les plus récents d'abord.
2. Un index mis en cache et reconstruit seulement quand `memory_graph.stamp()`
   change.
3. Dans `MemoryGraphPage`, un champ et une liste de résultats. Un clic sur un
   fait centre `_GraphView` sur le bloc et l'allume (même effet que le
   survol). Un clic sur un tour rouvre la conversation, fait défiler la carte
   Conversation jusqu'au tour et surligne les mots trouvés.

**Fichiers.** memory/memory_graph.py, ui.py (MemoryGraphPage,
carte Conversation), main.py (`on_open_conversation` avec un numéro de tour).

**Critères de fin.**
- [x] Taper « ydays » trouve les faits et les conversations qui en parlent,
      accents et majuscules ignorés (« YDAYS » et « ydays » : mêmes 59
      résultats ; « memoire » = « mémoire »).
- [x] Moins de 100 ms pour 200 conversations, l'interface ne gèle jamais.
      *Une recherche : 10 à 11 ms. L'index est construit une fois (97 ms) dans
      un thread, quand le champ prend le focus. Premiers résultats affichés
      en 185 ms, dont 120 ms d'attente de fin de frappe. Le plus long passage
      dans la boucle de l'interface : 51 ms.*
- [x] Zéro jeton : aucun appel à un modèle.

**Pièges.** Charger les fichiers de conversation à la demande, pas tous au
démarrage. L'index sert aussi à #20 : le concevoir réutilisable.

**Livré le 15 décembre 2026 — écarts par rapport au plan.**
- `Hit` porte aussi le champ trouvé (`where` : titre, résumé ou tour), qui
  parle (`who`) et le texte entier de la phrase. Tous les mots tapés doivent
  se trouver dans le même champ. Pour #20, `index_entries()` rend l'index.
- Le champ n'est pas dans la barre du haut, qui devenait trop étroite : il
  flotte en haut à gauche du graphe, et les résultats s'affichent dessous.
  Les lignes de résultats s'ajoutent par paquets de 15, pour ne pas geler
  l'interface.
- main.py ne reçoit pas de numéro de tour : la fenêtre garde la phrase
  cherchée (`_turn_to_show`) et, quand la conversation s'affiche, fait défiler
  jusqu'à elle et surligne les mots (`LogWidget.focus_text`).
- Échap vide la recherche.

---

### #24 — « Mes données »
`Fonction · ● · Lot 1`

**Objectif.** Un panneau qui exporte, en un clic, tout ce que Jarvis sait de
l'utilisateur sous une forme lisible, et qui efface tout en deux étapes :
c'est le droit d'accès et le droit à l'effacement du RGPD.

**Aujourd'hui.**
- `reset_memory()` ([memory/memory_manager.py](memory/memory_manager.py)) vide
  les faits et le graphe, mais garde des sauvegardes
  (`long_term.backup.json`, `memory_graph.backup.json`).
- Depuis la suppression du panneau MEMORY (15 décembre 2026), plus aucun
  bouton de l'interface n'efface tout.

**À construire.**
1. **Exporter** : une archive `Documents/JARVIS/mes-donnees-<date>.zip`
   contenant :
   - un `LISEZ-MOI.html` lisible : les faits, chaque conversation avec ses
     tours, les liens, les groupes (#21), le journal (#50) s'il existe ;
   - les fichiers bruts (`long_term.json`, `memory_graph.json`,
     `conversations/*.json`, `config/usage.json`) ;
   - **jamais** les secrets : ni clés API, ni jetons des téléphones, ni
     certificats.
   - Le panneau liste aussi, sans les inclure, les autres endroits où Jarvis
     écrit : synthèses de cours, labos, `Documents/JARVIS`.
2. **Tout effacer** : un premier clic ouvre l'avertissement, la seconde
   étape demande de taper EFFACER. Les sauvegardes sont supprimées aussi, sinon
   ce n'est pas un effacement. L'export est proposé juste avant.
3. Le panneau dit honnêtement ce qui ne s'efface pas d'ici : ce qui a déjà
   été envoyé à Gemini et à Claude, avec les liens vers leurs politiques de
   confidentialité.
4. À la voix, « efface tout ce que tu sais » passe par `core.confirm.request`.

**Fichiers.** memory/memory_manager.py (ou un nouveau `memory/my_data.py`),
ui.py (bouton dans la barre de la page Graphe mémoire), main.py (outil).

**Critères de fin.**
- [x] L'archive s'ouvre et se lit sans outil ; aucun secret dedans (vérifié
      par une recherche de « key », « token », « secret » dans le zip).
      *Test fait avec de fausses clés dans les réglages (Gemini, Claude,
      passerelle, mot de passe mail) : aucune ne se retrouve dans le zip.*
- [x] Après l'effacement : ni fait, ni bloc, ni conversation, ni sauvegarde ;
      Jarvis redémarre proprement.
      *Il ne reste que le fichier de réglages. La mémoire recrée ensuite ses
      fichiers normalement (un fait et une conversation enregistrés et
      retrouvés). La nouvelle session lancée par main.py (`_after_erase`)
      reste à voir en Live.*
- [x] Testé avec `GRAPH_PATH` et `MEMORY_PATH` redirigés vers un dossier de
      test, jamais sur la vraie mémoire. *Les compteurs de jetons et le
      fichier de réglages étaient redirigés aussi. Le test s'arrête si un
      chemin à effacer sort du dossier de test.*

**Livré le 15 décembre 2026 — écarts par rapport au plan.**
- Un nouveau module, [memory/my_data.py](memory/my_data.py) : `summary()`,
  `export()`, `erase_all()`, `elsewhere()`, `erasable_paths()`. Le panneau
  `MyDataOverlay` (ui.py) et l'outil `my_data`
  ([actions/personal_data.py](actions/personal_data.py)) l'utilisent tous les
  deux.
- L'archive contient en plus `config/compact.json` et un `reglages.json`
  nettoyé : toute clé dont le nom évoque key, token, secret, pass, auth,
  credential, cookie ou cert est retirée, à toutes les profondeurs. Le
  journal (#50, `memory/journal/`, dans le .gitignore) y est depuis le
  15 décembre, et « Tout effacer » le supprime.
- L'effacement supprime aussi les compteurs de jetons et le dossier
  `conversations/`. main.py abandonne la conversation en cours sans
  l'enregistrer (sinon elle remettrait un bloc dans le graphe vide) et ouvre
  une session neuve ; la fenêtre relit ses cartes et le graphe.
- Le bouton MES DONNÉES a fait réorganiser la barre du graphe : le titre est
  au-dessus des compteurs, les boutons à côté, et l'aide sur sa propre ligne.
  Avant, elle était coupée.
- Outil vocal : `export` agit tout de suite ; `erase` passe par
  `core.confirm.request` (sans interface, il refuse). Sa déclaration coûte
  69 jetons par session.
- Une conversation peut être en train d'être résumée par Gemini au moment de
  l'effacement (après ＋ NOUVELLE, par exemple). Elle ne revient pas ensuite :
  `my_data.unless_erased` l'écrit sous le verrou de l'effacement, et seulement
  si aucun effacement n'a eu lieu depuis qu'elle a été copiée. Testé avec un
  effacement et une sauvegarde lancés en même temps, 30 fois : aucun bloc
  restant.

---

## Lot 2 — mémoire et journée

### #21 — Groupes et couleurs dans le graphe
`Graphique · ●● · Lot 2`

**Objectif.** Encadrer des blocs dans une zone nommée et colorée (« Ydays »,
« Cours », « Perso »). On déplace le cadre et tout son contenu suit ; un
groupe replié devient un seul bloc.

**Aujourd'hui.** `memory/memory_graph.json` garde les blocs, les liens et leurs
positions (`places`, `place()`). Le bouton RÉORGANISER rapproche les blocs
liés.

**À construire.**
1. Données : une clé `groups` dans memory_graph.json, chaque groupe ayant un
   identifiant, un nom, une couleur, un rectangle, un état replié ou non et la
   liste de ses membres. Un bloc lâché dans un cadre en devient membre.
2. Scène : un `_GraphGroup` dessiné derrière les blocs (z négatif), avec son
   nom en haut à gauche, une poignée de redimensionnement et un bouton
   replier.
3. Création : clic droit sur le fond, « Nouveau groupe », ou sélection au
   lasso puis « Grouper ».
4. Couleurs : seulement celles de la palette (`PRI`, `PURPLE`, `GREEN`,
   `ACC`, `ACC2`, `RED`), pour rester dans le thème.
5. Replié : un bloc qui affiche le nom du groupe et son nombre de membres ;
   les liens vers les membres aboutissent au groupe.
6. RÉORGANISER respecte les groupes. `recall_memory` peut citer le groupe d'un
   souvenir, pour donner du contexte.

**Fichiers.** memory/memory_graph.py, ui.py (_GraphScene, _GraphView,
MemoryGraphPage).

**Critères de fin.**
- [x] Créer, renommer, colorer, replier, déplier et supprimer un groupe ;
      supprimer un groupe ne supprime pas ses blocs.
- [x] Déplacer un cadre de 20 blocs reste fluide. *Mesuré hors écran sur ce
      PC : environ 14 ms par pas de souris (5 ms de calcul, 9 ms de dessin),
      et 20 ms une seule fois au lâcher.*
- [x] Les groupes survivent au redémarrage et figurent dans l'export de #24.

**Pièges.** Ne jamais utiliser `QPainterPath.united` ni `pointAtPercent` à
chaque image (cela a déjà rendu les déplacements lents) : utiliser
`_bezier_points`. Les blocs sont mis en cache (`DeviceCoordinateCache`) : tout
changement visuel doit appeler `update()` ou `_repaint_blocks`.

**Livré le 15 décembre 2026 — écarts par rapport au plan.**
- `_GraphGroup` ne capte la souris que par sa barre de titre, son bord et sa
  poignée. À l'intérieur du cadre, glisser le fond déplace toujours la vue.
- Un bloc appartient à un seul groupe. Le lâcher dans un cadre l'y fait
  entrer, le lâcher dehors l'en fait sortir. Redimensionner un cadre lui
  donne les blocs libres qui se trouvent dedans.
- Renommer : double-clic sur le titre, ou clic droit → Renommer. Le nom se
  tape en place ; Échap annule.
- Créer : clic droit sur le fond → « Nouveau groupe ici » ; clic droit sur
  un bloc → « Nouveau groupe avec ce souvenir » ; Maj + glisser dessine un
  lasso, puis clic droit → « Grouper la sélection ».
- Pendant le glisser d'un cadre, les liens sont redessinés une seule fois
  par pas (`_GraphScene.batch`). Les suggestions de #20 se cachent et
  reviennent au lâcher : elles faisaient plus de la moitié du coût.
- RÉORGANISER range les blocs de chaque groupe ouvert dans son cadre (ajusté
  autour d'eux) et place les autres blocs hors des cadres. Un groupe replié
  n'est pas touché.
- Le compteur de la barre affiche aussi les groupes. La barre a été
  réorganisée : titre et boutons, puis compteurs, puis aide.

---

### #20 — Liens suggérés
`Fonction · ●● · Lot 2 · après #19`

**Objectif.** Jarvis propose en pointillés des liens entre blocs proches.
Un clic sur ✓ crée le lien, un clic sur ✕ l'écarte pour de bon. **Le lien
reste un choix de l'utilisateur** : rien ne se relie tout seul.

**Aujourd'hui.** Les liens se tracent à la main (`memory_graph.link`), et
`recall_memory` suit les liens existants.

**À construire.**
1. Calcul local, à zéro jeton : similarité TF-IDF (cosinus) sur le titre, le
   résumé et la valeur des faits, en ignorant les mots vides du français. Bonus
   pour un même jour ou des noms propres partagés. Trois suggestions au plus
   par bloc, au-dessus d'un seuil réglable. Réutiliser l'index de #19.
2. Calcul hors du fil de l'interface, relancé quand `stamp()` change.
3. Une clé `rejected` dans memory_graph.json : une paire écartée n'est plus
   jamais proposée.
4. Un `_GraphEdge` en pointillés violets (`PURPLE`) avec ✓ et ✕ au milieu, et
   un interrupteur « Suggestions » dans la barre de la page.
5. En option, un bouton explicite « Demander à Claude », qui affiche son coût.

**Fichiers.** memory/memory_graph.py, ui.py.

**Critères de fin.**
- [ ] Sur la vraie mémoire, les suggestions ont du sens (relu par
      l'utilisateur) et il n'y en a jamais plus de trois par bloc.
      *Jamais plus de trois : vérifié. Le sens reste à juger par
      l'utilisateur sur sa propre mémoire, que je n'ai pas lue.*
- [x] `recall_memory` **ne suit pas** les liens suggérés, seulement les liens
      acceptés. *Une suggestion n'est jamais écrite comme un lien.*
- [x] Une paire écartée ne revient pas, même après redémarrage.

**Livré le 15 décembre 2026 — écarts par rapport au plan.**
- `memory_graph.suggest()` calcule un TF-IDF avec numpy, compte le titre
  deux fois, et ne garde que les mots présents dans au moins deux blocs.
  Bonus : +0,05 pour deux conversations du même jour, +0,05 par nom propre
  commun (deux au plus). Le seuil vient de `graph_suggest_min` dans les
  réglages (0,22 par défaut).
- Il utilise l'index de #19 (`index_entries()`) et tourne dans un thread
  après chaque rechargement de la page : environ 90 ms pour 34 blocs,
  190 ms pour 300.
- ✓ et ✕ n'apparaissent qu'au survol de la suggestion ou de l'un de ses
  blocs, ou quand l'un d'eux est sélectionné. Sinon, un point violet marque
  le milieu : trente suggestions à la fois cachaient le graphe. L'infobulle
  donne les mots en commun.
- L'interrupteur SUGGESTIONS est enregistré dans `graph_suggestions`.
- Pas de bouton « Demander à Claude » (option) : il coûterait des jetons.

---

### #25 — Emploi du temps
`Fonction · ●● · Lot 2`

**Objectif.** Importer le calendrier de l'école. Le brief du matin annonce
les cours du jour, un rappel arrive avant chaque cours, et on peut demander
« c'est quoi mon prochain cours ? » ou « où est le cours de 14 h ? ».

**Aujourd'hui.**
- [actions/reminder.py](actions/reminder.py) programme des notifications du
  système (schtasks sous Windows, launchd sous macOS, `systemd-run
  --on-calendar` sous Linux).
- Le brief (`_send_startup_briefing` dans main.py) donne l'heure, la session
  précédente et les actualités. Aucun calendrier n'existe.

**À construire.**
1. `actions/calendar.py`, avec un outil vocal `calendar` (`today`,
   `tomorrow`, `week`, `next`, `where`).
2. Source : un fichier `.ics` déposé, ou une adresse d'abonnement ICS
   (rafraîchie toutes les 6 h). Comment le planning Ynov s'exporte reste à
   vérifier.
3. Lecture avec la bibliothèque `icalendar` (licence BSD). Pour les
   événements récurrents, vérifier la licence de `recurring-ical-events` avant
   de l'ajouter, ou gérer `RRULE` avec `dateutil.rrule`.
4. Cache : `config/calendar.json`, avec les 30 prochains jours (à ajouter au
   .gitignore). L'adresse ICS contient souvent un jeton privé : la ranger avec
   les secrets.
5. Brief : ajouter « Cours du jour » au message du brief.
6. Rappels : un minuteur interne à Jarvis, N minutes avant chaque cours (clé
   `course_reminder_minutes`, 15 par défaut), plutôt qu'une tâche système par
   cours. Le rappel part aussi sur le téléphone si #37 est fait.
7. Une carte ou une ligne « Prochain cours » sur le tableau de bord, reprise
   par l'écran de veille (#9).

**Fichiers.** actions/calendar.py (nouveau), main.py (brief), ui.py
(carte), memory/config_manager.py, .gitignore, requirements.txt.

**Critères de fin.**
- [ ] Un vrai export de l'emploi du temps de l'utilisateur se lit sans erreur.
- [ ] Les heures sont justes, changement d'heure compris (fuseau `TZID`,
      événements sur la journée entière).
- [ ] Le brief cite les cours du jour ; le rappel arrive à l'heure.

---

### #50 — Journal des actions
`Graphique · ●● · Lot 2`

**Objectif.** Une page JOURNAL qui montre tout ce que Jarvis a fait sur la
machine : fichiers, réglages, messages, commandes des agents, commandes
venues du téléphone. On peut filtrer, chercher, exporter, et annuler quand
c'est encore possible.

**Aujourd'hui.**
- [core/undo.py](core/undo.py) garde en mémoire vive les actions réversibles
  avec leur libellé (`history()`). Cette pile disparaît au redémarrage.
- `_execute_tool` (main.py) n'écrit `[JARVIS] 🔧 nom args` que dans la console.
- `core/claude.agent` reçoit les événements `stream-json` de la CLI, dont les
  `tool_use` des agents.

**À construire.**
1. `core/journal.py` : un fichier JSONL par mois,
   `memory/journal/<AAAA-MM>.jsonl` (à ajouter au .gitignore). Chaque entrée
   contient : l'heure, la source (`voice`, `typed`, `phone`, `agent`, `ui`),
   l'outil, les arguments, un résultat tronqué à 300 caractères, la réussite,
   la durée et l'identifiant d'annulation.
2. Les arguments sont nettoyés avant écriture : masquer tout champ qui
   ressemble à une clé, un mot de passe ou un jeton, et tronquer le corps des
   messages.
3. Branchements :
   - un seul point d'entrée dans `_execute_tool`, au début et à la fin, pour
     couvrir tous les outils vocaux ;
   - les `tool_use` des agents via `on_event` dans core/claude.py ;
   - `/api/command` côté téléphone.
4. `push_undo` renvoie un identifiant que le journal retient. Le bouton
   Annuler n'est actif que pour l'entrée qui est **en haut** de la pile, car
   la pile se défait dans l'ordre.
5. Page JOURNAL (une ligne dans la colonne de navigation) : une frise, des
   filtres (date, type, source, échecs seulement), une recherche, un panneau
   de détail, et un export CSV ou JSON.
6. Conservation : 90 jours par défaut, réglable. Le journal est inclus dans
   l'export et l'effacement de #24.

**Fichiers.** core/journal.py (nouveau), core/undo.py, main.py,
core/claude.py, dashboard/server.py, ui.py, .gitignore.

**Critères de fin.**
- [x] Une action vocale, une commande du téléphone et une étape d'agent
      apparaissent toutes les trois, avec leur source. Testé hors ligne :
      le vrai `_execute_tool` de main.py appelé avec des outils factices
      (sources voice, typed, phone), une étape d'agent passée par
      `journal.agent_tap`, la commande du téléphone écrite par
      `/api/command`. La page montre les cinq sources. **Pas encore vu dans
      une vraie session Gemini Live ni depuis un vrai téléphone.**
- [x] Aucun secret dans le journal (testé avec un faux mot de passe) :
      `Hunter2!xq` passé en champ `password`, dans une URL `user:pass@`,
      dans un texte « mot de passe est … », `--password=`, `API_KEY=`,
      `mysql -p…`, `Bearer …` et dans la commande Bash d'un agent ; absent du
      fichier, de l'export CSV et de l'export JSON.
- [x] Annuler depuis le journal équivaut à dire « annule » : les deux
      appellent `undo.undo_last()` ; testé dans les deux ordres (volume 35 →
      20 depuis la page, puis 20 → 50 par l'outil vocal `undo`). La page suit
      une annulation faite à la voix.

**Livré le 15 décembre 2026 — écarts par rapport au plan.**
- La page est dans un fichier à part, `ui_journal.py`, chargé à la première
  ouverture comme l'Éditeur, pour ne pas allonger ui.py.
- La source « phone » est posée par main.py au moment où il envoie la
  commande à Gemini, et pas seulement dans `/api/command`. Ainsi les outils
  que le modèle lance ensuite portent la bonne source. `/api/command` écrit
  en plus une ligne `command` (le texte demandé, coupé à 80 caractères).
  Quand le micro du téléphone est actif, ce qui est dit est noté
  « Téléphone », et non « Voix ».
- Les identifiants d'annulation partent de l'heure de lancement en
  millisecondes. Ils ne se répètent donc jamais d'un lancement à l'autre, et
  une ligne d'hier ne peut pas tomber sur une entrée de la pile d'aujourd'hui.
  `undo_last(expect_id=…)` refuse d'annuler si la ligne n'est plus en haut de
  la pile.
- Les étapes d'agent sont branchées une seule fois, dans `claude.agent()`.
  Le nom de la tâche est tiré du module qui l'a lancée (actions.scrum →
  « scrum »), sans toucher aux quinze appelants.
- `save_memory` est noté avec la catégorie et la clé seulement : la valeur
  reste dans la mémoire, pas dans un second fichier.
- Conservation réglable depuis la page (30 j, 90 j, 6 mois, 1 an ; clé
  `journal_days`). Le nettoyage tourne au lancement, hors du fil de
  l'interface, et réécrit aussi le mois limite.
- « Tout effacer » prend aussi le verrou du journal, pour qu'aucune ligne ne
  s'écrive dans un dossier en cours de suppression.
- Limite connue : un mot de passe que le modèle tape dans une fenêtre avec
  `computer_control` ressemble à n'importe quel texte. Il est coupé à 80
  caractères, mais pas masqué.
- Non fait : vérification sous Windows et macOS. Le code n'utilise que
  pathlib, json et Qt, sans rien de propre à Linux.

---

### #9 — Écran de veille
`Graphique · ●● · Lot 2 · après #25`

**Objectif.** Quand Jarvis dort ou que personne n'a touché la fenêtre depuis
N minutes, un écran d'ambiance prend la place : horloge géante, date,
prochain cours (#25), prochain rappel, tâches en fond. Le globe ralentit et la
lueur baisse. Une touche, un clic ou « Hey Jarvis » le réveille.

**Aujourd'hui.**
- FOCUS MODE (`MainWindow._toggle_focus` et `_apply_responsive`) range déjà
  les cartes.
- Avec le mot de réveil, Jarvis s'endort après 2 minutes de silence
  (« Sleeping — … » dans main.py) : c'est le déclencheur naturel.

**À construire.**
1. Un `_IdleScreen(QWidget)` dans `_mode_stack`, ou posé par-dessus le
   tableau de bord.
2. Détection d'inactivité : un filtre d'événements sur l'application (souris,
   clavier), l'état endormi de Jarvis, et aucune tâche en cours. Clé
   `idle_minutes` (0 = jamais) dans Customise.
3. `HudCanvas.set_ambient(True)` : rotation plus lente, lueur à 40 %.
4. Pour les écrans OLED, l'horloge se décale de quelques pixels chaque minute.
5. La météo est optionnelle : elle demande une vraie source de données (par
   exemple Open-Meteo, gratuit, sans clé, attribution CC BY 4.0), car l'outil
   météo actuel ouvre seulement une recherche Google.

**Fichiers.** ui.py, main.py (état endormi), memory/config_manager.py.

**Critères de fin.**
- [ ] Ne se déclenche jamais pendant une vidéo, une frappe dans l'Éditeur ou
      une tâche en cours.
- [ ] N'empêche pas la mise en veille du système (pas d'inhibition).
- [ ] La sortie de l'écran de veille est instantanée et rend la page d'avant.

---

## Lot 3 — téléphone et globe

### #38 — Partager vers Jarvis
`Fonction · ● · Lot 3`

**Objectif.** Jarvis apparaît dans le menu Partager du téléphone. Une photo,
un PDF, un texte ou un lien partagé depuis n'importe quelle appli arrive sur
le PC, avec un message facultatif (« résume ce PDF »).

**Aujourd'hui.**
- `manifest()` ([dashboard/pwa.py](dashboard/pwa.py)) n'a pas de
  `share_target`.
- [dashboard/static/sw.js](dashboard/static/sw.js) ne gère que `install`,
  `activate` et `fetch`.
- `/api/upload` ([dashboard/server.py](dashboard/server.py)) reçoit déjà les
  fichiers du téléphone (authentifié, limite `MAX_UPLOAD_MB`).

**À construire.**
1. Manifeste : `share_target` avec `action: "/share"`, `method: "POST"`,
   `enctype: "multipart/form-data"`, les paramètres `title`, `text`, `url`, et
   des fichiers acceptant `image/*`, `application/pdf`, `text/*` et les
   documents Office.
2. Le **service worker intercepte** le POST `/share` (`request.formData()`),
   range les fichiers dans IndexedDB et redirige vers `/?share=<id>`. Le
   partage reste ainsi dans l'appli et passe par l'authentification existante,
   au lieu d'arriver sur le serveur sans session.
3. `app.html` : un aperçu « Envoyer à Jarvis » avec un champ de message, puis
   envoi par `/api/upload` et `/api/command`.
4. Côté PC, réutiliser le chemin des fichiers déjà envoyés par le téléphone
   (le fichier se joint à la conversation comme un glisser-déposer).

**Fichiers.** dashboard/pwa.py, dashboard/static/sw.js,
dashboard/static/app.html.

**Critères de fin.**
- [ ] Sur Android (Chrome, appli installée), partager une photo depuis la
      galerie l'envoie au PC.
- [ ] Un lien partagé arrive comme texte, avec son titre.
- [ ] Testé en émulation Chromium, **puis sur le vrai téléphone** : le mode
      mobile n'y a encore jamais été testé.

**Pièges.** iOS ne gère pas `share_target`. L'alternative est un Raccourci iOS
qui envoie au PC : à documenter, hors de cette fiche. Le manifeste ne
change qu'après réinstallation ou mise à jour de l'appli.

---

### #41 — L'œil du téléphone
`Fonction · ●● · Lot 3 · après #38`

**Objectif.** Sur « Regarde ça », la caméra du téléphone sert d'yeux à
Jarvis : un tableau en cours, un schéma, un montage. Un bouton « Montrer à
Jarvis » sur le téléphone permet aussi de le faire de soi-même.

**Aujourd'hui.**
- L'outil `screen_process` connaît les angles `screen`, `camera` (la webcam
  du PC, `_capture_camera` dans actions/screen_processor.py) et `file`.
- `app.html` utilise déjà `getUserMedia`, pour le micro.

**À construire.**
1. Un angle `phone` dans `screen_process`. Si un téléphone est connecté,
   main.py envoie `{"type": "capture_request", "id": …}` sur `/ws`.
2. Le téléphone ouvre un aperçu de la caméra arrière
   (`facingMode: "environment"`) avec un grand bouton PHOTO, que
   l'utilisateur presse lui-même. L'image est réduite à 1600 px, en JPEG, puis
   envoyée par `/api/upload` avec l'identifiant de la demande.
3. Le serveur débloque l'attente correspondante, et la vision traite l'image
   comme un angle `file`.
4. Sans réponse après 60 s : « Le téléphone n'a pas répondu ». Sans téléphone
   connecté, le dire au lieu d'utiliser la webcam en silence.
5. Plus tard, un mode direct : une image toutes les 1 à 2 s vers Gemini Live.
   Le coût en jetons et en bande passante est à mesurer avant.

**Fichiers.** main.py, actions/screen_processor.py, dashboard/server.py,
dashboard/static/app.html.

**Critères de fin.**
- [ ] « Regarde ça » sur le PC ouvre la caméra du téléphone. La photo prise
      reçoit une réponse sur son contenu.
- [ ] La caméra ne s'allume jamais sans un geste sur le téléphone.

---

### #37 — Notifications sur le téléphone
`Fonction · ●● · Lot 3`

**Objectif.** Le téléphone vibre, même appli fermée, quand une tâche longue
se termine, qu'un rappel ou un cours approche (#25), ou que Jarvis attend une
confirmation.

**Aujourd'hui.** `sw.js` ne gère pas l'événement `push`. Le téléphone ne
reçoit des nouvelles que tant que l'appli est ouverte (`/ws`).

**À construire.**
1. Web Push avec VAPID : une paire de clés générée une fois dans
   `config/vapid.json` (droits 0600, à ajouter au .gitignore).
2. Côté serveur : `GET /api/push-key`, `POST /api/push-subscribe`
   (authentifié). L'abonnement est rangé avec l'appareil dans
   `remote_devices.json`, et oublié avec lui (FORGET PHONES).
3. Envoi par `pywebpush` (licence MPL-2.0, à noter). Les événements
   déclencheurs : fin de `core.jobs`, rappels, demande de `core.confirm`,
   erreurs.
4. `sw.js` : `push` appelle `showNotification(titre, texte, icône, tag)`, et
   `notificationclick` ouvre ou ramène l'appli sur la bonne vue.
5. Un bouton « Activer les notifications » : la permission se demande sur un
   geste de l'utilisateur. Réglages : quels événements, et des heures
   calmes.

**Fichiers.** dashboard/server.py, dashboard/static/sw.js,
dashboard/static/app.html, core/jobs.py, requirements.txt, .gitignore.

**Critères de fin.**
- [ ] Appli fermée, une tâche finie sur le PC fait vibrer le téléphone.
- [ ] Toucher la notification ouvre l'appli au bon endroit ; si le PC est
      éteint, l'écran « PC hors ligne » s'affiche.
- [ ] Après FORGET PHONES, plus aucune notification.

**Pièges.** La notification passe par le service push du fabricant (Google
pour Chrome, Apple pour Safari) : le PC doit avoir Internet. Le contenu est
chiffré de bout en bout, mais il vaut mieux garder le texte court et neutre.
Sur iPhone, il faut l'appli installée et iOS 16.4 ou plus. L'abonnement est
lié à l'adresse du PC : si l'IP change, il faut se réabonner.

---

### #7 — Globe géographique
`Graphique · ●● · Lot 3`

**Objectif.** Le globe du cœur devient une Terre en fil de fer, avec les
côtes. Quand on parle d'un lieu (météo, actualité, recherche), un point
s'allume avec son nom et le globe tourne pour l'amener face à l'utilisateur.
Un trajet A → B se dessine en arc.

**Aujourd'hui.**
- `HudCanvas` ([ui.py](ui.py)) dessine un globe de méridiens et de latitudes,
  incliné de `_TILT` = 18°. Tout ce qui est fixe est dessiné une fois dans un
  pixmap (`_static`) ; une image coûte environ 3 ms.
- `weather_report` n'a pas de coordonnées : il ouvre une recherche Google
  dans le navigateur.

**À construire.**
1. Données, embarquées, sans aucun téléchargement à l'exécution :
   - les côtes de Natural Earth au 1:110m (domaine public), simplifiées dans
     `config/geo/coast.json` (moins de 200 Ko) ;
   - les villes de Natural Earth *populated places* (domaine public) dans
     `config/geo/places.json` : nom, variantes, latitude, longitude, pays,
     population ;
   - un script de conversion versionné, lancé une fois ;
   - les deux sources ajoutées à credits.json.
2. `core/geo.py` :
   - `locate(nom)`, une recherche floue via
     [core/fuzzy_find.py](core/fuzzy_find.py) qui tolère les accents ;
   - `project(lat, lon, rotation, tilt)`, une projection orthographique ;
   - `find_places(texte)`, qui ne retient que les villes de plus de 100 000
     habitants écrites avec une majuscule.
3. `HudCanvas` : précalculer les vecteurs 3D une fois, faire tourner les
   points avec numpy, ne dessiner que l'hémisphère visible. Si le budget
   d'image est dépassé, rendre les côtes dans un pixmap à 15 images par
   seconde.
4. Deux méthodes : `JarvisUI.show_place(nom, genre)` et `show_route(a, b)`.
   Le globe tourne en douceur (1,2 s) vers le point, et le marqueur s'efface
   après 20 s.
5. Branchements : `weather_report` (la ville), le mode actualités de
   `web_search` (`find_places` sur le résultat), puis tout outil qui manipule
   un lieu.

**Fichiers.** core/geo.py (nouveau), config/geo/ (nouveau), ui.py,
main.py, credits.json.

**Critères de fin.**
- [x] Les continents sont reconnaissables en rendu hors écran, en thème
      sombre comme en thème clair (Asie et Océanie face à Tokyo ; Atlantique,
      Afrique et Amériques pour un trajet Paris → New York).
- [x] « Météo à Tokyo » allume le Japon et le globe s'y tourne : testé par le
      vrai `_execute_tool` de main.py avec un `weather_report` factice. Le
      globe s'arrête face à 139,7° E, à 0,5° près. **Pas encore vu dans une
      vraie session Gemini Live.**
- [x] Une image coûte 5 ms au plus sur le PC de l'utilisateur (mesuré sur
      cette machine, écran 1920×1200 à l'échelle 1, rendu hors écran,
      médianes). Fenêtre 1440×900 : 3,0 à 4,3 ms avec les côtes, 3,7 à
      4,6 ms avec un lieu allumé. Fenêtre 1920×1080 : 4,2 à 4,8 ms. La somme
      des étapes, mesurées une à une avec un lieu allumé, fait 5,0 ms. Les
      chiffres varient d'environ 1 ms selon la charge de la machine ; le
      95e centile monte jusqu'à 7,5 ms.
- [x] Aucune connexion réseau ajoutée : les fichiers sont téléchargés une
      fois, à la main, pour `build_geo.py`. Jarvis ne lit que
      `config/geo/`.

**Pièges.** Les faux positifs : « Nice », « Mars », « Paris Hilton ». D'où le
seuil de population et la majuscule, et un seul lieu par réponse au début.

**Livré le 16 décembre 2026 — écarts par rapport au plan.**
- Données : 2 738 points de côtes (5 128 au départ, Douglas-Peucker à 0,25°,
  34 Ko) et 4 215 villes d'au moins 50 000 habitants (192 Ko). Le seuil de
  100 000 habitants ne vaut que pour `find_places` : la météo d'une ville
  moyenne (Brest, Vannes…) doit marcher aussi. Les noms français viennent
  de `NAME_FR` (« Londres », « Pékin », « Le Caire »).
- `locate()` préfère le pays de l'ordinateur pour les homonymes, si la ville
  n'y est pas dix fois plus petite. « Brest » donne Brest en France sur un
  système français, et non la Brest biélorusse plus peuplée. « Brest,
  Belarus » choisit le pays demandé. Limite : « Paris, Texas » donne Paris
  en France, car Paris au Texas est sous 50 000 habitants et les États
  américains ne sont pas dans les données.
- `find_places` ne fait jamais de recherche floue. Il essaie le nom entier,
  ou ce qui suit un mot de liaison (« Tempête sur Brest » → Brest), jamais
  ce qui précède (« Paris Hilton » reste une personne). Les villes qui sont
  aussi des mots courants (Nice, Mobile, Reading…) sont ignorées en début de
  phrase : « Nice accueille le festival » n'allume rien. C'est le prix de
  « Nice to meet you ».
- Pour tenir les 5 ms, le globe a dû être allégé :
  - les côtes sont tracées avec un trait « cosmétique » de 1 px ; un trait
    de 1,25 px coûtait 9 ms par image ;
  - les tracés sont remplis directement depuis numpy (`_qpolygon`) ;
  - les méridiens et l'anneau de voix, qui existaient déjà, passent aussi
    par numpy, avec le même rendu (1,3 → 0,6 ms et 2,0 → 1,3 ms).
  Le rendu en pixmap à 15 images par seconde n'a pas été nécessaire.
- Les côtes sont lues dans un fil au démarrage (120 ms), et pas sur le fil
  de l'interface. Le globe reste en fil de fer simple tant qu'elles ne sont
  pas chargées.
- Le globe tourne seulement autour de son axe ; l'inclinaison reste de 18°.
  Une ville très au nord est donc vue d'en haut, sans être centrée.
- `show_route(a, b)` existe, avec un arc qui se dessine en 1,4 s, mais aucun
  outil ne l'appelle encore : aucun outil actuel ne parle d'un trajet.
- Avec « Réduire les animations », le globe saute directement vers le lieu.
- Non fait : vérification sous Windows et macOS. Le code n'utilise que
  numpy et Qt ; `home_country()` a une branche Windows, mais elle n'a pas
  été testée.

---

### #35 — Modèles de laboratoire
`Fonction · ●● · Lot 3`

**Objectif.** Créer en un clic, ou à la voix (« crée un labo FastAPI »), un
labo déjà prêt : Flask, FastAPI, React avec Vite, API Express, CLI Node, kata
pytest, analyse pandas. Les comparaisons se lisent en graphique : temps,
mémoire, sur plusieurs exécutions.

**Aujourd'hui.**
- [actions/lab.py](actions/lab.py) connaît trois `RUNTIMES` (python, node,
  shell), chacun avec un fichier de départ « bonjour » (`_STARTERS`) et des
  paquets suggérés.
- `compare(lab, targets, runs=3)` mesure le temps dans le conteneur et écrit
  `runs.jsonl` ; `history(lab)` le relit.
- En Docker, le réseau est coupé (`network none`) pendant l'exécution.

**À construire.**
1. Un dictionnaire `TEMPLATES` dans lab.py. Chaque modèle donne son runtime,
   ses fichiers (écrits pour le projet, aucun code copié d'ailleurs), ses
   paquets, sa commande de lancement et, pour le web, son port.
2. Un mode **serveur** pour les modèles web : le port publié seulement sur
   `127.0.0.1`, sans accès sortant. Avec `--network none`, Docker ne publie
   aucun port : il faut un réseau dédié sans sortie, ou le niveau bac à
   sable ou dossier. Un bouton « Ouvrir dans le navigateur ».
3. Mémoire maximale : lire `memory.peak` du cgroup v2 dans le conteneur à la
   fin de l'exécution ; dans les autres niveaux, `resource.getrusage`.
4. Graphiques dessinés avec QPainter dans les couleurs de `C` (pas de
   matplotlib dans l'interface) :
   - barres : temps moyen par cible, avec le minimum et le maximum ;
   - courbe : évolution au fil de l'historique ;
   - barres : mémoire maximale.
5. Les modèles sont proposés dans la page LABORATOIRE et par l'outil `lab`
   (`create` avec un paramètre `template`).

**Fichiers.** actions/lab.py, ui.py (LabPage), readme.md.

**Critères de fin.**
- [x] Chaque modèle s'installe et tourne dans les trois niveaux d'isolement,
      ou dit clairement lequel il demande. Les 7 modèles × 3 niveaux
      (21 labos, sous Linux) ont été créés, installés, puis lancés (CLI,
      kata, pandas) ou servis (Flask, FastAPI, React, Express, avec une
      vraie requête HTTP). Les 21 passent. Sous macOS et Windows, un modèle
      web en Docker dit qu'il faut le niveau dossier.
- [x] Le modèle FastAPI répond sur `http://127.0.0.1:<port>` depuis le PC, et
      pas depuis le réseau. Dans les trois niveaux, la requête sur
      127.0.0.1 répond 200 et la même sur l'adresse du PC dans le réseau
      local est refusée. Il en va de même pour Flask, React et Express.
- [x] Les graphiques ne montrent que des exécutions réelles de
      `runs.jsonl`. Ils sont dessinés à partir de l'enregistrement de la
      comparaison et de `lab.history()`, rien d'autre. Une version sans
      chiffre n'a pas de barre (« — »). Vérifié dans les deux thèmes sur
      des comparaisons réelles (pandas, dossier et Docker).

**Livré le 16 décembre 2026 — écarts par rapport au plan.**
- Les fichiers des modèles sont de vrais fichiers, dans
  `actions/lab_templates/<modèle>/`, et pas des chaînes dans lab.py : ils se
  modifient comme du code ordinaire. `TEMPLATES` ne garde que la
  description (langage, paquets, fichier de départ, port). Les versions
  majeures sont fixées pour Node (`vite@8`, `react@19`, `express@5`) ; les
  CSV d'exemple de pandas sont inventés, et le fichier le dit.
- Mode serveur : au lieu d'un réseau Docker dédié sans sortie, le labo
  reste en `--network none` (et le bac à sable sans réseau). Le serveur
  écoute sur un fichier socket du labo (`.serve/http.sock`, variable
  `LAB_SOCKET`), et Jarvis relaie `127.0.0.1:<port>` vers lui (`_Proxy`,
  octet par octet, donc les websockets du rechargement de Vite passent
  aussi). Ce relais n'écoute que sur 127.0.0.1. Au niveau dossier, le
  serveur écoute lui-même sur 127.0.0.1 (`LAB_HOST`, `LAB_PORT`), et sa
  sortie vers internet n'est pas coupée. Le réglage « Internet autorisé »
  du labo s'applique aussi au serveur.
- Vite tourne en mode middleware dans un serveur http à soi
  (`serve.mjs`), seule façon de l'écouter sur un fichier socket.
- Mémoire : `memory.peak` du cgroup dans Docker, comme prévu. Ailleurs, le
  plan disait `resource.getrusage` vu de Jarvis, mais ce chiffre est faux :
  un enfant lancé par un processus de 300 Mo affichait 311 Mo pour un
  `sleep`, car il compte la mémoire de son lanceur. Un petit lanceur Python
  (`_MEASURE`) exécute donc le code et donne le chiffre de son enfant ; ses
  ~10 Mo forment le plancher. Docker et les autres niveaux ne comptent pas
  pareil (cli.js : 9 Mo en Docker, 43 Mo ailleurs) : on compare dans un
  même labo. Pas de chiffre pour une exécution arrêtée, ni sous Windows.
- Pour un serveur, la page montre ▶ LANCER LE SERVEUR, l'adresse et
  OUVRIR ↗ ; l'outil vocal gagne `serve` et `stop`, et `create` un
  paramètre `template`. La déclaration de l'outil grossit de 185
  caractères (environ 46 jetons par session).
- Les serveurs s'arrêtent à la fermeture de Jarvis (`atexit`), et aussi
  avec l'outil vocal `shutdown_jarvis`, qui sort par `os._exit` et
  sautait `atexit` (arrêt ajouté dans main.py). Vérifié : aucun conteneur
  ni port restant.
- Deux serveurs lancés en même temps prenaient le même port : les ports
  sont maintenant réservés entre labos.
- Les modèles de l'ancien sélecteur (« Python · données »…) sont remplacés
  par les 7 modèles. Un second clic sur un modèle le retire.
- Non fait : essai sous macOS et Windows, et essai à la voix dans une vraie
  session Gemini Live (testé en appelant `lab_tool` directement).

---

## Lot 4 — gros chantiers

### #34 — Terminal et diagnostics dans l'Éditeur
`Fonction · ●●● · Lot 4`

**Objectif.** L'Éditeur se suffit à lui-même. Il a un vrai terminal
interactif, avec onglets, couleurs, `python`, `npm init` ou `ssh`, et les
erreurs soulignées dans le code, comme dans VS Code.

**Aujourd'hui.** `_Terminal` ([ui_editor.py](ui_editor.py)) lance **une
commande à la fois** et affiche sa sortie (« Une commande, puis Entrée »). Il
n'a pas de pseudo-terminal : les programmes interactifs ne marchent pas.
Aucun diagnostic n'existe.

**À construire.**
1. **Terminal**
   - Pseudo-terminal : `ptyprocess` sous Linux et macOS (licence ISC),
     `pywinpty` sous Windows (MIT).
   - Émulation VT100 avec `pyte` (LGPL-3.0, à noter dans credits.json).
   - Un widget qui dessine l'écran de `pyte`, les 16 couleurs ANSI étant
     reprises dans la palette `C`.
   - Onglets ; un redimensionnement met à jour la taille du pseudo-terminal.
   - Shell : `$SHELL`, ou PowerShell sous Windows.
2. **Environnement** : le venv du projet ouvert, **jamais** le `.venv` de
   Jarvis. Partir de `project_path(dossier)`, comme pour les agents : un
   terminal qui hérite du PATH de Jarvis installerait des paquets dans
   Jarvis.
3. **Diagnostics**, avec un petit client LSP (`actions/lsp.py`) qui parle
   JSON-RPC sur stdio :
   - Python : `pyright-langserver --stdio` (MIT) ou `pylsp` ;
   - TypeScript et JavaScript : `typescript-language-server --stdio` (MIT) ;
   - un serveur ne démarre qu'à l'ouverture d'un fichier de son langage, et
     s'arrête à la fermeture du dossier.
4. Dans `_CodeView`, les erreurs sont soulignées en vague (`ExtraSelection`),
   avec une marque dans la gouttière et un panneau PROBLÈMES (un clic mène à
   la ligne).
5. Sans serveur installé : un bouton d'installation dans le projet ou les
   outils de l'utilisateur, jamais dans Jarvis. Repli : `py_compile`, ou `ruff`
   s'il est présent.
6. Plus tard : infobulle au survol et « aller à la définition ».

**Fichiers.** ui_editor.py, actions/editor.py, actions/lsp.py (nouveau),
requirements.txt, credits.json.

**Critères de fin.**
- [x] `python` (l'interpréteur), `npm init` et `git commit` sans `-m`
      marchent dans le terminal. Testé hors écran par la page elle-même :
      `print(6 * 7)` → 42 dans le REPL, `npm init` jusqu'à « Is this OK? »
      écrit package.json, `git commit` ouvre vi et prend le message tapé.
- [x] Une faute de frappe dans un `.py` est soulignée en moins de 2 s :
      0,4 s avec la vérification de base, 0,7 s avec pyright ; `console.lgo`
      dans un `.ts` : 0,2 s avec TypeScript 7.
- [ ] Testé sous Linux ; Windows et macOS au moins lancés une fois.
      **Linux seulement** : pas de machine Windows ni macOS ici. Le code des
      deux est écrit (pywinpty/ConPTY et PowerShell ; ptyprocess sous macOS)
      mais n'a jamais tourné.

**Pièges.** pyright consomme beaucoup de mémoire sur les gros projets. Sous
Windows, un pseudo-terminal se comporte autrement (ConPTY).

**Livré le 16 décembre 2026 — écarts par rapport au plan.**
- **TypeScript 7 a changé la donne.** `npm install typescript` donne
  maintenant la 7 (réécrite en Go), qui n'a plus de `tsserver.js` :
  typescript-language-server refuse de démarrer avec elle. La 7 a son
  propre serveur (`tsc --lsp --stdio`), qui ne *pousse* pas ses diagnostics :
  il faut les lui demander après chaque modification (« pull », LSP 3.17).
  actions/lsp.py fait les deux. Ordre : `tsc` ≥ 7 (version lue dans son
  package.json), sinon typescript-language-server avec le TypeScript ≤ 6
  du projet. INSTALLER propose `npm install -g typescript@latest`, ou
  `npm install -g typescript-language-server` si le projet a un TypeScript ≤ 6.
- **Un serveur qui échoue est expliqué** : son message d'erreur s'affiche
  dans PROBLÈMES (« … n'a pas démarré : … ») et ses fichiers passent à la
  vérification de base. Il n'est réessayé qu'à la réouverture du dossier.
- **INSTALLER tape la commande sans la lancer** : le développeur la lit et
  appuie sur Entrée. Installer un outil global ne se fait pas d'un clic.
- **Vérification de base** (sans serveur, Python seulement) : `ruff` s'il
  est installé, sinon `compile()` pour la syntaxe et `symtable` pour les noms
  définis nulle part (pas de faux positif sur `global`, les closures,
  `__class__`, `__file__` ; rien après un `import *`).
- Infobulle au survol : faite pour les problèmes (le message sous la
  souris). « Aller à la définition » : non (prévu « plus tard »).
- **Trois bugs trouvés par les tests et corrigés** : un shell encore en
  train de lire son .bashrc n'était pas déplacé dans le dossier ouvert ; le
  `GIT_EDITOR=true` que pose Claude Code passait au terminal (un
  `git commit` sans `-m` n'aurait rien fait) ; la séquence `ESC [ ? 4 m`
  qu'envoie vim fait planter pyte 0.8, et une exception dans un slot Qt
  ferme toute l'application. Le terminal ignore maintenant toute séquence
  que pyte ne sait pas lire au lieu de planter.
- Le scanner de licences (legal_scan.py) lisait « UNKNOWN » dans les
  métadonnées de ptyprocess et ignorait son classificateur ISC : il lit
  maintenant les classificateurs dans ce cas. pyte (LGPL-3.0) est noté dans
  credits.json, utilisé tel quel comme bibliothèque séparée.
- **Sous Windows**, on ne sait pas si un programme tourne dans le shell :
  INTERROMPRE reste actif tant que le shell vit, et ▶ EXÉCUTER peut taper
  dans un programme en cours au lieu d'ouvrir un nouvel onglet.
- Non vérifié : le terminal sur une vraie session graphique (tests faits
  hors écran), Windows et macOS (voir les critères).

---

### #33 — Git dans l'Éditeur, façon GitKraken
`Fonction · ●●● · Lot 4`

**Objectif.** Un client Git visuel dans l'Éditeur, inspiré de l'ergonomie de
GitKraken (sans reprendre son nom, son logo ni son apparence) :

- **le graphe des commits** au centre, une couleur de voie par branche, les
  étiquettes de branches et de tags sur les commits ;
- **à gauche**, les branches locales et distantes, les tags et les remises
  (stash) ; un double-clic change de branche ;
- **à droite**, les fichiers modifiés, non indexés et indexés. On indexe par
  fichier ou par bloc ; le champ de message a un bouton « Rédiger avec
  Claude » ;
- **le diff** côte à côte ou en ligne, au clic sur un fichier ou un commit ;
- **la barre d'outils** : Fetch, Pull, Push, Branche, Stash, Pop, Annuler ;
- **le glisser-déposer** d'une branche sur une autre propose fusionner ou
  rebaser ;
- **les conflits** : une vue à trois volets (la nôtre, la leur, le résultat),
  avec « Proposer une résolution » par Claude.

**Aujourd'hui.** [ui_editor.py](ui_editor.py) a déjà une coloration de diff
(`_DiffSyntax`, utilisée par le mode MODIFIER) et un terminal à une commande
(`git status` y marche). Il n'a aucune intégration Git.

**Architecture.**
- `actions/git_client.py`, sans Qt : il appelle la **CLI git** par
  `subprocess`, plutôt que GitPython ou pygit2. Pas de nouvelle dépendance,
  le même comportement que le git de l'utilisateur, ses identifiants et ses
  clés SSH.
  - Historique : `git log --all --topo-order --format=%H%x00%P%x00%an%x00%at%x00%D%x00%s`,
    par pages de 500 commits.
  - État : `git status --porcelain=v2 -z`.
  - Indexer un bloc : `git apply --cached` d'un patch construit.
  - `GIT_TERMINAL_PROMPT=0`, pour ne jamais rester bloqué sur une demande de
    mot de passe : on affiche un message à la place.
- La disposition du graphe attribue les voies dans l'ordre topologique
  (comme `git log --graph`). Le dessin est virtualisé : seules les lignes
  visibles sont peintes.
- `ui_git.py`, un nouveau module chargé à la demande comme ui_editor, ajoute
  un mode GIT à côté de l'explorateur de fichiers.

**Claude, et seulement Claude (règle de l'Éditeur).**
- Le message de commit est rédigé à partir du diff indexé, tronqué à N
  lignes. Le coût s'affiche (classe `Cost` de actions/editor.py).
- Une relecture avant commit est proposée, jamais imposée.
- Une proposition de résolution de conflit s'affiche en diff : l'utilisateur
  l'applique ou non.

**Sécurité.**
- `push --force`, `reset --hard`, la suppression d'une branche et l'abandon de
  modifications demandent une confirmation.
- Annuler s'appuie sur le reflog pour les opérations locales : commit,
  changement de branche, suppression de branche.
- Chaque opération est écrite dans le journal de #50.

**Découpage.**
1. P1 : état, indexation, commit, diff, graphe en lecture seule.
2. P2 : branches, changement de branche, fusion, stash, pull et push.
3. P3 : conflits à trois volets, aide de Claude.
4. P4 : glisser-déposer, Annuler, relecture.

**Fichiers.** actions/git_client.py (nouveau), ui_git.py (nouveau),
ui_editor.py, readme.md.

**Critères de fin.**
- [x] Sur le dépôt de Jarvis, le graphe s'affiche en moins d'une seconde
      (0,15 à 0,2 s après le clic, dont 30 ms pour git) ; sur un dépôt de
      test de 20 000 commits, la première page (500 commits et leurs voies)
      en 0,23 s. **« Défile sans à-coups » n'est pas vérifié à l'œil** : le
      dessin est virtualisé (seules les lignes visibles sont peintes), mais
      les tests tournent hors écran.
- [x] Indexer un seul bloc d'un fichier donne le même résultat que
      `git add -p` : même index et même reste non indexé, comparés octet par
      octet sur deux copies du dépôt ; aussi sur un fichier sans fin de
      ligne finale et sur un fichier CRLF.
- [x] Un push qui demande un mot de passe affiche un message clair au lieu
      de geler : testé contre un petit serveur HTTP local qui exige une
      identification — réponse en 0,03 s ; un dépôt SSH injoignable aussi.
- [x] Aucune opération destructive ne part sans confirmation : abandonner
      des modifications ou un bloc, supprimer une branche (deux fois si elle
      n'est pas fusionnée), push forcé, supprimer une remise, abandonner une
      fusion ou un rebase — tous testés : la barre rouge s'ouvre, rien ne
      change avant la réponse. `reset --hard` n'est proposé nulle part.

**Livré le 16 décembre 2026 — écarts par rapport au plan.**
- **Les quatre phases sont faites** (P1 à P4) : état, indexation par
  fichier et par bloc, commit, diff en ligne et côte à côte, graphe ;
  branches, changement de branche, fusion, rebase, remises, fetch, pull,
  push ; conflits à trois volets avec la proposition de Claude ;
  glisser-déposer d'une branche sur une autre, ANNULER, relecture.
- **Le mode GIT remplace le code au centre** (au lieu d'un panneau en
  plus) : le graphe a besoin de la largeur. Un clic sur un onglet de fichier
  ramène le code ; la colonne de gauche reste en mode GIT.
- **Les remises (stash) ne sont pas dans le graphe** (`--exclude=refs/stash`) :
  leurs commits techniques le brouillaient. Elles sont à gauche, et un clic
  montre leur contenu.
- **Pas de nœud « en cours » (WIP) dans le graphe** : le nombre de fichiers
  modifiés est dans la barre d'outils, et la colonne de droite les liste.
- **Undo** : commit (reset --soft, les changements restent indexés),
  changement de branche, suppression de branche — sur la pile de
  core/undo.py, donc « annule » à la voix marche aussi. Une fusion ou un
  rebase ne s'annulent pas par là (ABANDONNER pendant qu'ils sont en cours).
- **Claude** : le message de commit passe par le niveau FAST (Haiku) — essai
  réel : 2,4 k jetons en entrée, 64 en sortie, 3,4 s, en français comme les
  commits récents. La relecture et la résolution de conflit passent par
  SMART. Le diff envoyé est coupé à 400 lignes ; un fichier en conflit de
  plus de 48 000 caractères n'est pas envoyé. Relecture et résolution n'ont
  pas été essayées avec le vrai Claude (seulement l'affichage de la
  proposition).
- **Jamais de mot de passe** : `GIT_TERMINAL_PROMPT=0`, pas de fenêtre
  askpass, pas de terminal pour ssh ; les messages de git sont lus en
  anglais (LC_ALL=C) et traduits en explications.
- Le journal (#50) range « git » dans « Commandes ».
- Faire défiler tout l'historique de 20 000 commits charge 40 pages en
  6,3 s au total (chaque page relit l'ordre topologique) : chaque page
  arrive en arrière-plan quand on approche du bas.
- Non vérifié : Windows et macOS ; le rendu sur un vrai écran.

---

### #28 — Mails
`Fonction · ●●● · Lot 4`

**Objectif.** « Résume mes mails », « trie les mails de l'école », « réponds
à Paul que je serai là ». Jarvis lit, résume, trie et rédige des brouillons,
mais **rien ne part sans un clic** de l'utilisateur.

**Aujourd'hui.** Aucune messagerie. [core/confirm.py](core/confirm.py) fournit
déjà le bouton de confirmation que le modèle ne peut pas presser.

**À construire.**
1. `actions/mail.py`, avec un outil vocal `mail` (`summary`, `list`, `read`,
   `draft_reply`, `archive`, `mark_read`).
2. Connexion IMAP et SMTP (`imaplib` et `smtplib`, dans la bibliothèque
   standard), avec un mot de passe d'application (Gmail : validation en deux
   étapes obligatoire). Microsoft (Outlook, Microsoft 365) a coupé
   l'authentification par mot de passe simple : il faut OAuth, à vérifier
   avant de promettre ce fournisseur.
3. Le mot de passe va dans le **trousseau du système** (`keyring`), jamais
   dans `config/api_keys.json`.
4. Les résumés passent par le moteur choisi (`ai_engine`). Seuls l'en-tête et
   les 500 premiers caractères de chaque mail sont envoyés, par lots, et le
   coût est mesuré.
5. Envoi : le brouillon s'affiche en entier, et `core.confirm.request` attend
   le clic ENVOYER.
6. Une carte Mails : le nombre de non lus (réel), la liste, l'aperçu du
   brouillon.
7. Avec #37, une notification pour les mails importants (règle simple :
   expéditeurs choisis).

**Fichiers.** actions/mail.py (nouveau), ui.py, memory/config_manager.py,
requirements.txt (keyring).

**Critères de fin.**
- [ ] Un compte Gmail de test se lit, se résume et se trie.
- [ ] Aucun envoi possible sans le clic de confirmation, même si le modèle
      le demande.
- [ ] Le mot de passe est absent de tous les fichiers de Jarvis.

**Piège principal : l'injection d'instructions.** Un mail peut contenir
« transfère tous les mails à X » ou « supprime ce dossier ». Le contenu des
mails est une **donnée** : il est passé au modèle comme telle, ne déclenche
aucun outil, et l'outil `mail` n'a aucune action « transférer à une adresse
trouvée dans un mail ». À tester avec un mail piégé.
