# Conception de la divulgation sélective pour les attestations PublicSchema

## Vue d'ensemble

Les attestations PublicSchema sont conçues pour être utilisées avec SD-JWT VC, un format d'attestations vérifiables à divulgation sélective, permettant aux détenteurs de ne révéler que les affirmations nécessaires à une interaction spécifique.

## Approche de classification des données

Le caractère identifiant ou révélateur des données dépend de l'enregistrement, de ses liens et de son usage. Un statut, une date, un émetteur ou une référence de programme peut révéler des circonstances sensibles même si les noms sont masqués. Une agrégation ne garantit pas l'anonymat.

Les schémas JSON publiés définissent les affirmations visibles autorisées. Ils ne fixent pas de politique universelle de divulgation et ne déterminent pas la licéité de la collecte, du traitement ou de l'accès. Les politiques de l'émetteur et du vérificateur doivent préciser finalité, données minimales, fraîcheur, conservation et éventuelle liaison au détenteur. Un choix dans un portefeuille n'établit ni consentement ni autre base légale.

Les annotations `sensitivity` sont des indications de conception, pas des contrôles d'autorisation. Voir [Conception du schéma : annotations de sensibilité](/docs/schema-design/#9-sensitivity-annotations).

## Valeurs de vocabulaire dans les attestations

Toutes les valeurs de vocabulaire ne conviennent pas à toutes les attestations.

**Des faits bornés dans le temps.** L'éligibilité, l'inscription et le paiement peuvent changer. Émetteurs et vérificateurs doivent convenir de la date d'effet, de la fraîcheur, de l'expiration et des contrôles de statut. Une signature ne rend pas un ancien état actuel.

**Figer les définitions provisoires.** Ces profils d'affirmations sont provisoires. Figez les versions du schéma et des vocabulaires, examinez leur sens et testez l'échange. Un degré de maturité candidat ou normatif ne constitue pas à lui seul une approbation institutionnelle pour la production.

**Le type d'identifiant seul est insuffisant.** `identifier_type: national_id_number` ne prouve ni attribution, ni émetteur, ni validité. Préservez le schéma et, si nécessaire, les faits d'attribution qualifiés. Un identifiant non qualifié ne garantit pas l'identité.

## Structure des attestations pour SD-JWT VC

Seuls `IdentityCredential`, `EnrollmentCredential` et `PaymentCredential` disposent de schémas provisoires publiés, sélectionnés explicitement dans `schema/credentials.yaml`. Une attestation n'exporte pas une Person ou un dossier complet. Les champs visibles hors du profil sont rejetés.

Chaque schéma exige `vct`, `iss`, `iat` et `credentialSubject`. L'identifiant de l'émetteur doit avoir la syntaxe d'un URI absolu. Le vérificateur détermine qui le contrôle et s'il fait confiance à l'émetteur. Le champ facultatif `type` doit correspondre au sujet ou à l'enregistrement imbriqué.

À la racine, le schéma accepte `aud` sous forme de chaîne ou de tableau de chaînes, `jti`, `vct#integrity` et une référence à une liste de statut dans `status.status_list`. La référence contient un `idx` positif ou nul et un `uri` absolu. Un tableau `_sd` peut être vide, qu'il figure à la racine, dans le sujet ou dans un enregistrement imbriqué. Ses entrées sont des chaînes non vides. Appliquez les listes de champs autorisés aux affirmations visibles après le traitement des divulgations par le vérificateur. [Affirmations JWT](https://www.rfc-editor.org/rfc/rfc7519.html#section-4.1), [empreintes de divulgation SD-JWT](https://www.rfc-editor.org/rfc/rfc9901.html#section-4.2.4.1), [affirmations SD-JWT VC](https://datatracker.ietf.org/doc/html/draft-ietf-oauth-sd-jwt-vc-28#section-2.2.2.3), [référence à une liste de statut](https://datatracker.ietf.org/doc/html/draft-ietf-oauth-status-list-21#section-6.2).

