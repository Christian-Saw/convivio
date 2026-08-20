import { Typography } from "@mui/material";
import CadreLegal from "../components/CadreLegal";
import { useT } from "../i18n";

// Pages légales : rédigées en français et en anglais uniquement (usage Québec/Canada).
// La version française fait foi ; les autres langues d'interface affichent l'anglais.
export default function Conditions() {
  const { langue } = useT();
  if (langue === "fr") {
    return (
      <CadreLegal titre="Conditions générales d'utilisation et de vente" maj="8 juin 2026">
        <Typography variant="h6">1. Objet</Typography>
        <Typography paragraph>
          Les présentes conditions régissent l'utilisation de Convivio, plateforme de gestion
          d'invitations et de contrôle d'accès aux événements, accessible à l'adresse
          conviviotech.com, exploitée par Christian Sawadogo, entreprise individuelle établie au
          Québec (Canada).
        </Typography>

        <Typography variant="h6">2. Compte</Typography>
        <Typography paragraph>
          L'utilisateur est responsable de l'exactitude des informations fournies et de la
          confidentialité de ses identifiants. Il s'engage à un usage licite du service et à
          disposer du consentement nécessaire pour traiter les données de ses invités. Le service
          est réservé aux personnes majeures.
        </Typography>

        <Typography variant="h6">3. Offres et tarifs</Typography>
        <Typography paragraph>
          Le service propose un plan gratuit (jusqu'à 25 invités, toutes fonctionnalités incluses,
          sans filigrane) et des formules payantes par événement : Essentiel (39 $ CAD, jusqu'à 150
          invités) et Prestige (99 $ CAD, invités illimités). Les paiements sont opérés par carte
          bancaire via Stripe (Visa, Mastercard, American Express, ainsi qu'Apple Pay et Google Pay).
          Les prix sont libellés en dollars canadiens (CAD) ; selon votre pays, le montant peut vous
          être présenté dans votre devise locale au moment du paiement. Taxes applicables selon votre
          juridiction. Les tarifs peuvent évoluer ; le prix applicable est celui affiché au moment de l'achat.
        </Typography>

        <Typography variant="h6">4. Paiement et accès</Typography>
        <Typography paragraph>
          Le paiement d'une formule augmente le quota d'invités de l'événement concerné et débloque
          les fonctionnalités associées. La validation du paiement est confirmée par le prestataire
          de paiement. Sauf disposition légale impérative, les sommes versées pour un service rendu
          (génération et diffusion des invitations, accès aux fonctionnalités) ne sont pas
          remboursables.
        </Typography>

        <Typography variant="h6">5. Propriété intellectuelle</Typography>
        <Typography paragraph>
          Le service, sa marque « Convivio » et son code demeurent la propriété de l'éditeur. Les
          contenus que vous importez (photos, visuels, textes, listes) restent votre propriété ;
          vous nous accordez une licence limitée, strictement nécessaire à leur hébergement et à
          leur affichage dans le cadre du service. Vous garantissez détenir les droits sur les
          visuels que vous importez.
        </Typography>

        <Typography variant="h6">6. Disponibilité et responsabilité</Typography>
        <Typography paragraph>
          Le service est fourni « en l'état ». Nous mettons tout en œuvre pour assurer sa
          disponibilité et la fiabilité du contrôle d'accès, sans toutefois garantir une absence
          totale d'interruption. Notre responsabilité ne saurait être engagée pour les dommages
          indirects liés à l'usage du service ; en tout état de cause, elle est limitée au montant
          payé pour l'événement concerné.
        </Typography>

        <Typography variant="h6">7. Résiliation</Typography>
        <Typography paragraph>
          Vous pouvez cesser d'utiliser le service et supprimer votre compte à tout moment depuis
          l'application. Nous pouvons suspendre ou clôturer un compte en cas d'usage abusif,
          frauduleux ou illicite.
        </Typography>

        <Typography variant="h6">8. Droit applicable</Typography>
        <Typography paragraph>
          Les présentes conditions sont régies par le droit applicable au Québec (Canada). Tout
          litige relève de la compétence des tribunaux du district judiciaire compétent au Québec.
        </Typography>

        <Typography variant="h6">9. Contact</Typography>
        <Typography paragraph>
          Pour toute question relative aux présentes conditions : contact@conviviotech.com.
        </Typography>
      </CadreLegal>
    );
  }

  return (
    <CadreLegal titre="Terms of Use and Sale" maj="June 8, 2026">
      <Typography variant="caption" color="text.secondary" sx={{ display: "block", mb: 2, fontStyle: "italic" }}>
        This is an English translation provided for convenience. The French version prevails.
      </Typography>

      <Typography variant="h6">1. Purpose</Typography>
      <Typography paragraph>
        These terms govern the use of Convivio, a platform for managing invitations and event
        access control, available at conviviotech.com, operated by Christian Sawadogo, a sole
        proprietorship established in Québec (Canada).
      </Typography>

      <Typography variant="h6">2. Account</Typography>
      <Typography paragraph>
        The user is responsible for the accuracy of the information provided and for the
        confidentiality of their credentials. The user agrees to lawful use of the service and to
        having the consent required to process their guests' data. The service is reserved for
        adults.
      </Typography>

      <Typography variant="h6">3. Plans and pricing</Typography>
      <Typography paragraph>
        The service offers a free plan (up to 25 guests, all features included, no watermark) and
        paid plans per event: Essential (CAD 39, up to 150 guests) and Prestige (CAD 99, unlimited
        guests). Payments are processed by card via Stripe (Visa, Mastercard, American Express, as
        well as Apple Pay and Google Pay). Prices are stated in Canadian dollars (CAD); depending on
        your country, the amount may be shown in your local currency at checkout. Taxes apply
        according to your jurisdiction. Prices may change; the applicable price is the one displayed
        at the time of purchase.
      </Typography>

      <Typography variant="h6">4. Payment and access</Typography>
      <Typography paragraph>
        Paying for a plan increases the guest quota of the relevant event and unlocks the associated
        features. Payment validation is confirmed by the payment provider. Except where mandatory
        law provides otherwise, amounts paid for a service rendered (generation and distribution of
        invitations, access to features) are non-refundable.
      </Typography>

      <Typography variant="h6">5. Intellectual property</Typography>
      <Typography paragraph>
        The service, its "Convivio" trademark and its code remain the property of the publisher. The
        content you upload (photos, visuals, texts, lists) remains your property; you grant us a
        limited license, strictly necessary to host and display it within the service. You warrant
        that you hold the rights to the visuals you upload.
      </Typography>

      <Typography variant="h6">6. Availability and liability</Typography>
      <Typography paragraph>
        The service is provided "as is". We make every effort to ensure its availability and the
        reliability of access control, without however guaranteeing the complete absence of
        interruption. We cannot be held liable for indirect damages related to the use of the
        service; in any event, our liability is limited to the amount paid for the relevant event.
      </Typography>

      <Typography variant="h6">7. Termination</Typography>
      <Typography paragraph>
        You may stop using the service and delete your account at any time from the application. We
        may suspend or close an account in the event of abusive, fraudulent or unlawful use.
      </Typography>

      <Typography variant="h6">8. Governing law</Typography>
      <Typography paragraph>
        These terms are governed by the law applicable in Québec (Canada). Any dispute falls under
        the jurisdiction of the competent courts of the relevant judicial district in Québec.
      </Typography>

      <Typography variant="h6">9. Contact</Typography>
      <Typography paragraph>
        For any question regarding these terms: contact@conviviotech.com.
      </Typography>
    </CadreLegal>
  );
}
