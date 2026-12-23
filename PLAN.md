# Ask the Grandkid — plan projekta (Syntax Hacks 2026)

Rok: **17.01.2027. 23:00 GMT+1** (Devpost). Danas: 24.12.2026. ~24 dana.
Sve mora biti napravljeno u toku hackathona.

---

## 1. Šta projekat sadrži (MVP, po prioritetu)

Fokus je tačno ovim redom. Ako nešto mora da se skrati, skraćuje se odozdo.

1. **Prosledi → pitaj unuka → vrati odgovor** (mora da radi besprekorno)
   - Porodica se jednom prijavi i upiše proverene kontakte (ime, mejl, telefon).
   - Baka prosleđuje sumnjivu poruku (tekst) ili screenshot na mejl agenta.
   - Agent prepozna za koga se pošiljalac predstavlja ("Ja sam Marko, hitno mi treba 300€").
   - Agent nađe pravog Marka u porodici i pošalje mu: „Da li si ovo ti?“ sa NE / DA.
   - **NE** → baka dobija: „Ne šalji novac.“
   - **DA** mora da bude precizan: unuk ne potvrđuje samo da je poslao poruku, nego vidi **iznos i račun** i potvrđuje taj zahtev. Baki piše: „Marko je potvrdio ovaj zahtev“ (iznos + račun), a ne „Bezbedno je“.
   - **Nema odgovora** → agent pita drugog člana porodice; ako i on ćuti → baka dobija: „Još nije potvrđeno, pozovi Marka na stari broj.“
   - **Ako nije jasno ko se predstavlja** („Bako, ja sam“): agent ne pogađa sam, nego pita baku jedno kratko pitanje: „Na koga misliš da liči?“ i tek onda traži tog člana.
   - **Ako nema iznosa ili računa:** DA dugme ne radi dok unuk ne potvrdi iznos i račun (ili ih sam upiše). Nema iznosa i računa → nema potvrde.
   - **Ako poruka nije zahtev za novac** (npr. „Kako si?“): agent ne pita nikoga i ne šalje upozorenje.
2. **Režim za sudije**
   - Jedna stranica, dva simulirana telefona: bakin i unukov.
   - Bez registracije, bez logina. Sudija sam pritisne NE (i proba DA i „nema odgovora“).
   - Dugme „Restart“ da sudija može ponovo.
   - Režim za sudije radi na posebnim demo podacima i ne šalje prave mejlove. Stranica je na engleskom za strane sudije.
3. **Screenshotovi**
   - Agent prima screenshot na mejl (slika u prilogu).
   - OCR / vizuelni model izvuče tekst i pošiljaoca, pa dalje ide isti tok.
   - Ako se tekst ne pročita dobro, agent odgovara baki: „Pošalji tekst poruke.“
4. **Vakcina**
   - Potvrđena prevara (NE od pravog člana) ulazi u porodičnu vakcinu.
   - Kad se isti prevarant (isti telefon/račun/tekst) pojavi kod druge porodice, ona dobija upozorenje.
5. **Provera linkova**
   - Ako poruka ima link, agent ga proveri (domen, skraćeni link, crna lista) i to doda kao dodatni signal.
   - Ovo je poslednje: poruka bez linka je glavni slučaj i mora da radi bez ovoga.

**Van opsega (ne raditi):** mobilna aplikacija, SMS integracija, povezivanje sa bankom, pravi pozivi. Sve što nije mejl + veb stranica se preskače.

---

## 2. Sigurnosna pravila (moraju u kod, ne samo u tekst)

