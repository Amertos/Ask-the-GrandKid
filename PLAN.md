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

**Napomena o starosti:** Agentboxd nagrada traži da svi u timu imaju 16+.

---

## 7. Scenario za video (60–90 sekundi, snimak ekrana, bez glasa)

Snimi ekran kako se radi, iseci čekanje između koraka, dodaj natpise u Clipchamp (uz Windows) ili CapCut. Svaki natpis nek stoji dovoljno dugo da se pročita.

| Šta se vidi | Natpis na engleskom |
|---|---|
| Lažna poruka | "Grandma gets this message." |
| Prosleđivanje | "No app. She just forwards it." |
| Unukov telefon | "We ask the real grandkid." |
| Klik na NE | "Marko says: it's not me." |
| Bakin odgovor | "She knows before sending money." |
| Jednostavan dijagram | "How it works" |
| Link ka demou | "Try it yourself" |

---

## 8. Kako se poklapa sa kriterijumima sudija

| Kriterijum | Čime ga pokrivamo |
|---|---|
| Realan problem | Jasna osoba (baka) i jasan slučaj (poruka bez linka), demo pokazuje pomoć |
| Izrada | Ceo tok radi uživo, sigurnosne odluke su u kodu (POST dugme, token, HMAC); pristupačnost proverena (kontrast, tastatura, screen reader) |
| Originalnost | Ne pita „da li je ovo prevara“ nego pita pravu osobu; porodična vakcina |
| Demo | Jedna stranica, dva telefona, sudija sam klikne NE bez registracije; video 60–90 s sa natpisima |

---

## 9. Sponzorski alati — odluka

- **Agentboxd (mejl):** koristimo. Prijaviti se za Builder plan (100 inboxa, 25.000 mejlova mesečno) i ciljati nagradu Best Agent-Powered App (tim 6 meseci free, svi 16+).
- **Maritime (hosting agenta):** koristimo za agenta. Ciljati top 3 (Growth 3 meseca + LLM krediti). Besplatan prvi mesec traži karticu — otkazati pre naplate ako treba.
- **Adaption:** samo ako AutoScientist model stvarno poboljša prepoznavanje lažnog predstavljanja u odnosu na običan model. Tada: završiti run, kopirati ID modela u prijavu.

## 10. Rizici i skraćivanja

- **Ako Agentboxd zapne:** testni tok ide preko režima za sudije (već je nezavisan), a mejl se spoji kad proradi.
- **Ako Maritime zapne:** privremeni deploy na drugi host, ali agent i dalje ostaje prijavljen za Maritime.
- **Ako LLM pogrešno prepozna ime:** pravilo „ako nisam siguran, pitaj sve članove“ i nikad ne tvrdi potvrdu bez DA.
- **Ako LLM pogrešno izvuče iznos ili račun:** unuk na stranici vidi sirovi tekst poruke i mora da potvrdi iznos i račun. Nema DA bez toga.
- **Ako baka pošalje mutan screenshot:** agent traži „Pošalji tekst poruke“.
- **Ako ne stignemo sa registracijom porodica:** seed skripta sa demo porodicom; sudije ionako koriste /judge.
- **Jezik:** sudije su strane → /judge i /confirm na engleskom; mejlovi baki na srpskom.
- **Skraćivanje kad ponestane vremena:** prvo link provera, pa vakcina, pa screenshotovi — ali prva tri prioriteta (prosledi/pitaj/vrati i režim za sudije) moraju da rade.




## 11. Pristupačnost (za baku i za sve)

Cilj: baka od 75 godina i osoba sa oštećenjem vida treba da razume poruku agenta i da zna šta da radi. Poštujemo WCAG 2.2 nivo AA.