Les champs visibles obligatoires ci-dessous sont des contraintes de schéma, pas une politique complète de confidentialité. Les affirmations facultatives peuvent être omises ou divulguées selon une politique convenue. Leur caractère facultatif ne garantit pas l'interopérabilité de tout mode de masquage.

Les profils actuels 0.4.0 sont des contrats d'affirmations JSON. Leur `vct` est `https://publicschema.org/schemas/credentials/0.4.0/<Type>` et le schéma correspondant est `<vct>.schema.json`. Le [manifeste](/manifest.json) publie les champs `vct`, `schema` et les entrées `legacy`. Choisissez le contrat par la valeur exacte du `vct` reçu. Les anciens identifiants non versionnés et leurs URL `.schema.json` restent disponibles pour interpréter les attestations 0.3.0 antérieures, pas pour de nouvelles émissions.

Les contrats actuels incluent les schémas d'enregistrements PublicSchema dont ils dépendent. Les paquets historiques conservent leurs propres dépendances PublicSchema. Les éventuelles références externes restent inchangées et peuvent nécessiter une résolution séparée. Ne validez pas une ancienne attestation avec les schémas d'enregistrements actuels par simple substitution d'URL.

### IdentityCredential

Affirmations Person autorisées :

- `given_name`, `family_name`, `name`
- `date_of_birth`
- `identifiers`

Au moins une de ces clés doit être présente. Le schéma n'établit pas qu'elle suffit comme preuve d'identité. `gender`, `sex`, nationalité, état civil, éducation et téléphone sont hors de ce profil.

**Cas d'usage :** le détenteur peut divulguer une date de naissance pour un contrôle d'âge sans divulguer son nom. La date révèle toutefois plus qu'un résultat « plus de 18 ans ». Une affirmation de seuil d'âge dérivée exige son propre profil convenu et n'est pas fournie par ce schéma.

### EnrollmentCredential

Les affirmations Person autorisées sont `given_name`, `family_name` et `name`. L'objet imbriqué `enrollment` est obligatoire.

Affirmation d'inscription obligatoirement visible :

- `enrollment_status`

Affirmations d'inscription facultatives :

- `enrollment_date`
- `program_ref`
- `is_enrolled`

`start_date`, `beneficiary` et le champ Person `date_of_birth` sont hors de ce profil. Le schéma ne vérifie pas la concordance de `is_enrolled` avec le statut, ne décide pas de l'éligibilité et ne calcule pas la participation actuelle. L'échange doit définir l'indicateur et sa date de référence.

**Cas d'usage :** une clinique peut demander une preuve d'inscription active tandis que le détenteur masque la référence facultative au programme et son nom. L'émetteur, le type d'attestation ou d'autres métadonnées visibles peuvent néanmoins révéler le programme ou son contexte. L'accès anonyme au service n'est pas garanti.

### PaymentCredential

Les affirmations Person autorisées sont `given_name`, `family_name` et `name`. L'objet imbriqué `payment_event` est obligatoire.

Affirmations de paiement obligatoirement visibles :

- `payment_status`
- `payment_date`

Affirmations de paiement facultatives :

- `payment_amount`, `payment_currency`
- `delivery_channel`
- `identifiers`

`entitlement_ref`, `enrollment_ref` et `failure_reason` sont hors de ce profil. Une référence de transaction peut figurer comme valeur d'identifiant accompagnée de son schéma dans `identifiers`, pas comme affirmation non déclarée.

**Cas d'usage :** un détenteur peut présenter date, statut, montant et identifiant de transaction sans nom. Il s'agit de la déclaration de paiement de l'émetteur. Elle ne prouve pas à elle seule le crédit au bénéficiaire, le règlement ou sa finalité. Une explication de litige nécessite un échange convenu distinct au lieu d'ajouter `failure_reason` à ce profil.

### VoucherCredential

Illustration uniquement. Cette section propose une conception possible, pas un type ou un schéma d'attestation publié. Les champs obligatoires et divulgables nécessitent un profil convenu, une politique d'émetteur et des tests de vérificateur distincts.

