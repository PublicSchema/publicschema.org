# Migration des données d’identité et d’inscription

Ces changements s’appliquent au brouillon 0.4.0. Pour relire des données antérieures, conservez le contexte et la version du vocabulaire utilisés à l’origine. Si le document utilisait l’URL du brouillon, consultez le [guide des versions](/fr/docs/versioning-and-maturity/) et le [contexte 0.3.0 archivé](/ctx/0.3.0.jsonld).

Les anciens exports RDF agrégés reliaient les termes des domaines à des alias à la racine avec `skos:exactMatch`. Interrogez les termes natifs par leur IRI déclaré, par exemple `https://publicschema.org/sp/Enrollment`. Revoyez les requêtes et les inférences mises en cache qui dépendaient de ces liens avant d’utiliser le vocabulaire actuel.

## Noms et dates

`preferred_name` conserve son prédicat. Utilisez-le lorsque la source indique le nom par lequel la personne souhaite être appelée. L’alias `alternateName` de schema.org peut représenter un ancien nom, un surnom ou une abréviation. Examinez la signification dans la source avant de convertir le champ.

`date_of_birth` et `date_of_death` conservent leurs IRI, leur type `xsd:date` et leurs alias `birthDate` et `deathDate`. Pour une date connue à l’année ou au mois, utilisez `date_of_birth_known` ou `date_of_death_known`. Ces champs acceptent des chaînes comme `1980`, `1980-09` et `1980-09-20`. Choisissez un seul champ pour le fait connu. Le profil vérifie la validité calendaire et fixe la règle à suivre quand l’intervalle connu chevauche un seuil d’âge.

Les champs de date exacte ont une portée plus étroite que les dates à précision réduite de SEMIC Core Person. Une transformation doit choisir le type de date correspondant à la précision de la source.

## Partie évaluée et identifiants

`EligibilityDecision.applicant` désigne la partie évaluée. La classe `Party` permet de référencer une personne, un groupe comme un ménage ou une organisation. Le profil détermine quelles parties sont admissibles et distingue la partie évaluée de la personne qui dépose la demande.

`Identifier` décrit une valeur dans un système d’identifiants. Pour enregistrer une attribution et sa validité, utilisez `IdentifierAssignment` avec `subject_uri`, `assigned_identifier`, `identifier_issuer` et la période déclarée. `recorded_at` et `evidence_assertions` peuvent conserver l’instant d’enregistrement et les preuves citées. Lors d’une réattribution, conservez l’ancienne attribution avec sa date de fin et ajoutez la nouvelle.

## Participation et historique de statut

`Enrollment` décrit une participation durable à un programme. Son IRI et ses champs existants sont conservés. Une participation ne relève plus de la classe `Event`. Mettez à jour les requêtes génériques sur les événements qui servaient à trouver les inscriptions.

`EnrollmentStatusAssertion` désigne la participation par `enrollment_ref` et conserve le statut, sa prise d’effet, son enregistrement et l’autorité qui le déclare. `enrollment_status_history` relie les déclarations à la participation. Conservez les déclarations produites par la source. Un état courant ne suffit pas à reconstituer des transitions passées.

Le [profil synthétique](../../examples/social-protection-exchange/README.md) sélectionne la déclaration dont la prise d’effet est la plus récente pour la date de consultation, parmi celles connues à la date d’enregistrement choisie. Pour une même date d’effet, le dernier enregistrement corrige le précédent. Un ex æquo est rejeté. Dans cet exemple, seul `active` donne `is_enrolled: true`. Fixez ces règles et le périmètre des données divulguées pour chaque échange réel.
