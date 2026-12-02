# Versionado y madurez

Para interpretar un registro anterior, el receptor necesita el contexto que expandía los nombres de los campos, el vocabulario que definía los códigos y el perfil de validación. Registre la revisión de las fuentes y conserve esos archivos con los datos del intercambio. El IRI de un término no especifica esas versiones.

## Madurez de los elementos

El catálogo indica la madurez de conceptos, propiedades y vocabularios. Una versión puede incluir los tres niveles.

![Una instantánea puede incluir elementos con distintos niveles de madurez](/images/versioning-axes.svg)

| Nivel | Política de cambios |
|---|---|
| Borrador | Las definiciones y los identificadores pueden cambiar con aviso previo. |
| Uso experimental | Los equipos deben recibir aviso antes de un cambio incompatible y disponer de una vía de migración cuando se retire un identificador. |
| Normativo | Un cambio de significado requiere un identificador nuevo. |

Una propiedad y el concepto que la utiliza pueden tener distintos niveles de madurez. Por ejemplo, un intercambio puede conservar la definición de la fecha de inscripción aunque cambien los campos obligatorios de una inscripción. Las listas de códigos publicadas indican la madurez del vocabulario. Si el intercambio exige la aprobación de cada código, esa decisión debe constar en su perfil.

## Cambios y compatibilidad

El campo `version` de `schema/publicschema.yaml` indica la versión de las fuentes. Las versiones de parche cubren correcciones y traducciones. Las versiones menores pueden introducir términos y revisar borradores. Los cambios incompatibles en términos de uso experimental o normativos requieren instrucciones de migración explícitas.

Añadir un código conserva los identificadores existentes. Un receptor que valide con una versión anterior de una lista cerrada rechazará los registros que contengan el nuevo código. Acuerden qué versión corresponde al intercambio, si el receptor puede conservar códigos desconocidos y cuándo pueden los productores empezar a enviarlos. Renombrar, eliminar o reinterpretar un código requiere una migración explícita. Un término relacionado de otro vocabulario puede tener un alcance diferente.

El compromiso de persistencia de los URI comienza cuando se publica un término para uso experimental. Consulte la ficha del término y las instrucciones de migración para conocer el sustituto, la fecha y cualquier cambio de significado. La indicación de un sustituto por sí sola no establece equivalencia. [Disposiciones de migración de dominios](../domain-migration.md)

## Versiones del contexto

El contexto de borrador en `/ctx/draft.jsonld` puede cambiar. Archive los bytes usados para interpretar un documento histórico. El contexto archivado de la versión 0.3.0, en `/ctx/0.3.0.jsonld`, se generó a partir del commit `7352b36` de PublicSchema. Su huella SHA-256 es `231382b4daee6fbb1b48f7a3789a03eba2a213240e31429044db5e8a512b96ac`. Use la huella para comprobar los bytes que utilizó un despliegue anterior. [Commit de origen](https://github.com/PublicSchema/publicschema.org/tree/7352b360706c4002033e6db2919d9d3b6d13e7a8).

En ese contexto, `alternateName` se expande a `https://publicschema.org/preferred_name`. Para volver a interpretar un documento original que hacía referencia a la URL del borrador, configure el cargador de documentos JSON-LD para que devuelva el contexto archivado al solicitar esa URL. Así se conservan el documento original y su interpretación. Compruebe la disponibilidad de los archivos en el despliegue que utilice.

## Contratos de afirmaciones de credenciales

Cada perfil declara su propia `claim_profile_version` en `schema/credentials.yaml`. Una revisión incompatible recibe un nuevo `vct` y un nuevo identificador de esquema JSON.

Los perfiles actuales 0.4.0 son contratos de afirmaciones JSON. Su `vct` es `https://publicschema.org/schemas/credentials/0.4.0/<Type>` y el esquema correspondiente es `<vct>.schema.json`. El [manifiesto](/manifest.json) publica los campos `vct`, `schema` y las entradas `legacy`. Elija el contrato por el valor exacto del `vct` recibido. Los identificadores antiguos sin versión y sus URL `.schema.json` se conservan para interpretar credenciales 0.3.0 anteriores, no para nuevas emisiones.

Los contratos actuales incluyen los esquemas de registros PublicSchema de los que dependen. Los paquetes históricos conservan sus propias dependencias PublicSchema. Las posibles referencias externas permanecen sin cambios y pueden necesitar resolución por separado. No valide una credencial antigua con los esquemas de registros actuales mediante una simple sustitución de URL.

## Fuentes e instantáneas de versiones

Descomprima `linkml-source.zip` y abra el archivo `publicschema.yaml` de su raíz con LinkML. El paquete conserva las rutas relativas de los módulos importados, incluidos los modelos externos parciales utilizados en la elaboración del esquema. El entorno de ejecución de LinkML proporciona `linkml:types`. El vocabulario RDF publicado y las formas de validación de registros tienen un alcance más limitado que el esquema fuente.

Tras la compilación, `uv run --locked python -m build.release schema dist releases` prepara una instantánea local en `releases/<version>/`. El comando comprueba la versión generada y compara cada archivo del paquete con las fuentes LinkML seleccionadas. Si compiló con `--linkml-dir`, pase ese directorio como primer argumento a `build.release`. El comando escribe una huella por archivo en `SHA256SUMS`. Ejecute `shasum -a 256 -c SHA256SUMS` en el directorio de la instantánea para verificar los archivos. El índice local es `releases/versions.json`. Publicar la instantánea en una URL pública persistente requiere una operación independiente.

## Licencia

El modelo de referencia de `schema/` tiene licencia **CC-BY-4.0**. Las herramientas de compilación y las pruebas tienen licencia **Apache-2.0**.