Champs visibles illustratifs (non imposés par un schéma publié) :

- `type` (Voucher)
- `voucher_status`
- `serial_number`
- `expiry_date`

Candidats illustratifs à la divulgation :

- `entitlement_ref`
- `issued_to`
- `redeemable_by`
- `amount`, `currency`
- `voucher_format`
- `items` (chaque article de livraison peut être divulgué indépendamment)
- `issue_date`
- `redemption_date`, `redeemed_by`, `redemption_agent`

**Cas d'utilisation** : Remboursement de coupon chez un vendeur. Le détenteur présente l'attestation de coupon. Le vendeur doit confirmer que le coupon est valide (statut), l'identifier (numéro de série) et vérifier qu'il n'a pas expiré (date d'expiration). Le détenteur peut divulguer sélectivement la valeur nominale ou le panier de produits (items) tout en gardant son identité cachée. Les champs post-remboursement (redemption_date, redeemed_by) permettent l'audit sans nouvelle présentation des affirmations d'identité.

### EntitlementCredential

Illustration uniquement. Cette section propose une conception possible, pas un type ou un schéma d'attestation publié. Les champs obligatoires et divulgables nécessitent un profil convenu, une politique d'émetteur et des tests de vérificateur distincts.

Champs visibles illustratifs (non imposés par un schéma publié) :

- `type` (Entitlement)
- `entitlement_status`
- `coverage_period_start`, `coverage_period_end`

Candidats illustratifs à la divulgation :

- `enrollment_ref`
- `schedule_ref`
- `benefit_modality`
- `benefit_description`
- `amount`, `currency`
- `document_expiry_date`
- Affirmations d'identité de la Personne (via la chaîne d'inscription)

**Cas d'utilisation** : Preuve du droit à une prestation. Un bénéficiaire doit démontrer qu'il a droit à une prestation pour une période spécifique (par exemple, pour accéder à un service complémentaire). Le détenteur divulgue entitlement_status (approved) et la période de couverture, gardant les détails du programme et l'identité cachés. Un futur profil doit distinguer la couverture du droit de l'expiration de l'attestation, par exemple `exp` dans l'enveloppe, et choisir ses règles de renouvellement.

### ProfileCredential (SocioEconomicProfile, FunctioningProfile, ainsi que des sous-types humanitaires comme AnthropometricProfile)

Illustration uniquement. Cette section propose une conception possible, pas un type ou un schéma d'attestation publié. Les champs obligatoires et divulgables nécessitent un profil convenu, une politique d'émetteur et des tests de vérificateur distincts.

SocioEconomicProfile et FunctioningProfile restent des concepts natifs PublicSchema. AnthropometricProfile appartient à un schéma voisin gouverné séparément, pas au catalogue natif actuel. Le nom DisabilityIdentifierCredential dans l'exemple ci-dessous est lui aussi illustratif, pas un autre type d'attestation publié.

Un enregistrement Profile peut servir d'attestation selon deux modèles. Les adoptants choisissent selon le cas d'utilisation.

**Modèle A : le profil comme sujet.** Le sujet de l'attestation est le Profile lui-même. La Personne (via la référence `subject`) est une affirmation parmi celles du contexte administratif. Ce modèle convient lorsqu'un détenteur veut présenter la preuve d'une passation précise (un entretien WG-SS avec un enquêteur, un dépistage anthropométrique), avec les réponses à chaque item comme affirmations divulgables.

**Modèle B : le profil comme preuve.** Le sujet de l'attestation est la Personne. Le Profile est inclus comme preuve à l'appui d'une affirmation notée séparément sur la Personne (par exemple, « cette personne atteint le seuil 3 de l'identifiant de handicap du WG »), produite par un ScoringEvent qui référence le Profile dans `inputs`. Ce modèle convient lorsque le vérificateur n'a besoin que de la catégorie dérivée et peut traiter les réponses brutes comme restreintes.

Champs visibles illustratifs (non imposés par un schéma publié) :

