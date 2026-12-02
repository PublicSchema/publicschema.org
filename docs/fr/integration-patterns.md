# Modèles d'intégration

PublicSchema définit ce que les données signifient. Il ne définit pas comment les données se déplacent. Les mêmes concepts, propriétés et codes de vocabulaire fonctionnent sur n'importe quel transport : API REST, bus d'événements, attestations vérifiables, échanges de fichiers et pipelines d'analyse.

## La couche sémantique

![PublicSchema se situe entre votre modèle interne et tout transport](/images/integration-layer.svg)

Les exemples suivent une inscription sur plusieurs canaux. Chaque échange réutilise des termes communs et définit sa charge utile et ses règles de validation.

## API REST

Exposez les noms de propriétés et les codes de vocabulaire PublicSchema dans la surface de votre API. Les systèmes clients obtiennent un contrat prévisible sans connaître votre schéma interne.

Exemple de réponse à `GET /api/enrollments/4421`.

```json
{
  "type": "Enrollment",
  "beneficiary": "https://example.org/persons/4421",
  "enrollment_status": "active",
  "enrollment_date": "2025-01-15",
  "program_ref": "https://example.org/programs/cash-transfer-2025"
}
```

Validez les charges utiles des requêtes et des réponses avec les schémas JSON PublicSchema au point d'entrée de l'API.

## Systèmes orientés événements

Publiez des événements de domaine avec des charges utiles conformes à la structure PublicSchema. Les abonnés, quelle que soit leur plateforme, peuvent les traiter sans table de correspondance bilatérale.

```json
{
  "event": "enrollment.created",
  "timestamp": "2025-01-15T10:30:00Z",
  "data": {
    "type": "Enrollment",
    "beneficiary": "https://example.org/persons/4421",
    "enrollment_status": "active",
    "enrollment_date": "2025-01-15",
    "program_ref": "https://example.org/programs/cash-transfer-2025"
  }
}
```

L'enveloppe de l'événement (type, horodatage, métadonnées de routage) reste à votre discrétion. La charge utile interne utilise PublicSchema.

## Attestations vérifiables

Émettez les affirmations du profil provisoire `EnrollmentCredential` 0.4.0 avec un émetteur SD-JWT VC compatible. Le contrat JSON limite les champs visibles. Le détenteur choisit les divulgations facultatives selon la politique convenue, tandis que `enrollment_status` reste obligatoire et visible dans ce profil.

```json
{
  "iss": "did:web:registry.example.gov",
  "iat": 1736942400,
  "vct": "https://publicschema.org/schemas/credentials/0.4.0/EnrollmentCredential",
  "_sd_alg": "sha-256",
  "credentialSubject": {
    "type": "Person",
    "_sd": ["...hash(given_name)...", "...hash(family_name)..."],
    "enrollment": {
      "type": "Enrollment",
      "enrollment_status": "active",
      "enrollment_date": "2025-01-15",
      "_sd": ["...hash(program_ref)..."]
    }
  }
}
```

Les noms d'une personne appartiennent à Person, pas à l'enregistrement Enrollment. La réponse native ci-dessus lie donc le bénéficiaire par un IRI absolu, tandis que le contrat d'attestation fournit un objet Person et son inscription imbriquée. Les exemples partagent des termes, pas une charge utile identique pour tous les transports. Les horodatages et empreintes de cette esquisse sont synthétiques. Ce JSON n'est pas une présentation signée vérifiable.

Pour vérifier les affirmations, sélectionnez dans le [manifeste](/manifest.json) le `vct` exact reçu et son `schema`. Le contrat courant utilise `/schemas/credentials/0.4.0/EnrollmentCredential.schema.json`. Les entrées `legacy` et les anciens identifiants non versionnés servent à interpréter les attestations antérieures, pas aux nouvelles émissions. Les schémas de dépendance PublicSchema sont inclus dans les paquets courants et préservés dans les paquets historiques, tandis que les références externes restent inchangées. La validation JSON ne vérifie ni signature, ni divulgations, ni confiance dans l'émetteur.

Consultez [Divulgation sélective](/docs/selective-disclosure/) pour les définitions des types d'attestation et les règles de divulgation.

## Échange par lot et par fichier

Exportez des données sous forme de fichiers CSV ou JSON en utilisant les noms de propriétés PublicSchema comme en-têtes de colonnes. Tout système disposant d'une correspondance PublicSchema peut importer le fichier sans analyse personnalisée.

```csv
beneficiary,enrollment_status,enrollment_date,program_ref
https://example.org/persons/4421,active,2025-01-15,https://example.org/programs/cash-transfer-2025
```

Pas d'API, pas d'infrastructure. Une table de correspondance et un fichier CSV aux colonnes bien nommées.

## Entrepôt de données et analyse

Utilisez les codes de vocabulaire PublicSchema comme valeurs de dimension canoniques. Les requêtes inter-programmes fonctionnent parce que `active` signifie la même chose dans chaque table source.

```sql
SELECT program_ref, enrollment_status, COUNT(*)
FROM enrollment
WHERE enrollment_status = 'active'
GROUP BY program_ref, enrollment_status
```

Chaque source effectue la correspondance de ses codes vers les codes PublicSchema au moment du chargement. L'entrepôt parle un seul vocabulaire.

## Les mêmes données, n'importe quel transport

| Couche | Ce que fournit PublicSchema |
|---|---|
| Concepts | Définitions d'entités partagées (Personne, Inscription) |
| Propriétés | Noms de champs canoniques (given_name, enrollment_status) |
| Vocabulaires | Codes de valeurs canoniques (active, suspended, completed) |
| Schémas JSON | Validation des charges utiles pour les API, événements et attestations |
| Contexte JSON-LD | Résolution d'URI lisible par machine pour les données liées et les VC |

## Quel guide lire ensuite

- Pour aligner les codes de vocabulaire sans modifier votre modèle de données : [Guide d'adoption du vocabulaire](/docs/vocabulary-adoption-guide/)
- Pour effectuer la correspondance de champs entre des systèmes existants : [Guide d'interopérabilité et de correspondance](/docs/interoperability-guide/)
- Pour concevoir un nouveau système compatible : [Guide de conception du modèle de données](/docs/data-model-guide/)
- Pour utiliser les contextes JSON-LD et émettre des attestations vérifiables : [Guide JSON-LD et VC](/docs/jsonld-vc-guide/)
- Pour des scénarios concrets : [Cas d'utilisation](/docs/use-cases/)
