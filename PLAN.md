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
