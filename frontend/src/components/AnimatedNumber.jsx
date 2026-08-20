import { useEffect, useState } from "react";

// Compteur animé (count-up) avec courbe d'accélération douce.
export default function AnimatedNumber({ value = 0, duration = 900, suffix = "" }) {
  const [n, setN] = useState(0);
  useEffect(() => {
    const cible = Number(value) || 0;
    let debut, raf;
    const tick = (t) => {
      if (!debut) debut = t;
      const p = Math.min((t - debut) / duration, 1);
      const eased = 1 - Math.pow(1 - p, 3);
      setN(Math.round(cible * eased));
      if (p < 1) raf = requestAnimationFrame(tick);
    };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, [value, duration]);
  return <>{n}{suffix}</>;
}
