# carpik.eu

Veebilehe kood. Vercel (projekt `carpik`) avaldab selle kausta automaatselt:

- muudatus `main` harus, mis puudutab `web/` kausta → uus versioon carpik.eu-le;
- muu haru → eelvaate link, carpik.eu ei muutu;
- muudatus ainult väljaspool `web/` kausta → Vercel ei ehita midagi.

`api/demo.js` vajab Verceli keskkonnamuutujat `GH_DISPATCH_TOKEN` (on Vercelis, mitte siin).
Repo on avalik: ära pane siia salasõnu ega klientide e-posti aadresse.
