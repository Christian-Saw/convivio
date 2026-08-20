import { useRef, useState } from "react";
import { Button } from "@mui/material";
import UploadFileIcon from "@mui/icons-material/UploadFile";
import { importerApercu } from "../api/client";
import { useT } from "../i18n";
import ApercuImport from "./ApercuImport";

// Import d'une liste depuis un FICHIER (Excel / CSV / PDF), en deux temps :
// aperçu puis confirmation. L'écran d'aperçu est partagé avec le carnet de
// reprise (ReprendreInvites) — voir ApercuImport.
export default function ImportInvites({ id, onChange }) {
  const { t } = useT();
  const inputRef = useRef(null);
  const [ouvert, setOuvert] = useState(false);
  const [apercu, setApercu] = useState(null);
  const [err, setErr] = useState("");
  const [charge, setCharge] = useState(false);

  const choisir = () => inputRef.current?.click();

  const onFichier = async (e) => {
    const file = e.target.files?.[0];
    e.target.value = "";
    if (!file) return;
    setErr(""); setApercu(null); setCharge(true); setOuvert(true);
    try {
      setApercu(await importerApercu(id, file));
    } catch (x) { setErr(x.message); }
    finally { setCharge(false); }
  };

  return (
    <>
      <Button variant="outlined" startIcon={<UploadFileIcon />} onClick={choisir}>
        {t("imp.button")}
      </Button>
      <input ref={inputRef} type="file" accept=".xlsx,.csv,.pdf" hidden onChange={onFichier} />

      <ApercuImport
        ouvert={ouvert} onFermer={() => setOuvert(false)}
        apercu={apercu} err={err} charge={charge}
        id={id} onChange={onChange}
      />
    </>
  );
}
