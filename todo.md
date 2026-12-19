# TODO

Punti lasciati in sospeso, controllati sul codice il 19/12/2026.

## Prima di scrivere le API

- [x] **Visibilità dei post**: la sceglie l'autore, post per post (`Post.objects.visible_by(user)`).
- [ ] **Visibilità delle storie**: ora `Story.active()` le restituisce tutte, a chiunque. Decidere se usare le stesse regole dei post.
- [ ] **Partire sempre da `Post.objects.visible_by(request.user)`**, anche per like e commenti: altrimenti si può commentare o mettere like a un post che non si può vedere.
- [ ] **Richiamare `full_clean()` nelle API**: DRF non esegue `clean()` da solo. Senza, non valgono le regole su email del genitore, convocati e supervisori, né i formati ammessi dei media fuori dai serializer.
- [ ] **Tradurre gli errori del database in 400/409** con un `EXCEPTION_HANDLER` di DRF, solo per i vincoli conosciuti. Gli altri restano 500.
- [ ] **Aggiungere `rest_framework` a `INSTALLED_APPS`.**

## Prima di avere utenti veri

- [ ] **Minorenni**: `parent_email` viene solo salvata, nessuno verifica che il genitore abbia autorizzato.
- [ ] **Email con maiuscole diverse**: `Mario@x.it` e `mario@x.it` sono due account. Salvarla in minuscolo o usare un vincolo su `Lower("email")`.
- [ ] **Cancellazione dell'account**: chi è stato convocato o ha supervisionato una partita non si può eliminare (`RESTRICT`). Valutare l'anonimizzazione.
- [ ] **File dei media privati**: il nome casuale rende il link difficile da indovinare, non protetto. Serve un controllo se i post non sono visibili a tutti.
- [ ] **Configurazione**: spostare `DEBUG`, `SECRET_KEY` e `ALLOWED_HOSTS` in `.env`, con una chiave nuova (quella attuale è in git).

## social

- [ ] **Allenatori e dirigenti non vedono i post `team` e `society`**: `visible_by` guarda solo `TeamPlayerHistory`. Decidere se includere anche `TeamTrainerHistory` e `SocietyHistory`.
- [ ] **Eliminare il file quando si elimina la riga**: segnale `post_delete` su `Post` e `Story`, con `transaction.on_commit`. Non usare `delete()` del modello: non viene chiamato nelle eliminazioni a cascata.
- [ ] Test per l'eliminazione dei file, con `captureOnCommitCallbacks(execute=True)`.
- [ ] **Eliminare il vecchio file quando si sostituisce il media** di un post o di una storia: il segnale non copre questo caso.
- [ ] **`related_name` di `FollowerData`**: `user.followed` restituisce chi segue l'utente. Più chiari `following` e `followers`.
- [ ] **Formati dei media**: si controlla solo l'estensione, non il contenuto. Decidere anche una dimensione massima e se accettare `jpeg`, `heic` (iPhone) e `mov`.
- [ ] Decidere se un post può avere solo testo, o solo media: ora sono obbligatori entrambi.

## matches

- [ ] **Partite senza fine**: con `end` vuoto una partita blocca tutte le successive delle due squadre. Valutare se renderlo obbligatorio.
- [ ] **Gol e assist fuori dal gioco**: si accetta un minuto in cui il giocatore non era in campo, anche il 500.
- [ ] **Chi può supervisionare**: ora qualsiasi utente, anche chi non è allenatore.
- [ ] **Supervisori**: la regola sta solo in `clean()`. Non scatta se si sposta l'orario di una partita, né con due salvataggi simultanei.
- [ ] Rinominare il vincolo `end_after_start` di `CalledUpPlayer`, troppo simile a quelli delle date. Ad esempio `calledupplayer_exit_after_entry`.

## users

- [ ] Decidere se due squadre della stessa società possono avere lo stesso nome.
- [ ] Decidere se un giocatore può essere tesserato in due squadre insieme, ad esempio U17 e U19: ora è vietato.
- [ ] `Society.vat_number`: decidere se deve essere unico e controllarne il formato.

## utils

- [ ] **Date invertite con `full_clean()`**: i vincoli con le date danno un `DataError` invece di un errore leggibile. Rimettere il `clean()` nel mixin se si usano l'admin o `full_clean()` nelle API.

## Progetto

- [ ] Commit di `social/` e della migrazione `matches/0009`: non sono ancora in git.
- [ ] Togliere `django-rest-framework==0.1.0` da `requirements.txt`: quello giusto è `djangorestframework`.
- [ ] Registrare i modelli nell'admin, usando `UserAdmin` per `User`. In `add_fieldsets` servono anche email, nome, cognome e data di nascita.
- [ ] Eliminare i resti della vecchia versione, se non servono: `db.sqlite3`, `core/`, `locale/`.
