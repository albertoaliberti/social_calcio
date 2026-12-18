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
- Date e ore salvate in UTC (`TIME_ZONE = 'UTC'`); la conversione al fuso dell'utente si fa nel front end. Il "giorno della partita" per i controlli sui periodi è quindi il giorno UTC: limite accettato.
- Le migrazioni sono già su GitHub: non riscriverle, aggiungerne di nuove.
- Database configurato da `.env` (non committato, modello in `.env.example`), letto con `python-dotenv` in `settings.py`. Servono le estensioni `btree_gist` (migrazione `teams/0003`) e `intarray` (`matches/0001`), create con un utente superuser di Postgres.
- Le regole di dati vanno, dove possibile, nei vincoli del database (`UniqueConstraint`, `CheckConstraint`, `ExclusionConstraint` con `violation_error_message` tradotto): Django li verifica anche nei form/admin con `validate_constraints()`. Il `clean()` serve solo per ciò che i vincoli non coprono.
- Django REST Framework non chiama `full_clean()`: ogni `ModelSerializer` di scrittura eredita da `core.api.ModelValidationMixin`, che nel `validate()` esegue `full_clean()` su una copia dell'istanza (errori → 400, `__all__` rinominato in `non_field_errors`). L'utente corrente va nei dati validati con `HiddenField(default=CurrentUserDefault())`, non passato a `save()`.

## Utenti e ruoli

Nessun modello per ruolo: esistono solo `User` (app `users`) e `Club` (account società, 1:1 con `User`, chiave primaria = id utente). I ruoli **non sono salvati**: si ricavano dai periodi in corso negli storici dell'app `teams`, così un utente può cambiare ruolo nel tempo e la storia resta.

- `User` ha anche `weight`, `height` (facoltativi) e l'autorizzazione del genitore: `parent` (FK verso `User`, inverso `children`) + `parent_authorization_date`, entrambi presenti o entrambi vuoti.
- App `teams`: `Team` (di un `Club`) e gli storici basati sulla classe astratta `Period` (`start_date`, `end_date` facoltativa = periodo in corso, vincolo `end_date >= start_date`; `objects.active_on(giorno)` = periodi che comprendono quel giorno, `objects.current()` = attivi oggi). `Team.objects.of_user(user, giorno)` = squadre in cui l'utente ha un periodo attivo quel giorno; `.members(giorno)` = utenti con un periodo attivo quel giorno in quelle squadre:
  - `Registration` (tesseramento): `player` → `User`, `team`, `position`
  - `Assignment` (incarico): `coach` → `User`, `team`, `coach_type`
  - `Directorship` (dirigenza): `executive` → `User`, `club`, `role`
  - Regole di sovrapposizione (date incluse) con `ExclusionConstraint` creati da `no_overlap()`: un calciatore ha un solo tesseramento alla volta; un allenatore può allenare più squadre ma non ha incarichi sovrapposti sulla stessa squadra; una squadra ha un solo primo allenatore alla volta; un dirigente non ha cariche sovrapposte nella stessa società; una società ha un solo presidente alla volta.
  - `Period.clean()` segnala `end_date < start_date` sul campo `end_date`: così Django salta i vincoli di sovrapposizione (Postgres non sa costruire un intervallo invertito).
- Proprietà di `User`: `is_player`, `is_coach`, `is_executive` (periodi attivi oggi), `is_parent` (ha figli autorizzati), `is_club`, `roles` (nomi tradotti), `is_guest` (nessun ruolo → permessi minimi).
- I controlli di coerenza tra tabelle vanno nella validazione (`clean()`), non nello schema.

## Partite (app `matches`)

- `Match`: `home_team`, `away_team`, `kickoff`, `end` (se vuota = `kickoff` + 2 ore, impostata in `clean()` e `save()`), `home_score`/`away_score` (predefinito 0). Lo stato (`status`: programmata, in corso, terminata) è calcolato dall'ora; un rinvio cambia la data, un annullamento cancella la partita.
  - Vincoli: casa ≠ ospite; `end > kickoff` (anche in `clean()` sul campo `end`, come per `Period`); una squadra non gioca due partite sovrapposte (`ExclusionConstraint` su `ARRAY[home, away]` + `TSTZRANGE(kickoff, end)`; con `intarray` la classe GiST per gli array di interi è già quella predefinita, niente `OpClass`).
