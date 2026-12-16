"""Kata des chiffres romains : écrire un nombre de 1 à 3999 en chiffres romains.

Change le code, ou efface-le et réécris-le en suivant les tests un par un
(test_kata.py), puis ▶ sur lancer_tests.py.
"""

# Du plus grand au plus petit ; les soustractions (CM, XC, IV…) sont des
# symboles à part entière, c'est ce qui rend l'algorithme simple.
SYMBOLES = [
    (1000, "M"), (900, "CM"), (500, "D"), (400, "CD"),
    (100, "C"), (90, "XC"), (50, "L"), (40, "XL"),
    (10, "X"), (9, "IX"), (5, "V"), (4, "IV"), (1, "I"),
]


def romain(n: int) -> str:
    if not 1 <= n <= 3999:
        raise ValueError("de 1 à 3999 seulement")
    resultat = ""
    for valeur, symbole in SYMBOLES:
        while n >= valeur:
            resultat += symbole
            n -= valeur
    return resultat