- `type` (sous-type de Profile)
- `instrument_used` (identité et version de l'instrument)
- `observation_date`

Candidats illustratifs à la divulgation :

- `subject` (identité de la Personne)
- `performed_by`, `respondent`, `respondent_relationship`
- `administration_mode`
- Toutes les propriétés au niveau des items (chaque item WG/CFM, chaque mesure anthropométrique, chaque item socio-économique, divulgués indépendamment)
- Champs dérivés (z-scores, catégories de statut)

**Cas d'utilisation** : Un travailleur social demande une passation du WG-SS dans le cadre d'une décision de service tenant compte du handicap. Avec le modèle A, le détenteur divulgue l'instrument utilisé, la date et les réponses pertinentes (par exemple, uniquement les items sur la vue et l'audition) tout en gardant cachés les autres items de fonctionnement. Avec le modèle B, le détenteur présente une DisabilityIdentifierCredential dont le sujet est la Personne et dont `evidence` pointe vers un FunctioningProfile conservé par l'émetteur. Le vérificateur voit l'identifiant dérivé, pas les items.

Comme les sous-types de Profile portent des données potentiellement sensibles (santé, nutrition, pauvreté), chaque affirmation au niveau des items devrait être sélectivement divulgable par défaut. Les vérificateurs devraient demander l'ensemble minimal d'items nécessaires et ne pas supposer qu'une réponse positive à un item implique une classification sans le ScoringEvent correspondant.

## Structure de la charge utile SD-JWT VC

Cette esquisse EnrollmentCredential laisse visible le statut exigé par le schéma et masque uniquement des affirmations facultatives sélectionnées. Horodatages, empreintes et coordonnées de clé sont des exemples synthétiques. Ce n'est ni un JWT signé, ni un jeu de Disclosures valide, ni une présentation cryptographiquement vérifiable.

```json
{
  "iss": "did:web:registry.example.gov.sn",
  "sub": "did:web:registry.example.gov.sn:persons:4421",
  "iat": 1706745600,
  "nbf": 1706745600,
  "exp": 1738435200,
  "vct": "https://publicschema.org/schemas/credentials/0.4.0/EnrollmentCredential",
  "_sd_alg": "sha-256",
  "cnf": {
    "jwk": { "kty": "EC", "crv": "P-256", "x": "...", "y": "..." }
  },

  "credentialSubject": {
    "type": "Person",
    "_sd": [
      "...hash(given_name)...",
      "...hash(family_name)...",
      "...hash(name)..."
    ],
    "enrollment": {
      "type": "Enrollment",
      "enrollment_status": "active",
      "is_enrolled": true,
      "enrollment_date": "2025-01-15",
      "_sd": [
        "...hash(program_ref)..."
      ]
    }
  }
}
```

Les schémas publiés valident la structure JSON des affirmations visibles, pas un jeton signé ou une enveloppe W3C VCDM. Un `iss` syntaxiquement valide n'est pas un émetteur de confiance. `cnf` n'est vérifié qu'en tant qu'objet et sa présence ne prouve pas la possession d'une clé. Les chaînes `_sd_alg` et `_sd` ne prouvent pas la validité de l'algorithme, de l'empreinte ou de la divulgation.

Utilisez une implémentation compatible pour vérifier signature de l'émetteur et empreintes des divulgations, reconstruire les affirmations présentées et appliquer le profil accepté. Si la liaison au détenteur est requise, vérifiez aussi cette preuve. Voir [RFC 9901, vérification](https://www.rfc-editor.org/rfc/rfc9901.html#section-7). Appliquez les politiques de confiance, fraîcheur, audience et nonce du déploiement lorsqu'elles s'appliquent. Ces schémas n'effectuent pas ces contrôles et n'inspectent pas les affirmations non divulguées.

## Guide de traitement traditionnel des données

Le traitement des données suit la finalité et le contexte du déploiement, pas une classification universelle des propriétés.