- **Potvrda samo dugmetom.** Otvaranje linka ne sme ništa da potvrdi (mejl skeneri otvaraju linkove sami). GET /link samo prikaže stranicu; potvrda je POST na dugme.
- **Link je jednokratan i ističe** (npr. 24h). Posle upotrebe ili isteka → poruka „link više ne važi“.
- **Agent reaguje samo na registrovane adrese.** Nepoznat pošiljalac → tiho odbijanje ili univerzalna poruka, bez obrade.
- **Deljeni brojevi i računi se ne čuvaju sirovi.** Čuva se samo HMAC otisak sa tajnim ključem (`HMAC-SHA256(key, normalizovan_broj)`). Isto važi za vakcinu i za pretragu.
- **Deduplikacija vakcine** ide po HMAC otisku, ne po originalu.
- **Upozorenje drugoj porodici** kaže samo da je neko prijavio isti račun/broj. Ne sadrži tekst, ime ni adresu prve porodice.
- **Privatnost:** poruke i screenshotovi se brišu posle roka (npr. 7 dana). Postoji kratka stranica „Privatnost“ na kojoj piše šta se čuva i koliko.
- **Kontakti članova porodice** (mejl, telefon) koriste se samo unutar te porodice i ne dele se.
- **Pristanak:** porodica pri registraciji pristaje na obradu, na verifikacione mejlove članova i na upozorenja drugim porodicama (vakcina).
- **Webhook je zaštićen:** `POST /ingest` prima samo poziv sa ispravnim potpisom/tajnom (Agentboxd). Bez toga → odbij.
- **Član je potvrđen:** adresa se pita samo posle verifikacionog mejla. Nepotvrđena adresa se nikad ne pita.
- **Poruka prevaranta je nepouzdan podatak:** LLM sme da izvuče samo ime, iznos, račun i link. Ne sme da izvrši nijednu naredbu iz poruke (prompt injection).
- **Prvi odgovor važi.** Posle odluke ostali odgovori se ignorišu i stranica kaže „Već je odgovoreno“.
- **Ograničenje:** max N zahteva po pošiljaocu i po članu na sat. Prekoračenje → „Previše poruka, pokušaj kasnije“.
- **Link iz poruke se ne otvara** iz našeg pregledača sa kredencijalima. Proveravaju se samo domen, skraćenje i crna lista. Ne prati se redirekcija na internu adresu.
- **Ako servis padne:** baka unapred zna pravilo: **nema odgovora, nema novca.** To piše u prvom (dobrodošlom) mejlu.
- Tajni ključ (HMAC, potpis linkova) isključivo u env varijablama, ne u git.

---

## 3. Tehnička arhitektura

```
Bakin mejl (Agentboxd inbox)
        │  poruka / screenshot
        ▼
Agent (Maritime, izolovana mašina)
  ├─ parsiranje poruke (tekst ili OCR slike, LLM)
  ├─ ko se predstavlja → lookup u porodici (samo registrovani mejlovi)
  ├─ provera linka (opciono) + HMAC lookup vakcine
  ├─ mejl pravom članu: „Da li si ovo ti?“ (jednokratan link, dugme)
  ├─ čekanje odgovora / timeout → drugi član → „pozovi na stari broj“
  ├─ odgovor baki (Agentboxd)
  └─ pozadinski posao (svakih 1 min):
        isteklo vreme → pitaj sledećeg člana → posle poslednjeg, pošalji baki fallback
        brisanje poruka i screenshotova posle 7 dana; brisanje isteklih tokena
        │
        ▼
Veb stranica (live link)
  ├─ /judge  — dva simulirana telefona, dugme NE/DA, bez registracije
  └─ /confirm — stranica za jednokratnu potvrdu (POST na dugme)
```

**Predlog stacka (prilagoditi, ne prekomplikovati):**
- Backend: Python + FastAPI (ili Node) — jedan servis, jedan proces.
- Baza: SQLite za hackathon (porodice, kontakti, zahtevi za potvrdu, vakcina sa HMAC otiscima).
- Agent + mejl: **Agentboxd** (inbox za agenta; svi u timu moraju 16+).
- Hosting agenta: **Maritime** (agent na svojoj izolovanoj mašini). Traži karticu za besplatan prvi mesec, otkazati pre naplate ako treba.
- Veb stranica: ista aplikacija ili statični deo na istom hostu.
- LLM za prepoznavanje lažnog predstavljanja i OCR: po potrebi. **Adaption** samo ako model stvarno poboljšava prepoznavanje (uslov za tu nagradu: završen AutoScientist run + ID modela u prijavi).
- Jezik: mejlovi baki na srpskom. Stranica za potvrdu i režim za sudije na engleskom (mogu i srpski po izboru). Svi tekstovi na jednom mestu.
- Fajlovi (screenshotovi): čuvaju se sa rokom brisanja; briše ih isti pozadinski posao.

**Minimalni model podataka:**
- `family` (id, ime, jezik, pristanak_at, kreirano)
- `member` (family_id, ime, rola, mejl, telefon, redosled_za_pitanje, verifikovan_at, aktivan)
- `verification` (id, family_id, claimed_person_id, message_text, iznos, racun, status: pending/yes/no/timeout, token_hash, expires_at, used_at, asked_member_id, ask_order, answer_iznos, answer_racun, created_at, delete_at)
- `vaccine` (hmac_phone, hmac_account, hmac_message, kind, family_id, created_at)

**Minimalni API:**
- `POST /ingest` — dolazni mejl (Agentboxd webhook, proverava potpis).
- `GET /confirm/:token` — prikaz stranice (ništa ne menja).
- `POST /confirm/:token` — DA/NE (jednokratno, prvi odgovor važi).
- `GET /verify-member/:token` — potvrda adrese člana.
- `GET /judge` + `POST /judge/*` — simulacija za sudije (demo podaci).
- `GET /privacy` — kratka stranica o podacima.
- `POST /families` — registracija (samo ako stigne vreme; za demo može seed).
- Seed skripta: demo porodica sa 3 člana da sve radi bez registracije.

