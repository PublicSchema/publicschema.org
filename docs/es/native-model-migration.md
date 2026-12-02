# Migración de datos de identidad e inscripción

Estos cambios se aplican al borrador 0.4.0. Para releer registros anteriores, conserve el contexto y la versión del vocabulario originales. Si el documento usaba la URL del borrador, consulte la [guía de versiones](/es/docs/versioning-and-maturity/) y el [contexto 0.3.0 archivado](/ctx/0.3.0.jsonld).

Las exportaciones RDF agregadas anteriores enlazaban los términos de cada dominio con alias en la raíz mediante `skos:exactMatch`. Consulte los términos nativos por su IRI declarado, como `https://publicschema.org/sp/Enrollment`. Revise las consultas y las inferencias guardadas que dependían de esos enlaces antes de usar el vocabulario actual.

## Nombres y fechas

`preferred_name` conserva su predicado. Úselo cuando la fuente indique el nombre por el que la persona desea ser llamada. `alternateName` de schema.org puede representar un nombre anterior, un apodo o una abreviatura. Confirme el significado en la fuente antes de convertir el campo.

`date_of_birth` y `date_of_death` conservan sus IRI, el tipo `xsd:date` y los alias `birthDate` y `deathDate`. Para una fecha conocida solo al año o al mes, use `date_of_birth_known` o `date_of_death_known`. Estos campos aceptan cadenas como `1980`, `1980-09` y `1980-09-20`. Elija un único campo para expresar el dato conocido. El perfil comprueba la validez de la fecha y fija la regla aplicable si el intervalo cruza un umbral de edad.

Los campos de fecha exacta tienen un alcance más limitado que las fechas de precisión reducida de SEMIC Core Person. Una transformación debe elegir el tipo de fecha que corresponde a la precisión de la fuente.

## Parte evaluada e identificadores

`EligibilityDecision.applicant` designa a la parte evaluada. La clase `Party` permite referenciar a una persona, un grupo como un hogar o una organización. El perfil determina qué partes se pueden evaluar y distingue a la parte evaluada de quien presenta la solicitud.

`Identifier` describe un valor dentro de un sistema de identificadores. Use `IdentifierAssignment` con `subject_uri`, `assigned_identifier`, `identifier_issuer` y el período declarado para conservar una asignación y su vigencia. `recorded_at` y `evidence_assertions` pueden conservar la fecha de registro y la evidencia citada. Cuando se emita un identificador de reemplazo, conserve la asignación previa con su fecha de fin y añada la nueva.

## Participación e historial de estados

`Enrollment` describe la participación continua en un programa. Conserva su IRI y los campos existentes. La participación deja de pertenecer a la clase `Event`. Actualice las consultas generales de eventos que usaba para encontrar inscripciones.

`EnrollmentStatusAssertion` identifica la participación con `enrollment_ref` y conserva el estado, el momento en que surte efecto, el momento de registro y la autoridad que lo declara. `enrollment_status_history` vincula las declaraciones con la participación. Conserve las declaraciones de la fuente. Un estado actual es insuficiente para reconstruir transiciones pasadas.

El [perfil sintético](../../examples/social-protection-exchange/README.md) selecciona la declaración de efecto más reciente a la fecha de consulta entre las conocidas a la fecha de registro elegida. Para declaraciones con el mismo momento de efecto, el último registro corrige al anterior. Se rechazan los empates. En este ejemplo, solo `active` da `is_enrolled: true`. Acuerde las reglas y el alcance de los datos compartidos para cada intercambio real.
