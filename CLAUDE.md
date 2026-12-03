# Social Calcio

Social network per il calcio. Django 6.1, SQLite in sviluppo. Progettazione del database nei diagrammi ER in `diagrammi_er/` (`ER_parteD.er` è la versione più recente; il testo ER è nel campo JSON `erDesign.model.erCode`).

## Regole

- **Il più semplice possibile.** Usare i default di Django; non aggiungere opzioni che ripetono il default (es. niente `related_name` se va bene quello automatico).
- **Niente stringhe scritte a mano** per logica e ruoli: ricavarle dai metadati dei modelli o da `TextChoices` (usare `Model.Choice.VALUE`, mai il codice letterale).
- **App internazionale:** nomi di classi, campi e variabili in inglese. Ogni testo visibile all'utente (verbose name, choices, messaggi) passa da `gettext_lazy as _` con la stringa sorgente in inglese e la traduzione italiana nel `locale/it` dell'app.
- Ogni modello va registrato nell'admin, con `TabularInline` per le relazioni e `autocomplete_fields` per le chiavi esterne.
- La conversazione con l'utente è in italiano.

## Scelte di progetto

- `AUTH_USER_MODEL = "users.User"` (`AbstractUser`): login standard con **username + password**; `email` obbligatoria e unica. `REQUIRED_FIELDS` serve solo a `createsuperuser`.
- Le tabelle generiche (post, commenti, like, follow, notifiche) puntano a `settings.AUTH_USER_MODEL`.
- App `teams`: `Team` (di un `Club`) e gli storici `Registration` (tesseramento), `Assignment` (incarico), `Directorship` (dirigenza), tutti basati sulla classe astratta `Period` (`start_date`, `end_date` facoltativa = periodo in corso, vincolo `end_date >= start_date`). Le chiavi uniche seguono gli identificatori esterni dell'ER.
- Partite e statistiche andranno in un'app separata.

## Refactor deciso, da fare

Eliminare i profili per ruolo (`Profile`, `Player`, `Coach`, `Parent`, `Executive`): restano solo `User` e `Club` (profilo 1:1 di `User`). I ruoli si ricavano dai periodi aperti negli storici, così un utente può cambiare ruolo nel tempo.

- `Registration`, `Assignment`, `Directorship` puntano a `User`.
- `Player.position` → `Registration.position`; `Coach.coach_type` → `Assignment.coach_type`.
- `weight`, `height` → campi facoltativi di `User`.
- Autorizzazione del genitore → `User.parent` (FK verso `User`) + `parent_authorization_date`.
- `is_player` / `is_coach` / `is_executive` / `is_club` / `is_guest` calcolati dai periodi aperti; ospite = nessun periodo aperto e non società.
- I controlli di coerenza (es. statistiche solo per utenti tesserati alla data della partita) vanno nella validazione (`clean()`), non nello schema.
- Database e migrazioni non ancora committati: si possono rigenerare da zero.

Dopo il refactor aggiornare questa sezione.

## Comandi

```
.venv/Scripts/python.exe manage.py makemigrations
.venv/Scripts/python.exe manage.py migrate
.venv/Scripts/python.exe manage.py makemessages -l it -i ".venv/*" -i requirements.txt
.venv/Scripts/python.exe manage.py compilemessages -l it -i .venv
```

Dopo `makemessages` completare i `msgstr` vuoti nei `.po` delle app. Per creare il catalogo di una nuova app serve prima la cartella `<app>/locale`.

## Note

- `requirements.txt` è salvato in UTF-16 (scritto da PowerShell): va convertito in UTF-8 perché `pip install -r` lo legga ovunque.