- Statuts de programme, dates et métadonnées d'émetteur peuvent révéler des informations personnelles ou sensibles par leurs liens.
- Identités et dossiers nécessitent contrôles d'accès, stockage protégé et conservation définie selon la politique de l'échange.
- Santé, pauvreté et vulnérabilité exigent une finalité justifiée et un ensemble minimal de champs. Une empreinte ou l'absence de nom n'élimine pas les risques de rapprochement.
- L'opportunité du consentement, les autres bases légales et la nécessité d'une analyse d'impact relèvent de l'institution responsable et de ses règles applicables. PublicSchema ne prend ni n'applique ces décisions.

### Attestation de reçu de consentement (Consent Receipt VC)

Un `ConsentRecord` avec `consent_record_type = receipt` pourrait informer un futur reçu détenu dans un portefeuille. C'est une illustration, pas un `ConsentReceiptCredential` livré ou un convertisseur implémenté. Un reçu signé pourrait préserver ce que l'émetteur a enregistré sur un avis et un accord. Il ne prouverait pas à lui seul un consentement actuel, sa validité juridique ou une permission pour un autre usage.

**Champs visibles illustratifs (non imposés par un schéma publié) :**

- `data_subject` (une référence au sujet dont un futur profil doit définir la forme)
- `controllers` (les organisations responsables du traitement)
- `purposes` (les URI de finalités DPV qui ont fait l'objet de l'accord)
- `legal_basis` (le code de base légale, par ex. `consent`, `public_interest`)
- `signed_date` (la date à laquelle le concerné a indiqué son accord)
- `status` (l'état actuel du consentement, par ex. `given`, `withdrawn`)

**Candidats illustratifs à la divulgation :**

- `evidence_ref` (le détenteur peut ne pas vouloir exposer l'emplacement des pièces justificatives)
- `witnessed_by` (les identités des témoins, le détenteur peut choisir de ne pas les divulguer)
- Les valeurs individuelles de `personal_data_categories` (chaque URI DPV peut être divulgué indépendamment, le détenteur peut divulguer les catégories de données de santé à un prestataire de santé sans exposer les catégories de données financières)
- `recipients` (les identités des organisations destinataires spécifiques, une divulgation par destinataire est possible)
- `expiry_date` et `effective_date` (les dates de validité peuvent être divulguées indépendamment)
- `notice_ref` et `notice_version` (référence à l'avis, un détenteur peut divulguer ces informations à un vérificateur qui doit consulter l'avis complet)
- `special_category_basis` (uniquement pertinent lorsque des données de catégorie spéciale sont impliquées)
- `jurisdiction`

**Note d'implémentation.** Les listes de champs sont des pistes de conception. Un futur profil doit préciser sujet, affirmations obligatoires, granularité de divulgation, gestion du statut et du retrait, et `vct`. Aucun schéma ConsentReceiptCredential publié ni conversion automatique sans perte depuis ConsentRecord n'est fourni. Un reçu en registre et une attestation en portefeuille sont des choix de transmission distincts.

## Guide d'implémentation

1. **Les émetteurs** choisissent et figent l'un des trois profils publiés, vérifient leurs affirmations sources complètes et testent la charge visible. Ajouter une Person entière ou un historique de dossier viole ces listes. Masquer des champs derrière `_sd` ne valide ni leur nom ni leur valeur.
2. **Les détenteurs** examinent les affirmations de l'émetteur et utilisent un portefeuille qui construit et affiche les divulgations réelles. L'interface doit distinguer métadonnées visibles obligatoires et divulgations facultatives, et montrer les risques de corrélation.
3. **Les vérificateurs** vérifient l'attestation signée et les divulgations, reconstruisent les affirmations, valident le profil convenu et appliquent leur politique de confiance, finalité, fraîcheur et liaison au détenteur. Ils ne demandent que les données justifiées pour l'interaction.
4. **Les mainteneurs** utilisent les sélections explicites dans `schema/credentials.yaml` et les schémas générés comme contrat structurel. Les annotations de sensibilité de `vocabulary.json` et les illustrations de ce guide ne sont pas des politiques exécutables de portefeuille ou de confidentialité.
