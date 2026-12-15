# Social Calcio

Social network per il calcio. Django 6.1, PostgreSQL 17 (anche in sviluppo, servizio locale di Windows). Progettazione del database nei diagrammi ER in `diagrammi_er/` (`ER_parteD.er` è la versione più recente; il testo ER è nel campo JSON `erDesign.model.erCode`).

## Regole

- **Il più semplice possibile.** Usare i default di Django; non aggiungere opzioni che ripetono il default (es. niente `related_name` se va bene quello automatico).
- **Niente stringhe scritte a mano** per logica e ruoli: ricavarle dai metadati dei modelli o da `TextChoices` (usare `Choice.VALUE`, mai il codice letterale). Se una scelta serve dentro il `Meta` del modello (es. nella `condition` di un vincolo), la classe `TextChoices` va a livello di modulo, come in `teams`.
- **App internazionale:** nomi di classi, campi e variabili in inglese. Ogni testo visibile all'utente (verbose name, choices, messaggi) passa da `gettext_lazy as _` con la stringa sorgente in inglese e la traduzione italiana nel `locale/it` dell'app.
- Ogni modello va registrato nell'admin, con `TabularInline` per le relazioni e `autocomplete_fields` per le chiavi esterne.
- La conversazione con l'utente è in italiano.

## Scelte di progetto

- `AUTH_USER_MODEL = "users.User"` (`AbstractUser`): login standard con **username + password**; `email` obbligatoria e unica. `REQUIRED_FIELDS` serve solo a `createsuperuser`.
- Le tabelle generiche (post, commenti, like, follow, notifiche) puntano a `settings.AUTH_USER_MODEL`.
- Partite e statistiche andranno in un'app separata.
- Le migrazioni sono già su GitHub: non riscriverle, aggiungerne di nuove.
- Database configurato da `.env` (non committato, modello in `.env.example`), letto con `python-dotenv` in `settings.py`. Serve l'estensione `btree_gist` (migrazione `teams/0003`), creata con un utente superuser di Postgres.
- Le regole di dati vanno, dove possibile, nei vincoli del database (`UniqueConstraint`, `CheckConstraint`, `ExclusionConstraint` con `violation_error_message` tradotto): Django li verifica anche nei form/admin con `validate_constraints()`. Il `clean()` serve solo per ciò che i vincoli non coprono.
- Django REST Framework non chiama `full_clean()`: quando si scriveranno i serializer, un mixin comune deve validare l'istanza (`clean()` + `validate_constraints()`) nel `validate()`.

## Utenti e ruoli

Nessun modello per ruolo: esistono solo `User` (app `users`) e `Club` (account società, 1:1 con `User`, chiave primaria = id utente). I ruoli **non sono salvati**: si ricavano dai periodi in corso negli storici dell'app `teams`, così un utente può cambiare ruolo nel tempo e la storia resta.

- `User` ha anche `weight`, `height` (facoltativi) e l'autorizzazione del genitore: `parent` (FK verso `User`, inverso `children`) + `parent_authorization_date`, entrambi presenti o entrambi vuoti.
- App `teams`: `Team` (di un `Club`) e gli storici basati sulla classe astratta `Period` (`start_date`, `end_date` facoltativa = periodo in corso, vincolo `end_date >= start_date`, `objects.current()` = periodi in corso):
  - `Registration` (tesseramento): `player` → `User`, `team`, `position`
  - `Assignment` (incarico): `coach` → `User`, `team`, `coach_type`
  - `Directorship` (dirigenza): `executive` → `User`, `club`, `role`
  - Regole di sovrapposizione (date incluse) con `ExclusionConstraint` creati da `no_overlap()`: un calciatore ha un solo tesseramento alla volta; un allenatore può allenare più squadre ma non ha incarichi sovrapposti sulla stessa squadra; una squadra ha un solo primo allenatore alla volta; un dirigente non ha cariche sovrapposte nella stessa società; una società ha un solo presidente alla volta.
  - `Period.clean()` segnala `end_date < start_date` sul campo `end_date`: così Django salta i vincoli di sovrapposizione (Postgres non sa costruire un intervallo invertito).
  - Pylance: per i falsi positivi dovuti a Django (relazioni inverse create all'avvio, stub non aggiornati) usare `# pyright: ignore[<regola>]` sulla singola riga, non disattivare le regole. `django-types` provato: non risolve.
- Proprietà di `User`: `is_player`, `is_coach`, `is_executive` (periodi in corso), `is_parent` (ha figli autorizzati), `is_club`, `roles` (nomi tradotti), `is_guest` (nessun ruolo → permessi minimi).
- I controlli di coerenza tra tabelle (es. statistiche solo per utenti tesserati alla data della partita) vanno nella validazione (`clean()`), non nello schema.

## Comandi

```
.venv/Scripts/python.exe manage.py test
.venv/Scripts/python.exe manage.py makemigrations
.venv/Scripts/python.exe manage.py migrate
.venv/Scripts/python.exe manage.py makemessages -l it -i ".venv/*"
.venv/Scripts/python.exe manage.py compilemessages -l it -i .venv
```

Dopo `makemessages` completare i `msgstr` vuoti nei `.po` delle app. Per creare il catalogo di una nuova app serve prima la cartella `<app>/locale`.

## Note

- `requirements.txt` si aggiorna con `pip freeze > requirements.txt` da Git Bash (da PowerShell 5.1 verrebbe salvato in UTF-16).
- I test usano Postgres: l'utente del database deve poter creare il database di test.
