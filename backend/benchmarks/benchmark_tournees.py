
"""Mesure du temps de calcul d'une tournée sur grandPlan.xml."""

import argparse
import csv
import json
from dataclasses import replace
from pathlib import Path
import platform
import statistics
import subprocess
import sys
from time import perf_counter


DOSSIER = Path(__file__).resolve().parent
BACKEND = DOSSIER.parent
RESSOURCES = BACKEND.parent / 'ressources'

sys.path.insert(0, str(BACKEND))


def mesurer(n):
    """Chronomètre le calcul d'une tournée de `n` livraisons (0 à 13) sur
    grandPlan.xml. Le chargement des fichiers XML est exclu du chronométrage.

    Returns:
        Les durées en secondes : 'dijkstra_s', 'optimisation_et_reconstruction_s'
        et 'total_s'.
    """

    from livraisons.parseur_livraisons import charger_livraisons
    from routeGraph.routeGraph import RouteGraph
    from shortestPath.shortestPathFinder import ShortestPathFinder

    # Chargement de la carte.
    carte = RouteGraph()
    carte.construct_from_xml(RESSOURCES / 'grandPlan.xml')

    # Chargement des demandes de livraison.
    demande = charger_livraisons(
        RESSOURCES / 'demandeGrand12Lent.xml'
    )

    supplement = charger_livraisons(
        RESSOURCES / 'demandeGrand7.xml'
    )

    # La quatrième livraison de Grand7 complète les 12 livraisons.
    toutes = demande.livraisons + [
        replace(supplement.livraisons[3], id=13)
    ]

    adresses = [demande.adresse_entrepot] + [
        a for l in toutes
        for a in (l.adresse_enlevement, l.adresse_livraison)
    ]

    if len(toutes) != 13 or len(set(adresses)) != len(adresses):
        raise ValueError(
            'Le jeu de données a changé : vérifier les 13 livraisons.'
        )

    if any(a not in carte for a in adresses):
        raise ValueError('Adresse absente de grandPlan.xml.')

    # Sélection des n premières livraisons.
    demande = replace(demande, livraisons=toutes[:n])

    # Mesure du temps de calcul.
    debut = perf_counter()

    finder = ShortestPathFinder(
        carte, demande, demande.livraisons
    )

    apres_dijkstra = perf_counter()

    finder.calculer_tournee()

    fin = perf_counter()

    return {
        'dijkstra_s': apres_dijkstra - debut,
        'optimisation_et_reconstruction_s': fin - apres_dijkstra,
        'total_s': fin - debut
    }


CHAMPS = [
    'livraisons',
    'repetitions_terminees',
    'dijkstra_s',
    'optimisation_et_reconstruction_s',
    'total_s',
    'statut'
]


def enregistrer(lignes, timeout, repetitions):
    """Enregistre les résultats dans temps_calcul.csv et génère le graphe
    graphe_temps_calcul.svg.

    Args:
        lignes: une mesure par nombre de livraisons (champs de CHAMPS).
        timeout, repetitions: paramètres du benchmark, rappelés sous le graphe.
    """

    import matplotlib

    matplotlib.use('Agg')

    import matplotlib.pyplot as plt

    # Enregistrement des résultats dans un fichier CSV.
    with (DOSSIER / 'temps_calcul.csv').open(
        'w', encoding='utf-8', newline=''
    ) as f:

        writer = csv.DictWriter(f, fieldnames=CHAMPS)
        writer.writeheader()
        writer.writerows(lignes)

    # Création du graphe.
    fig, ax = plt.subplots(figsize=(9, 5.2))

    x = [r['livraisons'] for r in lignes]

    y = [
        float(r['total_s'])
        if r['statut'] == 'OK'
        else float('nan')
        for r in lignes
    ]

    ax.plot(
        x,
        y,
        marker='o',
        linewidth=2,
        label='Temps total (Dijkstra + tournée)'
    )

    # Seuil de 10 secondes.
    ax.axhline(
        10,
        linestyle='--',
        linewidth=1.2,
        label='Seuil de 10 s'
    )

    incomplets = [
        f'{r["livraisons"]} ({r["statut"]})'
        for r in lignes
        if r['statut'] != 'OK'
    ]

    note = (
        f'Grand plan · 1 coursier · '
        f'{repetitions} mesure(s) par taille (médiane) · '
        f'délai max. {timeout:g} s/processus'
    )

    if incomplets:
        note += (
            '\nMesures non terminées, non tracées : '
            + ', '.join(incomplets)
        )

    ax.set(
        title="Temps de calcul d'une tournée",
        xlabel='Nombre de livraisons',
        ylabel='Temps de calcul (s)',
        xticks=x
    )

    ax.set_ylim(bottom=0)
    ax.grid(True, alpha=0.25)
    ax.legend(loc='upper left')

    fig.text(
        0.5,
        0.02,
        note,
        ha='center',
        fontsize=9,
        wrap=True
    )

    fig.tight_layout(rect=(0, 0.12, 1, 1))

    fig.savefig(
        DOSSIER / 'graphe_temps_calcul.svg',
        bbox_inches='tight'
    )

    plt.close(fig)


