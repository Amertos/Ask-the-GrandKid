# Ask the Grandkid — faze rada (korak po korak)

Radi odozgo. Ne prelazi na sledeću fazu dok „Gotovo kada“ nije tačno.
Interni rok za predaju: **13.1.2027.** Rok za sve funkcije: **10.1.2027.** Zvanični rok: **17.1.2027. 23:00 GMT+1**.

| Faza | Datum | Cilj |
|---|---|---|
| 0. Temelj | urađeno 24–25.12 | Tok, sigurnost, `/judge`, testovi |
| 1. Pravi mejl | 25–27.12 | Agentboxd šalje i prima mejl |
| 2. Live i rana predaja | 28–30.12 | Maritime, domen, prva prijava |
| 3. Screenshotovi | 31.12–2.1 | Slika → OCR → isti tok |
| 4. Registracija | 3–5.1 | Porodica se sama prijavljuje |
| 5. Provera linkova | 6–7.1 | Link kao dodatni signal |
| 6. AI model (opciono) | 8–9.1 | Samo ako je merljivo bolji |
| 7. Pristupačnost i README | 10–11.1 | Sudija sve provede bez pomoći |
| 8. Video | 12.1 (rezerva 14.1) | 60–90 s, engleski natpisi |
| 9. Devpost prijava | 13.1 | Prijava poslata |
| 10. Rezerva | 14–17.1 | Sve radi dan posle roka |

---

## Faza 0 — Temelj (urađeno)

- [x] FastAPI aplikacija, SQLite baza, šabloni, CSS bez biblioteka.
- [x] Tok: prosleđivanje → pitanje unuku → NE / DA / bez odgovora.
- [x] Precizan DA (iznos + račun), „Na koga misliš?“, eskalacija, fallback „pozovi na stari broj“.
- [x] Sigurnost: potvrda samo dugmetom, jednokratan token, HMAC otisci, vakcina, webhook tajna, brisanje posle 7 dana, ograničenje broja poruka.
- [x] `/judge` sa dva telefona: NE, DA, ćutanje, „Bako, ja sam“.
- [x] Testovi prolaze (19 posle Faze 0, 37 posle Faze 1).

---

## Faza 1 — Pravi mejl (Agentboxd) — 25–27.12

Cilj: baka pošalje mejl sa Gmaila, Marko dobije pitanje na Gmail, baka dobije odgovor.

- [x] Napravi Agentboxd nalog (svi u timu 16+). Uzmi inbox, API ključ i webhook tajnu. Upiši ih u `.env`, ne u git. (Inbox `ask-the-grandkid@homingbox.net`, ključ i tajna u `.env`.)
- [x] Pročitaj njihovu dokumentaciju: kako stiže dolazni mejl i kako se šalje odlazni. Zapiši tačna imena polja.
- [x] Napravi `app/agentboxd.py`: potpis, dolazni JSON → `from_email`, `text`, `subject` → `handle_inbound`, slanje preko API-ja, registracija webhooka.
- [x] Proveri potpis pre obrade (HMAC nad sirovim telom, prozor 5 min). Bez ispravnog potpisa → 401.
- [x] U `app/mail.py` dodaj slanje preko Agentboxd kad postoje ključ i inbox. Kad ih nema, ostaje stari outbox za razvoj i testove.
- [x] Nove varijable dodaj u `app/config.py` i `.env.example`. `.env` se sada sam učitava.
- [x] Skripta `scripts/register_webhook.py` registruje `POST /hooks/agentboxd` (događaji `message.received`, `message.enriched`, `message.released`).
- [x] Testovi: potpis i istek vremena, dolazni JSON daje `asked`, dupli događaj se preskače, odlazni mejl ide na API, greška ne ruši tok, bez ključa radi outbox.
- [x] Pravi test: Gmail (baka) → inbox agenta → Marko dobije „Da li je ovo ti?“ → NE → baka dobije „Ne šalji novac.“ Proveri i spam/promocije. (Prošlo 25.12: poruka pročitana, poslat link, kliknuto NE, odgovor poslat, račun u vakcini.)

Kod je gotov (25.12). Nalog, ključ i inbox su u `.env`. Slanje radi (`delivered`). Webhook je registrovan na privremeni tunel (`https://…serveousercontent.com/hooks/agentboxd`); potpis i dostava prolaze (`succeeded`). Poruke sa drugih Agentboxd inboxa nose `channel: "agent"` i aplikacija ih namerno preskače, pa pravi test mora sa običnog Gmaila. Pravi tok je prošao 25.12 sa Gmailom. Za stabilan link treba deploy (Faza 2).

Važno: Agentboxd po defaultu uključuje screening („Agents get only screened mail“). Poruka koja liči na prevaru se tada zadržava (`held`) i ne stiže agentu dok je vlasnik ručno ne pusti u dashboardu (tada stiže `message.released`). Naš ključ nema `messages:release`. Za tok bez ručnog koraka isključi tu opciju u Agentboxd podešavanjima.

**Gotovo kada:** pravi mejl tok radi sa dva Gmail naloga.
**Ako zapne 2 dana:** nastavi Fazu 2 (sudije ionako koriste `/judge`), mejl spoji kasnije.

---

## Faza 2 — Live na Maritime i rana predaja — 28–30.12

- [ ] Maritime nalog i novi projekat (prvi mesec traži karticu; otkaži pre naplate ako treba).
- [ ] Deploy iz Git repoa.
- [ ] Tajne samo u podešavanjima hosta: `APP_ENV=prod`, jake `APP_SECRET_KEY` i `WEBHOOK_SECRET`, `APP_BASE_URL=https://…`.
- [ ] Baza: SQLite na trajnom disku (volume) ako host dozvoljava. Bez toga se podaci brišu pri restartu.
- [ ] Ako treba za pravi mejl demo: pokreni `scripts/seed.py` na hostu.
- [ ] Ping `/health` svakih 5 min (besplatan servis za nadzor) da mašina ne spava.
- [ ] Provera uživo: `/judge` sa telefona, `/privacy`, `/confirm/bad` → 410, `/ingest` bez tajne → 401.
- [ ] Screenshot Maritime dashboarda i logova (bez tajni) za README.
- [ ] Ako live i pravi mejl rade: pošalji prvu kratku Devpost prijavu (live link, repo, opis) da uzmeš rani .xyz domen. Posle samo dopunjuj.

**Gotovo kada:** link radi sa telefona, `/judge` prolazi, pravi mejl radi na live adresi.

---
