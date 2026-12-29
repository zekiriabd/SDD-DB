"""Lecture de lignes sur une base jetable, commune aux quatre moteurs (`Base.interroger`)."""
from __future__ import annotations

from moteur.dialectes.base import AUCUNE_LIGNE, sans_effet


def interroger(cx, erreurs, preparation: list[str], select: str, debut: str | None = None,
               plusieurs: bool = False) -> tuple[list[tuple], None] | tuple[None, str]:
    """(lignes, None), ou (None, message). Tout se joue dans une transaction TOUJOURS annulée.

    `debut` : instruction qui ouvre la transaction, si la connexion valide sinon chaque instruction.
    `plusieurs` : une instruction peut rendre plusieurs résultats, et une erreur n'apparaît qu'en les parcourant.
    """
    cur = cx.cursor()
    try:
        if debut:
            cur.execute(debut)
        for sql in preparation:
            cur.execute(sql)
            touchees = cur.rowcount
            while plusieurs and cur.nextset():
                pass
            if sans_effet(sql, touchees):
                return None, f"préparation : {AUCUNE_LIGNE}"
        cur.execute(select)
        return [tuple(v.read() if hasattr(v, "read") else v for v in ligne) for ligne in cur.fetchall()], None
    except erreurs as exc:
        return None, str(exc.args[-1] if exc.args else exc).strip()
    finally:
        if debut:
            cur.execute("ROLLBACK")
        else:
            cx.rollback()
        cur.close()
