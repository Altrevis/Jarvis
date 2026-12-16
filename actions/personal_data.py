"""
The `my_data` voice tool (AMELIORATIONS.md #24): « exporte mes données »,
« efface tout ce que tu sais ».

Export runs at once. Erasing goes through core.confirm: the model can only
put the question on screen — the user's click on CONFIRM is what erases. The
panel (Graphe mémoire → MES DONNÉES) does the same with two steps and the
word EFFACER typed by hand.
"""
from __future__ import annotations


def my_data_tool(parameters: dict, player=None) -> str:
    from core import confirm
    from memory import my_data

    action = str((parameters or {}).get("action") or "").strip().lower()
    if action == "export":
        path = my_data.export()
        return (f"Exported to {path}: LISEZ-MOI.html (readable in a browser) and the raw "
                f"files, with no API key or password. Tell the user where it is.")
    if action == "erase":
        held = my_data.summary()

        def run() -> str:
            res = my_data.erase_all()
            return (f"{res['facts']} facts and {res['conversations']} conversations "
                    f"erased, backups included.")

        return confirm.request(
            "erase_all",
            f"Tout effacer : {held['facts']} fait(s), {held['conversations']} "
            f"conversation(s), les liens et les sauvegardes",
            "Jarvis oublie tout ce qu'il sait de vous, sans retour possible. Pour garder "
            "une copie, exportez d'abord : Graphe mémoire → MES DONNÉES.",
            run)
    return "Unknown action. Use export or erase."


TOOL = {
    "name": "my_data",
    # Sent with every session: kept short.
    "description": "The user's personal data Jarvis keeps: export it (zip) or erase it all.",
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "action": {"type": "STRING", "description": "export | erase"},
        },
        "required": ["action"],
    },
    "handler": my_data_tool,
}
