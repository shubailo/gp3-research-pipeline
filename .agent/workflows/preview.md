---
description: Helyi HTML-riport előnézetének indítása, állapotellenőrzése, leállítása és újraindítása.
---

# /preview — helyi előnézet

A `/preview` vagy `/preview status` az előzőleg indított példány állapotát mutatja. A `start`, `check`, `stop` és `restart` műveletek ugyanarra a példányra vonatkoznak.

## Indítás

1. Válaszd ki az előnézethez tartozó HTML-fájlt és a hozzá szükséges erőforrásokat. A `<preview-dir>` ezek külön exportkönyvtára. A teljes tároló és a kutatási projekt gyökere érzékeny állományokat is tartalmazhat. Ellenőrizd a könyvtár és a belépőfájl létezését. Ha az adott alkalmazás saját fejlesztői szervert igényel, a projektjében megadott indítási parancsot és címet használd.
2. A tároló gyökeréből indíts. Statikus exportnál válassz helyi portot (0 esetén a rendszer keres szabad portot), és a következő parancsot futtasd külön, vezérelhető terminálmunkamenetben. Helyettesítsd a két jelölést.

   ```bash
   python .agent/scripts/preview_export.py serve --port <port> --directory "<preview-dir>"
   ```

3. Jegyezd meg a futtató **munkamenet- vagy folyamatfogantyúját**, a könyvtárat, a tényleges portot és a belépőfájl URL-kódolt útvonalát. A foglalt portot a szerver indulási hibával jelzi. Ilyenkor hagyd futni a port tulajdonosát, és próbálj másik szabad portot.

## Állapot és elérhetőség

A `status` először a megőrzött folyamatfogantyút ellenőrzi. Élő folyamatnál a `check` a konkrét fájlt kéri le. A `<url-path>` perjellel kezdődik, például `/index.html`. A Python-próba a statikus szerverhez tartozik.

```bash
python .agent/scripts/preview_export.py check --port <port> --path "<url-path>"
```

Csak élő saját példány és 200-as fájlválasz esetén közölj kész URL-t. A 404 a fájlútvonal hibája. Kapcsolódási hibánál ellenőrizd a folyamat kimenetét. Elveszett fogantyúnál a cím elérhetősége és a folyamat tulajdonosa külön jelentendő.

## Leállítás és újraindítás

A `stop` a megőrzött saját terminálban küld Ctrl+C jelet, vagy a saját gyermekfolyamat fogantyúját állítja le. Várd meg a folyamat kilépését. Az ismételt leállítás a már leállt állapotot adja vissza. A `restart` ezután ugyanazzal a könyvtárral és kért porttal indít, majd megismétli a fájlellenőrzést. Ismeretlen folyamatot a portszám alapján ne állíts le.
