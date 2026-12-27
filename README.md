# FX Macro Intelligence

Plateforme d'analyse fondamentale Forex : 8 devises, 28 paires, scanner, setups, suivi de précision.
Interface en anglais. Pas d'analyse technique, pas d'exécution d'ordres, pas de paiement.

## Essayer avec Docker (le plus simple)

Il faut Docker Desktop.

```bash
cp .env.example .env              # puis changer POSTGRES_PASSWORD (lettres et chiffres)
docker compose up -d --build
docker compose exec api python -m app.cli demo   # données FICTIVES, base vide uniquement
```

Ouvrir http://localhost:3000, créer un compte (mot de passe de 10 caractères minimum), puis :

```bash
docker compose exec api python -m app.cli admin votre@email.com
```

## Essayer sans Docker

Python 3.11+ et Node 20.9+. Sans `DATABASE_URL`, une base SQLite locale est utilisée.

```bash
# Terminal 1 : API
cd backend
python -m venv .venv && source .venv/bin/activate     # Windows : .venv\Scripts\activate
pip install -r requirements.txt
alembic upgrade head
python -m app.cli demo
uvicorn app.main:app --port 8000

# Terminal 2 : site
cd frontend
npm ci
npm run dev

# Terminal 3 (facultatif) : collecte, calculs, alertes
cd backend && source .venv/bin/activate && python -m app.worker
```

## Passer aux vraies données

Partir d'une **base vide**, sans la démo (`docker compose down -v` efface tout).

1. `python -m app.cli init`
2. Lire les conditions de chaque source, puis publier celles qui sont autorisées :
   `python -m app.cli sources` puis `python -m app.cli approve-source boc`.
   Une source non approuvée est collectée mais jamais affichée ni utilisée dans les scores.
3. `python -m app.cli collect` puis `python -m app.cli recalculate`
4. Importer le reste en CSV (modèles dans `data_templates/`), en ligne de commande ou dans Settings (admin) :
   `python -m app.cli import observations fichier.csv`, puis `approve-source manual`.

| Donnée | Connecteur automatique | Sinon |
| --- | --- | --- |
| Taux de change (28 paires) | BCE | |
| Taux directeurs des 8 devises | BIS WS_CBPOL (taux officiels, série quotidienne) | OIS / anticipations de marché : indisponibles automatiquement |\n| Rendements 2Y/10Y CAD / USD / JPY | Banque du Canada / Trésor US / MOF Japon | Autres pays : CSV vérifié |
| CPI, chômage, emplois US | BLS : parseur seulement, collecte désactivée tant que les dates de publication exactes ne sont pas jointes | GDP et 7 autres pays : CSV vérifié |
| Banques centrales, calendrier, actions, VIX, or, positionnement | aucun | CSV |

Une devise n'obtient un score que si au moins 70 % des entrées nécessaires existent
(12 publications mensuelles ou 8 trimestrielles par indicateur). Sinon : « Insufficient data ».

## Tests

```bash
cd backend && pip install -r requirements-dev.txt && python -m pytest
cd frontend && npm run build
```

## Mise en ligne

- HTTPS obligatoire, `COOKIE_SECURE=true`, `FRONTEND_URL` égal à l'adresse publique exacte.
- Ne jamais exposer l'API (port 8000) directement ; seul le site est public.
- Configurer SMTP : sans lui, les e-mails (confirmation, mot de passe oublié) sont écrits dans les journaux.
- Telegram : créer un bot avec @BotFather et renseigner `TELEGRAM_BOT_TOKEN`.
- Un seul processus `worker` et un seul processus API (la limitation des tentatives est en mémoire).
- Prévoir des sauvegardes de PostgreSQL.

## Limites connues

- Les connecteurs sont testés sur des exemples, **pas contre les sites réels**. Vérifier avec `collect`.
- Pondérations et seuils (`backend/app/engine/`) sont des hypothèses, à valider.
- Jours fériés non pris en compte dans les sessions et les échéances.
- BLS ne fournit pas la date de publication par observation dans la réponse utilisée : sa collecte est désactivée pour éviter tout biais d'anticipation.
- Cibles d'inflation (`backend/app/catalog.py`) à vérifier auprès de chaque banque centrale.
- Pas de saisie manuelle de consensus sur une observation déjà importée.
- L'explication par IA est facultative (`LLM_BASE_URL`, `LLM_MODEL`, serveur compatible OpenAI).
- Aucune page de conditions d'utilisation ni de confidentialité : à rédiger avant ouverture au public.

## Macro Brief (page /brief)

Tableau des 8 banques centrales, humeur du marché et 3 plus grandes divergences.

