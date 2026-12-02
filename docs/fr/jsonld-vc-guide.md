# Guide JSON-LD et attestations vérifiables

Ce guide explique comment utiliser PublicSchema avec les contextes JSON-LD et les attestations vérifiables SD-JWT. C'est l'une des nombreuses façons d'utiliser PublicSchema. Consultez [Cas d'utilisation](/docs/use-cases/) pour une vue d'ensemble plus large des modèles d'intégration, dont beaucoup ne nécessitent pas JSON-LD ni les VC.

## Ce qu'utilise cette voie d'intégration

Cette voie d'intégration s'appuie sur les artefacts PublicSchema suivants :

- **Contexte JSON-LD** : fait correspondre les noms de propriétés à des URI stables avec des informations de type
- **Schémas JSON** : schémas de validation par concept et par type d'attestation
- **Types d'attestation** : contrats d’affirmations JSON pour IdentityCredential, EnrollmentCredential, PaymentCredential

Pour la liste complète des artefacts disponibles, consultez [Artefacts disponibles](#artefacts-disponibles) ci-dessous.

## Démarrage rapide

### 1. Référencer le contexte

Ajoutez le contexte PublicSchema à vos documents JSON-LD :

```json
{
  "@context": "https://publicschema.org/ctx/draft.jsonld",
  "type": "Person",
  "given_name": "Amina",
  "family_name": "Diallo",
  "date_of_birth": "1988-03-15"
}
```

Cela rend vos données lisibles par machine. Tout système qui comprend le contexte PublicSchema peut les traiter.

Les `@id` des enregistrements et les références aux ressources liées utilisent des IRI absolus, y compris des caractères Unicode, par exemple `https://example.org/personnes/أمينة`. Un identifiant relatif ou un libellé n'est pas un substitut à cette identité.

### 2. Valider vos données

Choisissez le schéma généré pour le type d'enregistrement et activez les vérifications de format JSON Schema.

```python
import json
from jsonschema import Draft202012Validator, FormatChecker

with open("Person.schema.json", encoding="utf-8") as file:
    schema = json.load(file)

data = {"type": "Person", "given_name": "Amina", "date_of_birth": "1988-03-15"}
Draft202012Validator(schema, format_checker=FormatChecker()).validate(data)
```

Téléchargez [Person.schema.json](/Person.schema.json) pour cet exemple. Le [manifeste](/manifest.json) indique les chemins des autres types. Installez les schémas référencés dans le registre local de votre validateur. JSON Schema vérifie les champs, les codes et la syntaxe des IRI. SHACL valide le graphe RDF. Pour une contrainte de classe sur un lien, incluez le nœud lié avec son type RDF dans le graphe fourni. Utilisez un nœud cible typé et les formes choisies par votre profil.

### 3. Utiliser les codes de vocabulaire canoniques

Lorsque votre système stocke le statut d'inscription, le statut de paiement, le genre, etc., convertissez vos codes internes vers les codes canoniques PublicSchema :

| Votre système | PublicSchema | Vocabulaire |
|---|---|---|
| `ACTV` | `active` | enrollment-status |
| `M` | `male` | gender-type |
| `BANK` | `bank_transfer` | delivery-channel |

Le fichier `vocabulary.json` contient la liste complète des vocabulaires avec tous les codes, définitions et correspondances de systèmes.

### 4. Émettre des attestations vérifiables

L'exemple montre les affirmations JSON du profil provisoire `EnrollmentCredential`. Le schéma vérifie leur structure et les champs autorisés. Un émetteur SD-JWT VC compatible signe et transmet l'attestation. L'émetteur et le vérificateur traitent la signature, la confiance dans l'émetteur, la liaison au détenteur et les divulgations.

Les profils actuels 0.4.0 sont des contrats d'affirmations JSON. Leur `vct` est `https://publicschema.org/schemas/credentials/0.4.0/<Type>` et le schéma correspondant est `<vct>.schema.json`. Le [manifeste](/manifest.json) publie les champs `vct`, `schema` et les entrées `legacy`. Choisissez le contrat par la valeur exacte du `vct` reçu. Les anciens identifiants non versionnés et leurs URL `.schema.json` restent disponibles pour interpréter les attestations 0.3.0 antérieures, pas pour de nouvelles émissions.

Les contrats actuels incluent les schémas d'enregistrements PublicSchema dont ils dépendent. Les paquets historiques conservent leurs propres dépendances PublicSchema. Les éventuelles références externes restent inchangées et peuvent nécessiter une résolution séparée. Ne validez pas une ancienne attestation avec les schémas d'enregistrements actuels par simple substitution d'URL.

```json
{
  "iss": "did:web:your-system.example.gov",
  "sub": "did:web:your-system.example.gov:persons:4421",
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
    "_sd": ["...hash(given_name)...", "...hash(family_name)..."],
    "enrollment": {
      "type": "Enrollment",
      "enrollment_status": "active",
      "is_enrolled": true,
      "enrollment_date": "2025-01-15",
      "_sd": ["...hash(program_ref)..."]
    }
  }
}
```

Les horodatages et empreintes de l'exemple sont synthétiques. Les valeurs `...` ne constituent ni des empreintes valides ni une attestation signée vérifiable.

### 5. Implémenter la divulgation sélective

Convenez des champs nécessaires au vérificateur et des règles de divulgation. Testez les affirmations présentées ainsi que la charge utile de l'émetteur. Consultez le [guide de divulgation sélective](/docs/selective-disclosure/).

## Correspondance de systèmes

Le téléchargement du vocabulaire comprend des tables de correspondance de valeurs versionnées. Une valeur `maps_to` automatique exige une correspondance exacte et non ambiguë, une revue affirmative de chaque paire liée à la version de la source et une direction d'import explicite du système externe vers PublicSchema. Sans ces éléments, examinez les candidats, les réserves et les lacunes au lieu d'appliquer une conversion automatique. Un standard commun ne suffit pas à établir la compatibilité des formats de codes ou l'équivalence de leur couverture. Consultez le [guide de correspondance](/handbook/map-existing-systems/).

## Artefacts disponibles

| Artefact | URL | Description |
|---|---|---|
| Contexte JSON-LD | [`/ctx/draft.jsonld`](/ctx/draft.jsonld) | Fait correspondre les noms de propriétés à des URI |
| Vocabulaire complet (JSON-LD) | [`/v/draft/publicschema.jsonld`](/v/draft/publicschema.jsonld) | Vocabulaire complet en tant que @graph JSON-LD unique |
| Vocabulaire complet (Turtle) | [`/v/draft/publicschema.ttl`](/v/draft/publicschema.ttl) | Vocabulaire complet en RDF/Turtle |
| Formes SHACL | [`/v/draft/publicschema.shacl.ttl`](/v/draft/publicschema.shacl.ttl) | Formes de validation pour tous les concepts |
| Vocabulaire JSON | [`/vocabulary.json`](/vocabulary.json) | Vocabulaire complet avec tous les concepts, propriétés, vocabulaires |
| Schémas de concepts | `/{Concept}.schema.json` | Schéma JSON par concept, avec un chemin de domaine si nécessaire |
| Contrats d'attestations actuels | `/schemas/credentials/0.4.0/{Type}.schema.json` | Contrat provisoire des affirmations JSON, sélectionné par le `vct` exact |
| Contrats historiques 0.3.0 | `/schemas/credentials/{Type}.schema.json` | Interprétation des attestations antérieures, pas nouvelle émission |
| Source LinkML | [`/linkml-source.zip`](/linkml-source.zip) | Modèle provisoire et fermeture de ses imports relatifs |

## Interopérabilité avec schema.org

Le contexte JSON-LD accepte certains alias en camelCase pour les propriétés qui se recoupent :

- `given_name` et `givenName` résolvent tous les deux vers `https://publicschema.org/given_name`
- `date_of_birth` et `birthDate` résolvent tous les deux vers `https://publicschema.org/date_of_birth`
- `start_date` et `startDate` résolvent tous les deux vers `https://publicschema.org/start_date`

Utilisez une seule graphie par champ dans chaque enregistrement JSON.

## Comportement de repli `@vocab`

Le contexte PublicSchema déclare `"@vocab": "https://publicschema.org/"`. Cela signifie que toute clé JSON qui n'est pas explicitement définie dans le contexte s'étendra silencieusement vers `https://publicschema.org/{clé}`. Par exemple, une faute de frappe comme `"givn_name"` s'étendrait vers `https://publicschema.org/givn_name` au lieu de déclencher une erreur.

Les processeurs JSON-LD ne signaleront pas cela. Pour détecter les fautes de frappe et les propriétés non déclarées, validez vos données par rapport au schéma JSON du concept que vous utilisez. Le schéma JSON n'autorise que les propriétés déclarées, donc `"givn_name"` ne passerait pas la validation.

## Correspondance schema.org `alternateName`

Utilisez `preferred_name` lorsque la source indique le nom par lequel la personne souhaite être appelée. L'`alternateName` de schema.org inclut d'autres noms, par exemple un ancien nom ou une abréviation. Vérifiez le sens voulu avant de convertir le champ. Pour un document 0.3.0, préservez son expansion d'origine en utilisant le [contexte archivé](/ctx/0.3.0.jsonld).

## Étendre PublicSchema

Consultez le [Mécanisme d'extension](/docs/extension-mechanism/) pour savoir comment ajouter des propriétés, des valeurs de vocabulaire et des concepts personnalisés en utilisant votre propre espace de noms aux côtés des termes PublicSchema.

## Prochaines étapes

- Pour une approche plus légère qui ne nécessite pas JSON-LD, consultez le [Guide d'adoption du vocabulaire](/docs/vocabulary-adoption-guide/).
- Pour effectuer la correspondance de champs entre des systèmes existants, consultez le [Guide d'interopérabilité et de correspondance](/docs/interoperability-guide/).
- Pour concevoir un nouveau système compatible, consultez le [Guide de conception du modèle de données](/docs/data-model-guide/).
- Pour des scénarios concrets montrant comment PublicSchema est utilisé, consultez les [Cas d'utilisation](/docs/use-cases/).
