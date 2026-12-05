# Autoscraper

Iga öö kogub see Apify kaudu kasutatud autode kuulutused EL-i portaalidest, võrdleb neid auto24.ee hindadega ja teeb hommikuks valmis ostunimekirja. Iga auto juures on kogu kulu (transport, registreerimistasu, aastamaks, käibemaks, ettevalmistus) ja realistlik kasum.

Kõik on valmis. Puudu on ainult Apify token.

## Käivitamine (umbes 10 minutit)

1. Loo GitHubis privaatne repo ja lae see kaust sinna üles.
2. Tee Apify konto (https://console.apify.com). Plaan: alustuseks Starter (19 $/kuu), päris kasutuses Scale (199 $/kuu). Vaata "Kulud" allpool.
3. Kopeeri Apify token: Apify Console → Settings → API & Integrations → Personal API token.
4. Lisa token GitHubi: repo → Settings → Secrets and variables → Actions → New repository secret. Nimi `APIFY_TOKEN`, väärtus on token.
5. Lülita sisse veebileht: repo → Settings → Pages → Source: **GitHub Actions**.
6. Esimene käivitus: repo → Actions → daily-buy-list → Run workflow, märgi **force** (siis tuleb ka auto24 kohe ära).

Edaspidi käivitub see ise iga öö kell 02:15 UTC (Tallinnas 04:15 talvel, 05:15 suvel). Ostunimekiri on Pages aadressil, mille GitHub näitab Settings → Pages all.

### Enne päris kasutust: kontrolli aktorite väljanimesid

Kolme aktori (AutoScout24, Bilbasen, Nettiauto) väljundi väljanimed pole dokumentatsioonist kinnitatud. Käivita kord oma arvutis:

```bash
pip install -r requirements.txt
export APIFY_TOKEN=...      # ära pane tokenit faili ega gitti
python -m autoscraper probe
```

See võtab igast allikast 5 kuulutust (maksab sente), näitab väljanimed ja normaliseeritud tulemuse. Kui mõni väli on tühi, lisa õige nimi faili `autoscraper/normalize.py` (sõnastik `COMMON` või `SOURCE_FIELDS`). Toorandmed jäävad kausta `data/probe/`.

## Kuidas see töötab

```
Apify aktorid ──► normaliseerimine ──► SQLite andmebaas ──► võrdlus auto24-ga ──► kulud ja kasum ──► site/report.js ──► veebileht
```

| Allikas | Riik | Apify aktor | Kui tihti | Kinnitatud |
|---|---|---|---|---|
| mobile.de | DE | `blackfalcondata/mobile-de-scraper` | iga öö, ainult uued/muutunud | jah |
| AutoScout24 | AT, BE, NL, LU, FR, IT | `blackfalcondata/autoscout24-scraper` | iga öö, ainult uued/muutunud | osaliselt |
| Blocket | SE | `memo23/blocket-scraper` | iga öö, ainult uued | jah |
| Bilbasen | DK | `blackfalcondata/bilbasen-scraper` | iga öö, ainult uued/muutunud | osaliselt |
| Nettiauto | FI | `memo23/nettiauto-scraper` | iga öö, ainult uued | ei |
| auto24.ee | EE (koduturg) | `studio-amba/auto24-ee-scraper` | esmaspäeviti, kõik kuulutused, iga mark eraldi | jah |

**Võrdlus.** Iga välismaa auto jaoks otsitakse auto24-st sama mark, mudel, kütus ja käigukast, aasta ±1 ja läbisõit ±30%. Hinnad viiakse aasta ja läbisõidu vahe järgi samale tasemele, võetakse mediaan ja lahutatakse 4% (küsitud hind → tegelik müügihind). Vähem kui 3 sarnast autot = autot nimekirja ei panda. Kindlus: 10+ sarnast = kõrge, 5+ = keskmine, muidu madal.

**Kulud.** Ostuhind + transport + registreerimistasu + aastamaks laoaja eest + ettevalmistus + riskipuhver = omahind. Kasum = müügihind − käibemaks − omahind.

**Käibemaks** (eeldus: oled Eesti käibemaksukohustuslane):
- Kui kuulutuses on käibemaks maha arvatav (nt saksa "MwSt. ausweisbar"), ostad neto hinnaga ja maksad müügilt 24% käibemaksu.
- Muidu kehtib kasuminormi erikord: käibemaks ainult juurdehindluselt (24/124 vahest).

**Eesti maksud** (`autoscraper/estonia_tax.py`): registreerimistasu liiklusseaduse § 190²² ja § 190²⁴ järgi, aastamaks mootorsõidukimaksu seaduse § 12 ja § 14 järgi. Testitud näite peal (VW Touareg, CO₂ 219 g/km, täismass 2850 kg → 5215 €). Kui kuulutuses pole CO₂ ega massi, võetakse need sama mudeli teistest kuulutustest või seaduse referentsvalemist ja auto juurde kirjutatakse "Maks on hinnang". Määrad kehtivad 2027. aasta lõpuni; 2028. aastal tuleb neid uuendada.

## Seaded

Kõik numbrid on failis `config/settings.yaml`. Read märgisega **OLETUS** on minu hinnangud, muuda need oma numbrite järgi:

- transpordihinnad riikide kaupa (küsi vedajatelt päris hinnad);
- ettevalmistuse kulu (350 €), riskipuhver (2%), keskmine laoaeg (30 päeva);
- aasta ja läbisõidu mõju hinnale (7% aasta kohta, 1,2% 10 000 km kohta);
- küsitud ja tegeliku müügihinna vahe (4%);
- hinnavahemik (5000–60 000 €), max vanus (10 a), max läbisõit (200 000 km);
- minimaalne kasum nimekirja pääsemiseks (800 €) ja marginaal (4%).

Allikad ja aktorite sisendid on failis `config/sources.yaml`. Allika väljalülitamiseks pane `enabled: false`.

## Kulud (hinnang, kontrolli Apify arvelt)

**Praegu on sees "algus" seadistus** (03.12.2026), eelarve 15 $ kuus:
- ainult mobile.de, 5 marki (Audi, BMW, Skoda, Toyota, VW), kuni 1000 kuulutust, 2 korda nädalas (E ja N): ~0,6 $ korra kohta, ~5 $ kuus;
- auto24 sama 5 marki, kuni 300 kuulutust margi kohta, üle nädala: ~3 $ korra kohta, ~6–7 $ kuus + proxy;
- kokku hinnanguliselt ~12–14 $ kuus. Kood ei alusta käivitust, mis võiks ületada `budget.monthly_usd` (15 $).
Kasvatamiseks vaata `config/sources.yaml` algust (märksõna ALGUS).

Aktorite hinnad 02.12.2026 Apify lehtedelt: mobile.de 0,59 $/1000, AutoScout24 0,49 $/1000, Blocket kuni 0,80 $/1000, Bilbasen 2,00 $/1000, Nettiauto 1,10 $/1000 kuulutust. auto24: 0,02 $ käivituse kohta + 2,00 $/1000 kuulutust + residential proxy (umbes 8 $/GB).

- Igaöised allikad töötavad "ainult uued ja muutunud" režiimis, seega maksad peamiselt esimese täislaadimise eest, edaspidi väikese osa eest.
- **auto24 on suurim kuluallikas**, sest seal pole "ainult uued" režiimi ja iganädalane täisvärskendus maksab iga kuulutuse eest. Kui auto24-s on filtri sees näiteks 25 000 autot (minu oletus, pole kontrollitud), on see umbes 50 $ nädalas ehk ~215 $ kuus pluss proxy. Odavamaks: kärbi `per_make` nimekirja või käivita üle nädala.
- Iga käivituse tegelik kulu on logis ja andmebaasi tabelis `runs` (`usd`).

## Kasulikud käsud

```bash
python -m autoscraper run                         # kõik, mis täna on ajakavas
python -m autoscraper run --only blocket          # üks allikas
python -m autoscraper run --force                 # ka auto24, kuigi pole esmaspäev
python -m autoscraper report                      # ainult nimekiri olemasolevast andmebaasist
python -m autoscraper run --fixtures tests/fixtures --db /tmp/test.db   # proov ilma Apifyta
python -m pytest -q                               # testid
```

Armatuurlaud on `site/index.html` (Carpiki prototüüp, mis loeb `site/report.js`). Kui prototüüp muutub, tee leht uuesti: `python tools_patch_site.py carpik.html site/index.html`. Kui `report.js` puudub, näitab leht näidisandmeid.

## Teadaolevad piirangud

- **Veebileht on avalik.** GitHub Pages on avalik ka privaatsest repost (privaatse repo Pages vajab GitHub Pro või Team plaani). Kui nimekiri peab olema salajane, pane `site/` kaust parooliga kaitstud hostingusse (nt Cloudflare Pages + Access) või ära kasuta Pages'i ja vaata nimekirja Actions artefaktist.
- **auto24 kasutustingimused** (punkt 3.6) keelavad automaatsed päringud ilma AllePali kirjaliku loata. See on teadlik äririsk.
- **Mudelite kokkusobitamine** kasutab mudeli esimest sõna (BMW ja Mercedese seeriad ühtlustatud). Mõni paar läheb valesti (nt "Grand C-Max" ja "C-Max"). Vaata esimesi nimekirju kriitiliselt.
- **Müügiaeg** ("Müügiaeg umbes N p") tuleb auto24 kuulutuste eemaldamise ajast. Esimestel nädalatel pole andmeid ja näidatakse seadetes olevat laoaega (30 p).
- Andmebaas elab GitHub Actions cache'is (kustub 7 päeva kasutamatuse järel). Kui see kaob, ehitab esmaspäevane auto24 värskendus koduturu uuesti üles; ajalugu (hinnalangused, müügiajad) läheb kaotsi. Varukoopia on Actions artefaktina 14 päeva.

## TikToki igapäevane video

`python -m autoscraper tiktok` võtab tänasest ostunimekirjast (`site/report.json`) kuni 8 autot (`tiktok.count`) ja teeb igast
32-sekundilise 9:16 video (1080x1920 MP4), kaanepildi ja postituse teksti kausta `tiktok/<kuupäev>/`.
Video stseenid: auto päris foto üle kogu ekraani (esimene kaader ja kaanepilt), Carpiku sõnum ("Iga hommik ostunimekiri EL-i autodest, mille kasum Eestis on juba välja arvutatud"), tänane auto ja
marsruut, 1. ostuhind, 2. kõik kulud (transport, registreerimistasu, automaks, ettevalmistus, käibemaks),
3. müügihind auto24 võrdluste põhjal, 4. puhaskasum, kutse (alates 99 € kuus, link profiilis).

- Töövoog `tiktok-daily` teeb iga päev kell 7:00 kuni 8 videot viimasest ostunimekirjast (Apify kulu 0) ja paneb selle harusse `tiktok-videod` (viimased 7 päeva). Sama autot ei näidata kaks korda (`kasutatud.txt`).
- **Postitamine on automaatne** (Jörgeni otsus 04.12.2026). Zernio ajastab videod avalikult kellaaegadele `tiktok.post_times` (Tallinna aeg, 8:00–22:00 iga 2 h). Zernio limiit on 15 videot konto kohta 24 h jooksul.
- Kasumi juures on märge "Hinnang kuulutuse hinna ja Carpiku arvutuse põhjal". Avariilisi autosid videosse ei valita.
- Käsitsi valik: `python -m autoscraper tiktok --ids <id1>,<id2> [--report tee/report.json]`.
- `settings.yaml` → `tiktok.hold_back_top_n`: mitu parimat autot videotest välja jätta, et maksvatel
  klientidel jääks eelis. Praegu 0 (kliente veel pole).
- Foto: vaikimisi päris kuulutuse foto (`tiktok.listing_photos: true`). See laaditakse öise jooksu ajal alla
  ainult videosse, repos seda ei hoita. Foto kuulub müüjale: enne reklaamina kasutamist kaalu õigusi.
  Kui kuulutusel fotot pole või see ei tule alla, jäetakse auto vahele ja võetakse järgmine. Ilma päris fotota videot ei tehta.
- Kohalikult: `pip install playwright && python -m playwright install chromium`, vaja ka `ffmpeg`.

## Maksed (Stripe)

- Toode „Carpik – igahommikune ostunimekiri“, 99 € kuus. Maksmise link: https://buy.stripe.com/4gM8wO0Lh7cdfZ27Q63Ru00
  (pärast makset suunab aadressile https://carpik.eu/?tellitud=1).
- Link on demo e-kirja lõpus („Tahad sellist nimekirja igal hommikul?“) ja carpik.eu hinnaplokis.
- Igahommikune kiri läheb ainult aktiivse Stripe'i tellimusega klientidele (+ secret `EMAIL_TO`, nt Jörgeni koopia).
  Aadressid loetakse igal hommikul Stripe'ist; repos neid ei hoita.
- Secret `STRIPE_API_KEY`: piiratud live-võti. Vajab õigusi Products, Prices, Payment Links (write) ning
  Subscriptions ja Customers (read).
- `stripe-setup` workflow (käsitsi käivitatav) leiab või loob toote, hinna ja lingi ning näitab aktiivsete tellijate arvu.

## Veebileht carpik.eu (`web/`)

Veebilehe kood. Vercel (projekt `carpik`) avaldab selle kausta automaatselt:

- muudatus `main` harus, mis puudutab `web/` kausta → uus versioon carpik.eu-le;
- muu haru → eelvaate link, carpik.eu ei muutu;
- muudatus ainult väljaspool `web/` kausta → Vercel ei ehita midagi.

`api/demo.js` vajab Verceli keskkonnamuutujat `GH_DISPATCH_TOKEN` (on Vercelis, mitte siin).
Repo on avalik: ära pane siia salasõnu ega klientide e-posti aadresse.