- `MatchCoach` (supervisione) e `MatchPlayer` (convocati e statistiche) ereditano da `MatchParticipant`:
  - unico partita + persona;
  - `clean()` via `validate_participation()`: incarico/tesseramento con una delle due squadre nel giorno della partita, e nessuna altra partita sovrapposta (controllo tra tabelle, quindi solo in validazione).
- `MatchPlayer`: `minute_in` 0 = titolare (`is_starter`), vuoto = in panchina/non entrato; `minute_out` vuoto = fino alla fine. Vincoli: `minute_out` solo con `minute_in` e non minore; gol e assist solo se entrato.

## Social (app `social`)

- `Post`: `author`, `text`, `visibility` (`Visibility`: pubblico, follower, le mie squadre), `match` facoltativa, `created_at`. La squadra del post non si salva: si ricava dai periodi dell'autore.
  - `Post.objects.visible_to(user)`: pubblici + propri + quelli "follower" di chi l'utente segue + quelli "squadra" dei compagni di squadra di oggi (`Team.objects.of_user(...).members(...)`). Anonimo: solo pubblici. Usa sottoquery (`author__in`, `pk__in`), quindi niente duplicati senza `distinct()`.
- `Comment` (sul post, senza risposte annidate), `Media` (file di **un** post **o** un commento, estensioni in `MEDIA_EXTENSIONS`, salvati in `MEDIA_ROOT/uploads/`), `PostLike` / `CommentLike` (unici per utente + oggetto).
- `Follow`: `follower` → `followed`, unico per coppia, non se stessi. Nessuno storico: smettere di seguire cancella la riga. `user.following` = chi segue, `user.followers` = chi lo segue.
- File caricati: `MEDIA_URL`/`MEDIA_ROOT` in `settings.py`, serviti da Django solo con `DEBUG` (in produzione storage esterno).

## Notifiche (app `notifications`)

