# Gestion des versions et maturité

Pour interpréter un ancien enregistrement, le destinataire doit disposer du contexte qui a servi à développer les noms de champs, du vocabulaire qui définissait les codes et du profil de validation. Consignez la révision des sources et conservez ces fichiers avec les données échangées. L’IRI d’un terme ne précise pas ces versions.

## Maturité des éléments

Le catalogue indique la maturité des concepts, des propriétés et des vocabulaires. Une même version peut réunir les trois niveaux.

![Un instantané peut réunir des éléments de maturité différente](/images/versioning-axes.svg)

| Niveau | Politique de modification |
|---|---|
| Brouillon | Les définitions et les identifiants peuvent changer après annonce. |
| Usage expérimental | Les équipes doivent être prévenues avant un changement incompatible et disposer d’une procédure de migration lorsqu’un identifiant est retiré. |
| Normatif | Un changement de sens exige un nouvel identifiant. |

Une propriété et le concept qui l’utilise peuvent avoir des niveaux de maturité différents. Par exemple, un échange peut conserver la définition de la date d’inscription tout en modifiant les champs obligatoires de l’inscription. Les listes de codes publiées indiquent la maturité du vocabulaire. Si un échange exige l’approbation de chaque code, cette décision doit figurer dans son profil.

## Modifications et compatibilité

Le champ `version` de `schema/publicschema.yaml` indique la version des sources. Les versions correctives couvrent les corrections et les traductions. Les versions mineures peuvent introduire des termes et modifier des brouillons. Un changement incompatible touchant un terme expérimental ou normatif exige des consignes de migration explicites.

L’ajout d’un code préserve les identifiants existants. Un destinataire qui valide les données à l’aide d’une ancienne liste fermée rejettera un enregistrement contenant le nouveau code. Convenez de la version de la liste, du traitement des codes inconnus et de la date à partir de laquelle les producteurs peuvent les envoyer. Renommer, supprimer ou réinterpréter un code nécessite une migration explicite. Un terme correspondant dans un autre vocabulaire peut avoir une portée différente.

L’engagement de pérennité des URI commence lors de la publication au niveau expérimental. Consultez la fiche du terme et les consignes de migration pour connaître le remplacement, la date et tout changement de sens. La mention d’un successeur ne suffit pas à établir une équivalence. [Dispositions de migration des domaines](../domain-migration.md)

## Versions du contexte

Le contexte `/ctx/draft.jsonld` peut changer. Archivez les octets utilisés pour interpréter un document historique. Le contexte archivé de la version 0.3.0, disponible à l’adresse `/ctx/0.3.0.jsonld`, a été généré à partir du commit `7352b36` de PublicSchema. Son empreinte SHA-256 est `231382b4daee6fbb1b48f7a3789a03eba2a213240e31429044db5e8a512b96ac`. Utilisez cette empreinte pour vérifier les octets utilisés lors d’un ancien déploiement. [Commit source](https://github.com/PublicSchema/publicschema.org/tree/7352b360706c4002033e6db2919d9d3b6d13e7a8).

Dans ce contexte, `alternateName` se développe en `https://publicschema.org/preferred_name`. Pour relire un document qui référençait l’URL du brouillon, configurez le chargeur JSON-LD afin qu’il renvoie le contexte archivé pour cette URL. Le document source et son interprétation d’origine sont ainsi préservés. Vérifiez la disponibilité des fichiers sur le déploiement utilisé.

## Contrats d’affirmations des attestations

Chaque profil déclare sa propre `claim_profile_version` dans `schema/credentials.yaml`. Une révision incompatible reçoit un nouveau `vct` et un nouvel identifiant de schéma JSON.

Les profils actuels 0.4.0 sont des contrats d'affirmations JSON. Leur `vct` est `https://publicschema.org/schemas/credentials/0.4.0/<Type>` et le schéma correspondant est `<vct>.schema.json`. Le [manifeste](/manifest.json) publie les champs `vct`, `schema` et les entrées `legacy`. Choisissez le contrat par la valeur exacte du `vct` reçu. Les anciens identifiants non versionnés et leurs URL `.schema.json` restent disponibles pour interpréter les attestations 0.3.0 antérieures, pas pour de nouvelles émissions.

Les contrats actuels incluent les schémas d'enregistrements PublicSchema dont ils dépendent. Les paquets historiques conservent leurs propres dépendances PublicSchema. Les éventuelles références externes restent inchangées et peuvent nécessiter une résolution séparée. Ne validez pas une ancienne attestation avec les schémas d'enregistrements actuels par simple substitution d'URL.

## Sources et instantanés

Décompressez `linkml-source.zip` et ouvrez le fichier `publicschema.yaml` à la racine avec LinkML. L’archive conserve les chemins relatifs des modules importés, y compris les modèles externes partiels utilisés pendant la rédaction. L’environnement d’exécution LinkML fournit `linkml:types`. Le vocabulaire RDF publié et les formes de validation des enregistrements couvrent un périmètre plus restreint que le schéma source.

Après la construction, `uv run --locked python -m build.release schema dist releases` prépare un instantané local dans `releases/<version>/`. La commande vérifie la version produite et compare chaque fichier de l’archive avec les sources LinkML sélectionnées. Si la construction a utilisé `--linkml-dir`, passez ce répertoire en premier argument à `build.release`. La commande inscrit l’empreinte de chaque fichier dans `SHA256SUMS`. Exécutez `shasum -a 256 -c SHA256SUMS` dans le répertoire de l’instantané pour vérifier les fichiers. L’index local est `releases/versions.json`. La publication à une adresse publique pérenne nécessite une opération distincte.

## Licence

Le modèle de référence dans `schema/` est sous licence **CC-BY-4.0**. Les outils de construction et les tests sont sous licence **Apache-2.0**.