def benchmark(maximum, timeout, repetitions):
    """Mesure le temps pour chaque nombre de livraisons de 0 à `maximum`.

    Chaque mesure tourne dans un processus à part (relancé avec --cas), pour
    pouvoir l'arrêter au bout de `timeout` secondes. On fait `repetitions`
    mesures par taille et on garde la médiane.
    """

    lignes = []

    print(
        f'Python {platform.python_version()} | {platform.platform()}',
        flush=True
    )

    print(
        f'Grand plan, 1 coursier, 0 à {maximum} livraisons',
        flush=True
    )

    for n in range(maximum + 1):

        print(f'Calcul pour {n} livraison(s)...', flush=True)

        mesures = []
        statut = 'OK'

        for _ in range(repetitions):

            try:
                resultat = subprocess.run(
                    [
                        sys.executable,
                        str(Path(__file__).resolve()),
                        '--cas',
                        str(n)
                    ],
                    capture_output=True,
                    text=True,
                    timeout=timeout,
                    check=True
                )

                mesures.append(json.loads(resultat.stdout))

            except subprocess.TimeoutExpired:
                statut = 'TIMEOUT'
                break

            except subprocess.CalledProcessError as e:
                statut = 'ERREUR'

                print(
                    e.stderr or f'Code de sortie : {e.returncode}',
                    file=sys.stderr
                )

                break

        ligne = {
            'livraisons': n,
            'repetitions_terminees': len(mesures),
            'statut': statut
        }

        if statut == 'OK':

            for cle in (
                'dijkstra_s',
                'optimisation_et_reconstruction_s',
                'total_s'
            ):
                ligne[cle] = (
                    f'{statistics.median(m[cle] for m in mesures):.8f}'
                )

            print(
                f'  {float(ligne["total_s"]):.4f} s',
                flush=True
            )

        else:

            print(
                f'  {statut} : aucune durée complète retenue',
                flush=True
            )

        lignes.append(ligne)

        # Sauvegarde progressive des résultats.
        enregistrer(lignes, timeout, repetitions)

    print(
        f'Résultats : {DOSSIER / "temps_calcul.csv"}',
        flush=True
    )

    print(
        f'Graphe : {DOSSIER / "graphe_temps_calcul.svg"}',
        flush=True
    )


if __name__ == '__main__':

    parser = argparse.ArgumentParser(description=__doc__)

    parser.add_argument(
        '--max-livraisons',
        type=int,
        choices=range(14),
        default=13
    )

    parser.add_argument(
        '--timeout',
        type=float,
        default=30
    )

    parser.add_argument(
        '--repetitions',
        type=int,
        default=1
    )

    parser.add_argument(
        '--cas',
        type=int,
        choices=range(14),
        help=argparse.SUPPRESS
    )

    args = parser.parse_args()

    if args.timeout <= 0 or args.repetitions <= 0:
        parser.error(
            'Le délai et le nombre de répétitions doivent être positifs.'
        )

    if args.cas is not None:

        print(json.dumps(mesurer(args.cas)))

    else:

        try:
            import matplotlib

        except ImportError:
            parser.error(
                'Installer matplotlib : python -m pip install matplotlib'
            )

        benchmark(
            args.max_livraisons,
            args.timeout,
            args.repetitions
        )