- Salvate nel database, **una riga per destinatario**: `Notification(recipient, content_type, object_id, created_at, read_at)` con `GenericForeignKey` `event` verso **l'evento** che l'ha causata. Tipo e autore dell'azione si ricavano dall'evento, non si salvano. Unica per destinatario + evento. `Notification.objects` / `user.notification_set`: `unread()`, `mark_read()`.
- Gli eventi sono i modelli che ereditano dalla classe astratta `Notifiable` (oggi `PostLike`, `CommentLike`, `Comment`, `Follow`, `Post`, `Match`; il loro `Meta` eredita da `Notifiable.Meta`). `Notifiable` porta la `GenericRelation` (cancellare l'evento, es. togliere il like, cancella le sue notifiche) e il metodo `notification_recipients()` che ogni evento implementa: chi avvisare, mai chi ha compiuto l'azione, solo chi ha attivato la preferenza.
  - like → autore del post/commento; commento → autore del post; follow → utente seguito; post → follower dell'autore (post "squadra": solo i follower compagni di squadra); partita → calciatori e allenatori delle due squadre nel giorno della partita.
- Preferenze: booleani in `User`, attivi per default, uno per tipo di evento (`notify_post_likes`, `notify_comment_likes`, `notify_comments`, `notify_follows`, `notify_posts`, `notify_matches`).
- Creazione **esplicita** con `event.notify()` (metodo di `Notifiable`) subito dopo aver creato l'evento: non con i segnali, non da `save()`, non dall'admin. Nelle API lo fa `core.api.NotifyOnCreateMixin` sulle viste di creazione (`transaction.on_commit(event.notify)`: niente notifiche per eventi annullati). Per ora nella stessa richiesta; con molti destinatari si sposterà in background con `django.tasks`. Front end: polling all'inizio.
- **Nuovo tipo di evento** (es. storie): ereditare da `Notifiable`, implementare `notification_recipients()`, aggiungere la preferenza `notify_...` in `User`, usare `NotifyOnCreateMixin` nella vista che lo crea (altrove chiamare `event.notify()`), aggiungerlo a `make_events()` e ai casi di `test_preferences_are_respected` in `notifications/tests.py` (un test fallisce se un modello `Notifiable` non è in `make_events()`).

## API (Django REST Framework)

- Client: app **Flutter** (mobile e web; in produzione il web è servito sullo stesso dominio). Si sviluppa una funzionalità alla volta: endpoint e test in parallelo con la schermata Flutter.
- Autenticazione con token **`django-rest-knox`**: un token per login (dispositivo), salvato come hash, scadenza 30 giorni rinnovata con l'uso (`REST_KNOX` in `settings.py`). Header `Authorization: Token ...`; niente cookie nell'app. `SessionAuthentication` serve solo alla browsable API per chi è entrato nell'admin.
- Default in `REST_FRAMEWORK`: `IsAuthenticated` (le viste pubbliche dichiarano `AllowAny`), `PageNumberPagination` da 20.
- URL sotto `api/`, un `urls.py` per app con `app_name`. `api/auth/` (app `users`): `register/`, `login/` (token + utente), `logout/` (questo dispositivo), `logoutall/`, `me/` (profilo, preferenze di notifica, ruoli: booleani `is_...` per la logica, `roles` tradotti per la visualizzazione).
- Mixin comuni in `core/api.py` (vedi sopra e "Notifiche"). L'helper `make_user` di `teams/tests.py` crea utenti validi: i serializer eseguono `full_clean()`.
- **Schema OpenAPI** con `drf-spectacular` (`api/schema/`, documentazione interattiva in `api/docs/`): da lì il frontend genera client e modelli Dart. Un test (`core.tests.OpenApiSchemaTests`) fallisce se lo schema dà avvisi: le proprietà del modello vanno dichiarate nel serializer con il loro tipo (es. `BooleanField(read_only=True)`), le viste senza serializer annotate con `@extend_schema`. Niente `COMPONENT_SPLIT_REQUEST`: richiesta e risposta le separa già il generatore Dart. Dopo ogni modifica alle API rigenerare lo schema nel frontend (vedi Comandi).
- Sviluppo con l'app: `ALLOWED_HOSTS` da `.env` (`10.0.2.2` = questo PC visto dall'emulatore Android); CORS (`django-cors-headers`) solo con `DEBUG` e solo da `localhost`, per Flutter web su un'altra porta. In produzione il web è sullo stesso dominio: niente CORS.

## Frontend

Repository separato `social_calcio_frontend`, nella cartella accanto (`../social_calcio_frontend`), con il suo `CLAUDE.md`: Flutter, forui, Riverpod, go_router, Dio, client generato da `openapi.yaml` con `swagger_parser`.

## Pylance

Per i falsi positivi dovuti a Django (relazioni inverse e attributi `<fk>_id` creati all'avvio, stub non aggiornati) usare `# pyright: ignore[<regola>]` sulla singola riga, non disattivare le regole. `django-types` provato: non risolve.

Manager con metodi personalizzati: dichiararli tipizzati come il queryset, così Pylance vede i metodi ovunque:
`objects: ClassVar[MyQuerySet] = MyQuerySet.as_manager()  # pyright: ignore[reportAssignmentType, reportIncompatibleVariableOverride]`.
Pylance analizza solo i file aperti: per controllare un file chiuso bisogna chiederne la diagnostica esplicitamente.

## Comandi

```
.venv/Scripts/python.exe manage.py test
.venv/Scripts/python.exe manage.py makemigrations
.venv/Scripts/python.exe manage.py migrate
.venv/Scripts/python.exe manage.py makemessages -l it -i ".venv/*" -i "media/*"
.venv/Scripts/python.exe manage.py compilemessages -l it -i .venv
.venv/Scripts/python.exe manage.py runserver   # per l'app: anche --dart-define=API_URL lato Flutter
.venv/Scripts/python.exe manage.py spectacular --file ../social_calcio_frontend/openapi.yaml   # poi nel frontend: dart run swagger_parser
```

Dopo `makemessages` completare i `msgstr` vuoti nei `.po` delle app. Per creare il catalogo di una nuova app serve prima la cartella `<app>/locale`.

## Note

- `requirements.txt` si aggiorna con `pip freeze > requirements.txt` da Git Bash (da PowerShell 5.1 verrebbe salvato in UTF-16).
- I test usano Postgres: l'utente del database deve poter creare il database di test.