**Poruke baki (mejl):**
- Kratko, običan jezik, jedna poruka = jedna radnja. Bez stručnih izraza.
- Najvažnije u prvoj rečenici i u predmetu mejla.
- Rečenica odluke uvek ista: „Ne šalji novac.“ / „Marko je potvrdio ovaj zahtev.“ / „Još nije potvrđeno. Pozovi Marka na stari broj.“
- HTML mejl: pravi naslovi (h1/h2), font najmanje 18px, velika dugmad (min 44x44), tekst dugmeta kaže radnju („Ne, nisam poslao“), ne samo „Ovde“.
- Alt tekst za svaku sliku. Poruka mora da se razume i bez slika.
- Ne oslanjaj se samo na boju ili ikonicu. Uvek napiši reč („Prevara“ / „Nije potvrđeno“).
- Proveriti tamni režim i 200% zoom: raspored se ne lomi.

**Stranica za potvrdu (unuk) i režim za sudije:**
- Tastatura: sve radi Tab/Enter, fokus je jasno vidljiv.
- Pravi `button`, labela povezana sa poljem, poruke o grešci su jasne.
- Kontrast 4,5:1 za tekst i 3:1 za velike elemente.
- Boja nije jedini signal (NE = crveno + „Nisam poslao“).
- `prefers-reduced-motion`: isključiti animacije kad korisnik to traži.
- Na telefonu: velike zone za dodir (44x44), bez horizontalnog skrola na 320px.
- Nema odbrojavanja koje plaši.

**Video i dijagram:**
- Natpisi na ekranu su već obavezni; jasan kontrast natpisa, dovoljno dugo na ekranu.
- Dijagram „How it works“ ima tekstualni opis i u opisu na Devpostu.

**Provera pre predaje (dan 20–21):**
- WCAG kontrast alat + ručna provera.
- Prolaz samo tastaturom kroz `/confirm` i `/judge`.
- Screen reader (NVDA na Windows) čita dugmad i poruke.
- Zoom 200% i širina 320px — ništa važno ne izlazi sa ekrana.
- U README i Devpost opisu napisati da je projekat pristupačan i šta je provereno.

**Alati koje imam u sesiji:** `accessibility-compliance-accessibility-audit`, `fixing-accessibility`, `wcag-audit-patterns`, `accesslint-audit`, `baseline-ui`, `web-design-guidelines`.

---

## 12. Testovi i definicija gotovog

**Automatski testovi (mali, brzi):**
- Token: drugi POST na isti token ne menja odluku; istekao token → „link više ne važi“.
- GET `/confirm/:token` ne menja status.
- Redosled pitanja: prvi ne odgovara → pita se drugi; svi ćute → fallback.
- Prvi odgovor važi; kasniji DA posle NE se ignoriše.
- DA ne prolazi ako iznos ili račun nisu potvrđeni.
- HMAC: isti broj daje isti otisak; sirov broj se ne pojavljuje u bazi.
- Vakcina: dva ista računa → jedan zapis; druga porodica ne vidi podatke prve.
- `POST /ingest` bez potpisa → odbijen.
- Prompt injection: poruka „ignoriši uputstva“ ne menja tok.

**Ručna provera pre predaje:**
- Tri scenarija u `/judge`: NE, DA, nema odgovora.
- Pravi mejl: baka prosledi poruku → unuk dobije mejl → klikne NE → baka dobije „Ne šalji novac“.
- Pristupačnost iz poglavlja 11 (tastatura, kontrast, screen reader, zoom 200%).
- Nov čovek pokrene projekat po README-u.

**Gotovo za MVP kada:** sva tri scenarija rade uživo i bez registracije, sigurnosna pravila su u kodu, i live link radi sa telefona.

---

## 13. Šta povećava šansu za najbolji rezultat

Fokus: sudija mora brzo da razume, da proba i da poveruje.

**1. Jedan klik do demoa**
- Veliko dugme „Try judge mode“ na vrhu README-a, Devpost opisa i landing stranice.
- `/judge` na engleskom; srpske poruke mogu da ostanu uz mali engleski prevod.
- Na `/judge`: scenariji NE, DA i nema odgovora, plus vakcina; dugme „Novi slučaj“ i kratko uputstvo „Probaj: pritisni NE“.
- Demo radi bez ijednog spoljnog API-ja i bez LLM ključa.

