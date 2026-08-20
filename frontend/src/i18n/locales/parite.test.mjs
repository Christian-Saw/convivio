// QA-02 : test de non-régression i18n — chaque langue doit exposer
// exactement les mêmes clés que le français (langue de référence).
// S'exécute sans dépendance : `npm test` (node --test).
import { test } from "node:test";
import assert from "node:assert/strict";

const LANGS = ["fr", "en", "es", "pt", "ar", "zh"];

test("toutes les langues ont les mêmes clés que fr", async () => {
  const dicos = {};
  for (const l of LANGS) {
    const m = await import(`./${l}.js`);
    dicos[l] = (m.default && m.default[l]) || m[l] || m.default || m;
  }
  const ref = Object.keys(dicos.fr).sort();
  assert.ok(ref.length > 0, "le dictionnaire fr est vide ?");
  for (const l of LANGS.slice(1)) {
    const k = new Set(Object.keys(dicos[l]));
    const manquantes = ref.filter((x) => !k.has(x));
    const enTrop = Object.keys(dicos[l]).filter((x) => !ref.includes(x));
    assert.deepEqual(manquantes, [], `${l}.js : clés manquantes`);
    assert.deepEqual(enTrop, [], `${l}.js : clés absentes de fr.js`);
  }
});

test("les interpolations {x} de fr existent dans chaque traduction", async () => {
  const dicos = {};
  for (const l of LANGS) {
    const m = await import(`./${l}.js`);
    dicos[l] = (m.default && m.default[l]) || m[l] || m.default || m;
  }
  const params = (s) => (String(s).match(/\{[a-z]+\}/g) || []).sort();
  for (const [cle, val] of Object.entries(dicos.fr)) {
    for (const l of LANGS.slice(1)) {
      assert.deepEqual(params(dicos[l][cle]), params(val),
        `${l}.js « ${cle} » : paramètres {…} différents de fr.js`);
    }
  }
});
