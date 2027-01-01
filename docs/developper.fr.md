# Développer SDD-DB

[English](developper.md) · **Français** · [العربية](developper.ar.md) · [Retour à l'accueil](../README.fr.md)

## Comment c'est fait

Un seul agent change de casquette selon l'étape : analyste, modélisateur, contrôleur, DBA. Un moteur Python lui dit quoi faire, contrôle le modèle, calcule le schéma, puis compare chaque script à ce que vous avez validé.

| Dossier | Contenu |
|---|---|
| `.sddm/moteur/` | le moteur : contrôles, schéma, scripts, essais, historique |
| `.sddm/skills/` | les casquettes de l'agent |
| `.sddm/commands/` | les commandes |
| `.sddm/schemas/` | les formats des fichiers d'un projet |
| `.sddm/reverse/` | la lecture d'une base existante |
| `.sddm/hooks/` | le garde-fou |
| `.claude/`, `.agents/`, `.gemini/`, `CLAUDE.md`, `AGENTS.md`, `GEMINI.md` | générés par `bootstrap.py`, à ne pas modifier |
| `projets/` | vos projets, jamais publiés |

## Modifier l'outil

`.sddm/` est la seule source. Après chaque changement :

```
python bootstrap.py                    # Claude Code, Codex et Gemini CLI
python bootstrap.py --harness claude   # un seul
```

`bootstrap.py` refuse une consigne trop longue : une casquette tient en 4 Ko.

L'IA peut modifier l'application quand vous le lui demandez.

`requirements.txt` fixe la version de chaque module Python ; `requirements-essais.txt` contient ceux qui ne servent qu'aux essais et à la lecture d'une base. La version de l'outil s'affiche avec `python .sddm/moteur/projet.py --version`.

## Le garde-fou

Il protège vos mots de passe, vos validations et les fichiers calculés par le moteur dans `projets/`. C'est une aide contre les erreurs ordinaires, pas une barrière étanche.

Dans Claude Code, il lit votre « Oui » dans la conversation, puis remet au moteur un jeton signé qui ne sert qu'une fois : sans lui, rien n'est validé. **Sous Codex et Gemini CLI, ce contrôle n'existe pas.**
