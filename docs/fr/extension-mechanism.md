# Étendre PublicSchema

## Définir un profil d’échange

Partez des données dont le destinataire a besoin pour une tâche précise. Réutilisez les termes dont le sens correspond à cet échange. Le profil fixe les champs obligatoires, les jeux de codes, le périmètre des enregistrements et les règles de preuve. Publiez sa définition et ses artefacts de validation avec des exemples valides et invalides.

Téléchargez l’[archive source LinkML](/linkml-source.zip), décompressez-la dans `publicschema/` à côté de votre schéma et conservez son empreinte. Le profil LinkML ci-dessous spécialise `PublicService`, rend obligatoire le champ existant `name` et ajoute un champ local `intake_route`. Les attributs `class_uri` et `slot_uri` identifient les termes locaux.

```yaml
id: https://services.example/profile/permit-catalogue
name: permit-catalogue
prefixes:
  local: https://services.example/terms/
default_prefix: local
imports:
  - publicschema/publicschema
classes:
  PermitCatalogueEntry:
    class_uri: local:PermitCatalogueEntry
    is_a: PublicService
    slots: [intake_route]
    slot_usage:
      name:
        required: true
slots:
  intake_route:
    slot_uri: local:intake_route
    range: string
    required: true
```

Utilisez le schéma du profil pour valider le JSON. Pour un échange RDF, publiez aussi un contexte qui développe les termes locaux et un graphe de formes qui cible les classes convenues. Lorsque plusieurs formes SHACL fermées ciblent le même nœud, chacune impose sa propre liste de propriétés. Validez avec les formes sélectionnées et incluez les nœuds cibles typés lorsque les formes contraignent une valeur liée. [Imports LinkML](https://linkml.io/linkml/schemas/imports.html), [formes SHACL fermées](https://www.w3.org/TR/shacl/#ClosedConstraintComponent).

Utilisez un nom et un IRI distincts pour chaque déclaration locale. Affinez un champ hérité avec `slot_usage` sur la classe locale. Les générateurs LinkML peuvent rejeter la redéfinition d’un nom importé. Utilisez les outils natifs de LinkML pour construire le profil. Le site PublicSchema publie le catalogue de référence.

## Conserver le périmètre des codes locaux

Un champ comme `enrollment_status` contient une chaîne issue d’un jeu convenu. La chaîne `myorg:waitlisted` y reste une valeur littérale. Conservez un code sans correspondance dans un champ local de type `CodedValue` avec `code_value` et `code_scheme`. Vous pouvez aussi publier un champ local dont le profil définit le jeu de valeurs. Utilisez un code PublicSchema si une correspondance vérifiée dans le sens de l’échange le permet.

## Définir séparément les extensions d’attestation

Les schémas provisoires d’attestation autorisent une liste précise de déclarations. Pour divulguer d’autres données, définissez un profil d’attestation, une liste de champs autorisés et un accord avec le vérificateur. Voir le [guide sur les déclarations et la divulgation](/fr/docs/selective-disclosure/).
