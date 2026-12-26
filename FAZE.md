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
- [x] Priprema za deploy: `Dockerfile`, `.dockerignore`, `scripts/start.sh` (sluša `$PORT`, baza u `/data`, `SEED_DEMO=1` popuni demo porodicu). Provereno lokalno: `/health`, `/judge`, `/privacy`, `/` → 200; `/confirm/nope` → 410; `/ingest` bez tajne → 401.
- [ ] Deploy iz Git repoa.
- [ ] Tajne samo u podešavanjima hosta: `APP_ENV=prod`, jake `APP_SECRET_KEY` i `WEBHOOK_SECRET`, `APP_BASE_URL=https://…`.
- [ ] Baza: SQLite na trajnom disku (volume) ako host dozvoljava. Bez toga se podaci brišu pri restartu.
- [ ] Ako treba za pravi mejl demo: pokreni `scripts/seed.py` na hostu.
- [x] Privremeni live link preko `cloudflared` tunela (`https://presents-yale-omaha-thesis.trycloudflare.com`, traje dok proces radi). Provereno spolja: `/health`, `/judge`, `/privacy` → 200; `/confirm/nope` → 410; `/ingest` bez tajne → 401; `/hooks/agentboxd` bez potpisa → 401. Potpisan testni webhook (nepoznat pošiljalac) → 200 `ignored_unknown_sender`. Webhook u Agentboxdu preusmeren na tunel, nova tajna upisana u `.env`.
- [ ] Ping `/health` svakih 5 min (besplatan servis za nadzor) da mašina ne spava (treba tek kad Maritime deploy prođe).
- [x] Snimci ekrana za README: `docs/judge.png` (1280), `docs/judge-phone.png` (500) i `docs/confirm.png` (stranica koju unuk dobija), ubačeni u README.
- [x] System design dijagram `docs/design.svg` (baka → Agentboxd → agent → unuk, nazad do bake, SQLite i vakcina), u README sekciji „How it works“.
- [ ] Screenshot Maritime dashboarda i logova (bez tajni) za README — čeka nalog.
- [ ] Ako live i pravi mejl rade: pošalji prvu kratku Devpost prijavu (live link, repo, opis) da uzmeš rani .xyz domen. Posle samo dopunjuj.

**Gotovo kada:** link radi sa telefona, `/judge` prolazi, pravi mejl radi na live adresi.

---

## Faza 3 — Screenshotovi — 31.12–2.1

- [ ] U dolaznom mejlu prepoznaj sliku u prilogu i sačuvaj je.
- [ ] Izvuci tekst sa slike (OCR ili vizuelni model).
- [ ] Ako se tekst ne pročita: baki ide „Pošalji tekst poruke.“
- [ ] OCR tekst ide u isti tok (`extract.py` → `handle_inbound`).
- [ ] Slika se briše zajedno sa porukom posle 7 dana (dodaj brisanje fajla u `cleanup`).
- [ ] Testovi: OCR tekst daje isti NE/DA tok; nečitljiva slika traži tekst; cleanup briše fajl.
- [ ] Opciono: scenario sa slikom u `/judge`.

**Gotovo kada:** prosleđen screenshot lažne poruke daje isti odgovor kao tekst.
**Ako ne stigne do 2.1:** preskoči, prvo završi Fazu 2 i Fazu 7.

---

## Faza 4 — Registracija porodice i potvrda člana — 3–5.1

- [ ] Stranica `/families`: ime porodice, pristanak (obavezno), bakin mejl, članovi (ime, mejl, rod za glagol, redosled).
- [ ] Upis u `family` i `member`, uz vreme pristanka.
- [ ] Verifikacioni mejl svakom članu. `/verify-member/{token}` potvrđuje adresu; token ističe.
- [ ] Nepotvrđen član se nikad ne pita.
- [ ] Testovi: registracija, verifikacija, nepotvrđen se preskače.
- [ ] Ako ostane vremena: stranica gde baka vidi koji su članovi potvrđeni.

**Gotovo kada:** nova porodica može sama da se prijavi i samo potvrđeni članovi dobijaju pitanja.
**Ako ne stigne do 5.1:** preskoči. Demo porodica iz seed-a je dovoljna za sudije.

---

## Faza 5 — Provera linkova — 6–7.1

