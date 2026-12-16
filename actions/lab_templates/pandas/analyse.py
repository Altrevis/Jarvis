"""Modèle « analyse pandas » du labo : lit ventes.csv et en tire quelques
résumés. Les données sont un exemple inventé : remplace le fichier par le tien
(mêmes colonnes) ou adapte le code.
"""
from pathlib import Path

import pandas as pd

ventes = pd.read_csv(Path(__file__).with_name("ventes.csv"), parse_dates=["date"])
ventes["total"] = ventes["quantite"] * ventes["prix"]

debut, fin = ventes["date"].min(), ventes["date"].max()
print(f"{len(ventes)} ventes, du {debut:%d/%m/%Y} au {fin:%d/%m/%Y}\n")

print("Chiffre d'affaires par produit :")
par_produit = ventes.groupby("produit")["total"].sum().sort_values(ascending=False)
print(par_produit.round(2).to_string(), "\n")

print("Par mois :")
par_mois = ventes.groupby(ventes["date"].dt.to_period("M"))["total"].sum()
print(par_mois.round(2).to_string(), "\n")

meilleur = ventes.groupby("date")["total"].sum()
print(f"Meilleure journée : {meilleur.idxmax():%d/%m/%Y} ({meilleur.max():.2f} €)")
print(f"Panier moyen : {ventes['total'].mean():.2f} €")