- Les données sont dans `backend/app/brief_data/brief.json` : c'est un relevé **manuel** daté, pas une collecte automatique.
- Pour le mettre à jour : modifier les chiffres, les phrases (moins de 15 mots), `as_of` et les dates d'événements, puis `docker compose up -d --build api`.
- Score = guidance (-2 à +2, jugement humain) + prix de marché (points de base d'ici fin 2027 / 25, plafonné à 2) + données (-1 à +1).
- Après 14 jours, la page signale que le relevé est périmé.

## Attribution des taux directeurs\n\nLes taux directeurs des huit devises proviennent du jeu BIS Central bank policy rates (WS_CBPOL). Le produit doit citer « Bank for International Settlements (BIS), Central bank policy rates » et ne doit pas laisser entendre que le BIS approuve le site. Les données sont utilisées sans frais supplémentaires pour les utilisateurs, conformément aux conditions BIS : https://data.bis.org/help/legal.\n\n## Collecte de données réelles

Le service `worker` démarre désormais avec `docker compose up -d --build` et lance une collecte immédiate, puis une collecte toutes les heures. Il est séparé de l'API et ne faut lancer qu'une seule instance du worker.

- Le collecteur saute les bases qui contiennent des données de démonstration afin de ne jamais mélanger chiffres fictifs et chiffres réels.
- Une collecte réussie ne signifie pas qu'une source est autorisée à alimenter les scores : les sources non approuvées restent masquées jusqu'à la vérification de leurs conditions et droits de redistribution.
- Consulter `/data-health` pour vérifier la date des dernières collectes, les échecs, les sources approuvées et le nombre de devises disposant d'un score exploitable.
- Le statut « sain » exige désormais des collectes approuvées récentes et un score valide pour les huit devises. Une couverture partielle est signalée comme nécessitant une attention, pas comme une mise à jour complète.
- **Limite de couverture à connaître :** le connecteur BIS collecte les taux directeurs officiels quotidiens des huit devises (USD, EUR, JPY, GBP, CHF, CAD, AUD, NZD), avec attribution BIS obligatoire. Les rendements 2Y/10Y restent partiels (CAD, USD, JPY). Le COT CFTC est disponible. Le parseur BLS existe mais sa collecte est désactivée faute de dates de publication exactes. Les séries macro CPI/emploi/PIB ne sont pas encore complètes et comparables pour les huit devises ; les anticipations OIS ne sont pas automatisées. Les taux directeurs officiels ne sont pas des anticipations de marché. Le tableau ne doit donc pas être présenté comme un classement macro complet.

## Coller des indicateurs (usage privé)

Settings > « Paste indicators » (compte admin) : copier le tableau d'une page pays (texte, tabulations ou tableau Markdown), coller, « Check », puis « Confirm and save ». Pour Trading Economics, la date de capture est enregistrée comme date de disponibilité : la date exacte de publication n'est pas fournie par ce tableau et n'est jamais inventée.
 
Le périmètre de collage Trading Economics est limité aux huit devises FX du site : USD (United States), EUR (Euro Area), GBP (United Kingdom), JPY (Japan), CHF (Switzerland), CAD (Canada), AUD (Australia) et NZD (New Zealand). Pour EUR, utiliser uniquement la page Euro Area, pas les pages Allemagne, France, Italie ou Espagne. Les autres pays ne sont pas importés dans cet univers FX.

- Base **sans démo** uniquement.
- Approuver une fois la source : `docker compose exec api python -m app.cli approve-source te_private`.
- La licence de Trading Economics est personnelle : les lignes `te_private` restent visibles uniquement pour un compte administrateur connecté ; elles ne sont jamais exposées aux visiteurs. Ne pas publier ni redistribuer ces données sans accord écrit.
- La note macro d'une devise exige 12 valeurs mensuelles (8 trimestrielles) ; un collage n'en apporte que 2. Le collage EUR reconnaît aussi CPI MoM, PMI, confiance, ventes au détail, balance commerciale, compte courant et indicateurs budgétaires ; ces champs restent contextuels et n'entrent pas dans le score. Les quatre entrées macro calibrées et les pondérations restent inchangées.

## COT (CFTC) et horizon

- Collecte : `docker compose up -d --build` (collecte automatique toutes les heures), ou une fois : `docker compose exec api python -m app.cli collect` puis `... recalculate`.
- Impossible sur une base de démo. Ne supprime pas le volume PostgreSQL sans avoir vérifié et sauvegardé les données à conserver.
- Affichage : page Market Sentiment. Données hebdomadaires, rapport Legacy futures + options, non commerciaux.
- « Available since » marqué *estimated* = date du rapport + 6 jours ; les retards plus longs ne sont pas reconstitués.
- Horizon des setups : 2 à 5 jours (5 jours calendaires maximum).