- [ ] `extract.py`: izvuci linkove iz poruke.
- [ ] Provera bez otvaranja linka iz našeg pregledača: domen, skraćeni link, crna lista. Ne prati redirekciju na internu adresu.
- [ ] Rezultat kao dodatni signal u odgovoru baki (npr. „Poruka sadrži link na sumnjiv domen.“). Ne zamenjuje pitanje unuka.
- [ ] Testovi: običan link, skraćeni link, internu adresu ne otvarati.

**Gotovo kada:** link u poruci se vidi u odgovoru i ne menja osnovni tok.

---

## Faza 6 — AI model (opciono) — 8–9.1

- [ ] Isprobaj model na 10–15 primera iz života: ime, iznos, račun.
- [ ] Ako izvlači bolje od pravila: uključi ga kao prvi korak. Pravila ostaju rezerva kad model padne.
- [ ] Poruka je nepouzdan podatak: model vraća samo polja i ne izvršava naredbe iz poruke. Test za prompt injection i dalje prolazi.
- [ ] Adaption i ID modela samo ako je razlika merljiva. Inače preskoči.

**Gotovo kada:** model je merljivo bolji na tvojim primerima. Ako nije, ne dodaješ ga.

---

## Faza 7 — Pristupačnost, testovi i README — 10–11.1

- [ ] Prođi `/judge` u pregledaču (Edge/Chrome): sva četiri scenarija, na telefonu i na računaru.
- [ ] Tastatura: Tab/Enter kroz `/judge` i `/confirm`, fokus se jasno vidi.
- [ ] NVDA (Windows) čita dugmad i poruke.
- [ ] Zoom 200% i širina 320px: ništa važno ne izlazi sa ekrana. Kontrast je dobar.
- [ ] Favicon i OG slika za pregled linka na mrežama.
- [ ] README: „Try in 30 seconds“ na prvom mestu, tabela pravilo → kod → test, screenshotovi, Agentboxd i Maritime.
- [ ] `py -m pytest -q`: svi testovi prolaze.
- [ ] Osoba koja nije radila na projektu prođe `/judge` bez objašnjenja. Popravi šta zbunjuje.

**Gotovo kada:** nov čovek pokrene po README-u, sudija prođe demo za 30 sekundi.
**10.1:** zamrzni funkcije. Posle samo popravke grešaka.

---

## Faza 8 — Video — 12.1 (rezerva 14.1)

- [ ] Snimi ekran: lažna poruka → prosleđivanje → unuk dobije pitanje → NE → bakin odgovor. Ako radi, ubaci i pravi mejl.
- [ ] Iseci čekanje. Trajanje 60–90 s. Engleski natpisi. Bez glasa (Clipchamp ili CapCut).
- [ ] Prvih 10 s: poruka, prosleđivanje, odgovor.
- [ ] Kratak dijagram „How it works“ i link za demo na kraju.
- [ ] Okači video (YouTube unlisted ili MP4 u repou) i stavi link u README.

**Gotovo kada:** video se otvara bez prijave i traje 60–90 s.

---

## Faza 9 — Devpost prijava — 13.1

- [ ] Naslov i opis: problem (jedan proveren podatak sa linkom), rešenje, 30-sekundno uputstvo, šta je tuđe, tim.
- [ ] Live link, GitHub repo, video, screenshotovi.
- [ ] Spomeni Agentboxd i Maritime. Adaption samo ako je korišćen.
- [ ] Svi članovi tima dodati. Proveri pravilo 16+ za Agentboxd.
- [ ] Pošalji prijavu. Ako Devpost dozvoljava izmene, posle samo doteruj tekst.

**Gotovo kada:** prijava je poslata 13.1.

---

## Faza 10 — Rezerva — 14–17.1

- [ ] 14–15.1: doterivanje prijave i videa, sitne popravke.
- [ ] 16.1: prođi sve linkove (live, repo, video) na tuđem telefonu i računaru.
- [ ] 17.1: proveri live `/judge` i `/health`. Posle 20h ništa ne diraj. Rok je 23:00 GMT+1.

**Gotovo kada:** predato pre roka i sve radi dan posle.

---

## Kratka pravila

- Tajne nikad u git. Samo `.env` i podešavanja hosta.
- Ako nešto zapne duže od jednog dana, preseci: prvo link provera, pa screenshotovi, pa registracija. Vakcina i `/judge` ostaju.
- Posle svake završene faze: kratak unos u dnevnik (3 stavke) i mali commit.