---

## 4. Režim za sudije — kako izgleda

Jedna stranica, dve kolone (na telefonu se slažu jedna pod drugu):
- **Levo: bakin telefon** — pokazuje primljenu poruku od „Marka“ i kasnije odgovor agenta („Ne šalji novac“ / „Potvrđeno“ / „Još nije potvrđeno, pozovi Marka na stari broj“).
- **Desno: unukov telefon** — dolazi „Da li si ovo ti?“ sa iznosom i računom, dugmadima **DA** i **NE** (i treća opcija „Ne odgovara“ za simulaciju ćutanja). DA je aktivan samo kad su iznos i račun prikazani.
- Sudija pritisne NE → baka u roku od 1s vidi „Ne šalji novac“.
- Dugme „Novi slučaj“ resetuje scenu.
- Bez registracije, bez mejla — sve radi lokalno u demou. Stranica je na engleskom.
- Tri scenarija moraju da rade: NE, DA, nema odgovora.

---

## 5. Rok plan (24 dana, sa rezervom)

| Dani | Šta se radi | Gotovo kada... |
|---|---|---|
| 1–2 (24–25.12) | Skeleton, Git repo, README kostur, model podataka, Agentboxd inbox | Server se diže, prima mejl |
| 3–5 (26–28.12) | Tok prosledi → pitaj → odgovor: DA/NE, precizan DA (iznos + račun), timeout → drugi član, fallback „pozovi na stari broj“ | Rade sva tri ishoda: NE, DA, nema odgovora |
| 6–7 (29–30.12) | Jednokratan link, istek, dugme samo POST, HMAC otisci, samo registrovani i potvrđeni pošiljaoci, zaštita webhooka, prompt injection | Sigurnosna pravila u kodu i testirana |
| 8–9 (31.12–1.1) | **Režim za sudije** (dva telefona, NE/DA/ćutanje, reset) | Sudija može sam da prođe ceo tok bez registracije |
| 10–12 (2–4.1) | Screenshotovi: prijem slike + OCR + isti tok | Screenshot prevaranta daje isti odgovor |
| 13–15 (5–7.1) | Vakcina: upis prevare, upozorenje drugoj porodici, dedup po HMAC-u | Druga porodica dobija upozorenje |
| 16–17 (8–9.1) | Provera linkova (domen, skraćeni linkovi) | Link se prikaže u odgovoru kao dodatni signal |
| 18–19 (10–11.1) | Deploy na Maritime, pravi domen, provera sa pravog mejla i telefona (Gmail aplikacija) | Live link radi sa telefona |
| 20–21 (12–13.1) | Poliranje, testovi celog toka, rubni slučajevi, pristupačnost (kontrast, tastatura, screen reader, zoom 200%), README sa setup koracima | Nov čovek može da pokrene po README-u |
| 22 (14.1) | Video: snimak ekrana 60–90s, natpisi na engleskom, bez glasa (Clipchamp/CapCut) | Video snimljen i okačen |
| 23 (15.1) | Devpost prijava: opis, live link, GitHub, video, svi članovi tima. Deck preskočiti ako nema vremena | Prijava poslata |
| 24 (16–17.1) | Rezerva i rana predaja | Predato pre roka |

**Rano predati:** besplatan .xyz domen dobijaju timovi koji prvi predaju, do popune mesta. Predaj čim imaš prvu verziju koja radi. Ako Devpost dozvoljava izmene posle predaje, posle ažuriraj prijavu.

---

## 6. Šta prijava na Devpost mora da sadrži

**Obavezno:**
- **Opis projekta:** šta radi, za koga je (baka + porodica), kako da se proba (tačan URL režima za sudije i 3 koraka: otvori /judge → pritisni NE → vidi bakin odgovor), spomenuti sve bitne delove: screenshotovi, vakcina, jednokratni link, HMAC, pristupačnost (velik tekst, kontrast, radi bez slika), Agentboxd, Maritime, Adaption (ako se koristi).
- **Live link:** URL gde sudija otvori projekat (deployovan sajt / režim za sudije).
- **Kod:** javni GitHub repo sa README uputstvom i koracima za pokretanje. Ako treba privatni API ključ → test ključ ili snimljen prolaz kroz aplikaciju.
- **Svi članovi tima** dodati na prijavu.
- Navesti šta nije naše (biblioteke, AI alati, tuđi kod).

**Preporučeno:**
- **Video (60–90 sekundi):** snimak ekrana sa kratkim natpisima na engleskom, bez glasa. Muzika nije potrebna. Pravila traže da se projekat prikaže i objasni, a to može tekstom na ekranu umesto glasom. Ostaješ u konkurenciji za najbolji demo video.
- **Pitch deck (PDF/Slides):** opciono, može da se preskoči ako nema vremena.