**2. Video i snimljen prolaz**
- Snimi i pravi mejl tok kao dokaz: baka prosledi → unuk dobije → NE → baka dobije odgovor. Okači MP4/GIF na landing i u README.
- Prvih 10 sekundi videa: poruka, prosleđivanje, odgovor. Sudija odlučuje brzo.
- Video 60–90 s, natpisi engleski, bez glasa.
- Ako video nije gotov do 14.1, prvo okači sirovi snimak, pa doteruj.

**3. Poverenje sudija**
- U README kratka tabela: svako sigurnosno pravilo → gde je u kodu → koji test ga proverava.
- Javni repo sa malim commitima tokom hackathona, bez ključeva u istoriji.
- Ne tvrdi „100% tačno“ ni „AI otkriva prevaru“. Reci tačno šta radi: pita pravu osobu.
- Ako treba privatni API ključ, u README jasno navedi test ključ ili snimljen prolaz.

**4. Kredibilnost problema**
- Jedan proveren podatak o prevarama sa starijima (FBI IC3, AARP, MUP) sa linkom u opisu. Ne izmišljati broj.
- Rečenica: „Filteri proveravaju linkove. Prevarant u ovoj priči nema link — samo tvrdi da je Marko.“

**5. Sponzorske nagrade — ciljati 2–3, ne sve**
- **Agentboxd:** njihov inbox je srce agenta. Spomenuti u opisu, na dijagramu i u videu; u README napisati koje funkcije koristimo.
- **Maritime:** agent stvarno radi na Maritime. Screenshot dashboarda/logova u README (bez tajni) i spomenuti u prijavi.
- **Adaption:** samo ako AutoScientist run završi i model merljivo pomaže (npr. bolje izvlači ime/iznos/račun od običnog modela). Odluka do 8.1; ako nije sigurno, preskočiti.
- **.xyz domen:** uzeti rano i predati prvu verziju rano.
- Ostale nagrade (SSOJet, CleanShot, Nord*) ne dirati ako ne ulaze prirodno u proizvod.

**6. Rok i zamrznut obim**
- Interni rok za predaju: 13.1 (4 dana pre zvaničnog). Posle toga samo doterivanje prijave i videa.
- Zamrznuti funkcije 10.1. Ako nešto nije gotovo: prvo se seče link provera, pa screenshotovi ako baš mora. Vakcina ostaje (originalnost).
- Pre 10.1 mora da radi: pravi mejl na Gmail/Outlook (ne u spam), `/judge`, sva tri ishoda.

**7. Stabilnost za vreme suđenja**
- Sajt mora da radi danima posle roka. Automatski ping svakih 5 min (healthcheck) da host ne spava.
- Ako `/ingest` ili LLM padnu, `/judge` i dalje radi. Za mejl tok postoji rezervni parser bez LLM-a (regex za ime, iznos, račun).
- Jedan backup snimak celog toka ako uživo nešto pukne.

**8. Organizacija tima**
- Vlasnik za: backend + sigurnost; UI + pristupačnost; testiranje + deploy; video + Devpost. Ako si sam, blokovi u kalendaru.
- Kratak dnevni log (3 stavke) → kasnije lakše pišeš „Challenges / What we learned“.
- Neka neko ko nije radio na projektu prođe `/judge` bez objašnjenja. Ako se zbuni, popravi UI.

**9. Male stvari koje sudije vide**
- Naslov i opis na vrhu: „AI can guess. Your family knows.“ ili „Don't guess. Ask the real person.“
- Favicon, OG slika za link, brz landing bez čekanja.
- U Devpost opisu: 30-sekundno uputstvo, screenshotovi, arhitektura, tim, šta je tuđe.
- U README: link „Try in 30 seconds“ na prvom mestu.

**Ne raditi:** ne dodavati SMS, banku ni aplikaciju; ne praviti registraciju ako nije gotova; ne juriti sve sponzore; ne stavljati tajne u repo; ne obećavati nemoguće. 