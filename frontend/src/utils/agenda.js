// Génère et télécharge un fichier .ics (compatible Google/Apple/Outlook Agenda).
// date : "YYYY-MM-DD" ; heure : "HH:mm" (optionnelle → événement sur la journée).

function pad(n) { return String(n).padStart(2, "0"); }

function formatLocal(date, heure) {
  const [a, m, j] = date.split("-").map(Number);
  if (heure) {
    const [h, min] = heure.split(":").map(Number);
    return `${a}${pad(m)}${pad(j)}T${pad(h)}${pad(min)}00`;
  }
  return `${a}${pad(m)}${pad(j)}`; // toute la journée
}

function echapper(t) {
  return String(t || "").replace(/[\\,;]/g, (c) => "\\" + c).replace(/\n/g, "\\n");
}

export function ajouterAuCalendrier({ titre, date, heure, lieu, description }) {
  if (!date) return;
  const debut = formatLocal(date, heure);
  // Fin : +3 h si heure connue, sinon journée entière.
  let finLigne;
  if (heure) {
    const [h, min] = heure.split(":").map(Number);
    const finH = (h + 3) % 24;
    finLigne = `DTEND:${debut.slice(0, 9)}${pad(finH)}${pad(min)}00`;
  } else {
    finLigne = `DTEND;VALUE=DATE:${debut}`;
  }
  const debutLigne = heure ? `DTSTART:${debut}` : `DTSTART;VALUE=DATE:${debut}`;
  const stamp = new Date().toISOString().replace(/[-:]/g, "").split(".")[0] + "Z";

  const ics = [
    "BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Convivio//FR", "CALSCALE:GREGORIAN",
    "BEGIN:VEVENT",
    `UID:${Date.now()}@convivio`,
    `DTSTAMP:${stamp}`,
    debutLigne, finLigne,
    `SUMMARY:${echapper(titre)}`,
    lieu ? `LOCATION:${echapper(lieu)}` : "",
    description ? `DESCRIPTION:${echapper(description)}` : "",
    "END:VEVENT", "END:VCALENDAR",
  ].filter(Boolean).join("\r\n");

  const blob = new Blob([ics], { type: "text/calendar;charset=utf-8" });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = `${(titre || "evenement").replace(/[^\w-]+/g, "_")}.ics`;
  document.body.appendChild(a); a.click(); a.remove();
  URL.revokeObjectURL(url);
}

// Partage natif (Web Share API) avec repli copie du lien.
export async function partager({ titre, texte, url }) {
  try {
    if (navigator.share) { await navigator.share({ title: titre, text: texte, url }); return "partage"; }
    await navigator.clipboard.writeText(url);
    return "copie";
  } catch { return "annule"; }
}
