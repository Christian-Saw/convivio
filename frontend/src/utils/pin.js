// Hygiène du code de porte — miroir client de `backend/pin_porte.py`.
//
// Le serveur reste la seule autorité : il refuse un code trivial en 400,
// quoi qu'en dise le navigateur. Cette copie n'existe que pour éviter à
// l'organisateur un aller-retour réseau pour apprendre que « 1234 » ne va
// pas — le message arrive pendant qu'il tape.
//
// Toute évolution de la liste doit être faite des DEUX côtés.

const INTERDITS = new Set([
  "0000", "1111", "2222", "3333", "4444", "5555", "6666", "7777", "8888",
  "9999", "1234", "4321", "0123", "3210", "1212", "2121", "1122",
  "0001", "1000", "1230", "2580",
]);

export function pinFaible(pin) {
  const p = String(pin ?? "").trim();
  if (p.length < 4 || !/^\d+$/.test(p)) return true;
  if (INTERDITS.has(p)) return true;
  // Tous les chiffres identiques.
  if (new Set(p).size === 1) return true;
  // Suite strictement croissante ou décroissante.
  const ecarts = new Set();
  for (let i = 0; i < p.length - 1; i += 1) ecarts.add(Number(p[i + 1]) - Number(p[i]));
  if (ecarts.size === 1 && (ecarts.has(1) || ecarts.has(-1))) return true;
  return false;
}
