# Guía de JSON-LD y credenciales verificables

Esta guía explica cómo usar PublicSchema con contextos JSON-LD y credenciales verificables SD-JWT. Esta es una de las varias formas de usar PublicSchema. Consulte [Casos de uso](/docs/use-cases/) para una visión general más amplia de los patrones de integración, muchos de los cuales no requieren JSON-LD ni credenciales verificables.

## Qué usa este camino

Este camino de integración se basa en los siguientes artefactos de PublicSchema:

- **Contexto JSON-LD**: mapea nombres de propiedad a URIs estables con información de tipo
- **Esquemas JSON**: esquemas de validación por concepto y por credencial
- **Tipos de credencial**: contratos de afirmaciones JSON para IdentityCredential, EnrollmentCredential, PaymentCredential

Para la lista completa de artefactos disponibles, consulte [Artefactos disponibles](#artefactos-disponibles) a continuación.

## Inicio rápido

### 1. Referencie el contexto

Añada el contexto de PublicSchema a sus documentos JSON-LD:

```json
{
  "@context": "https://publicschema.org/ctx/draft.jsonld",
  "type": "Person",
  "given_name": "Amina",
  "family_name": "Diallo",
  "date_of_birth": "1988-03-15"
}
```

Esto hace que sus datos sean legibles por máquina. Cualquier sistema que entienda el contexto de PublicSchema puede procesarlos.

Los `@id` de registros y las referencias a recursos enlazados usan IRI absolutos, que pueden contener caracteres Unicode, por ejemplo `https://example.org/personas/أمينة`. Un identificador relativo o una etiqueta no sustituye esa identidad.

### 2. Valide sus datos

Elija el esquema generado para el tipo de registro y active las comprobaciones de formato de JSON Schema.

```python
import json
from jsonschema import Draft202012Validator, FormatChecker

with open("Person.schema.json", encoding="utf-8") as file:
    schema = json.load(file)

data = {"type": "Person", "given_name": "Amina", "date_of_birth": "1988-03-15"}
Draft202012Validator(schema, format_checker=FormatChecker()).validate(data)
```

Descargue [Person.schema.json](/Person.schema.json) para este ejemplo. El [manifiesto](/manifest.json) enumera las rutas de los demás tipos. Instale los esquemas referenciados en el registro local del validador. JSON Schema comprueba campos, códigos y sintaxis de IRI. SHACL valida el grafo RDF. Para una restricción de clase sobre un enlace, incluya el nodo relacionado con su tipo RDF en el grafo proporcionado. Use un nodo objetivo tipado y las formas seleccionadas por su perfil.

### 3. Use los códigos de vocabulario canónicos

Cuando su sistema almacena estado de inscripción, estado de pago, género, etc., mapee sus códigos internos a los canónicos de PublicSchema:

| Su sistema | PublicSchema | Vocabulario |
|---|---|---|
| `ACTV` | `active` | enrollment-status |
| `M` | `male` | gender-type |
| `BANK` | `bank_transfer` | delivery-channel |

El archivo `vocabulary.json` contiene la lista completa de vocabularios con todos los códigos, definiciones y correspondencias de sistemas.

### 4. Emita credenciales verificables

El ejemplo muestra las afirmaciones JSON del perfil borrador `EnrollmentCredential`. El esquema comprueba su estructura y los campos permitidos. Un emisor SD-JWT VC compatible firma y entrega la credencial. El emisor y el verificador gestionan la firma, la confianza en el emisor, la vinculación al titular y las divulgaciones.

Los perfiles actuales 0.4.0 son contratos de afirmaciones JSON. Su `vct` es `https://publicschema.org/schemas/credentials/0.4.0/<Type>` y el esquema correspondiente es `<vct>.schema.json`. El [manifiesto](/manifest.json) publica los campos `vct`, `schema` y las entradas `legacy`. Elija el contrato por el valor exacto del `vct` recibido. Los identificadores antiguos sin versión y sus URL `.schema.json` se conservan para interpretar credenciales 0.3.0 anteriores, no para nuevas emisiones.

Los contratos actuales incluyen los esquemas de registros PublicSchema de los que dependen. Los paquetes históricos conservan sus propias dependencias PublicSchema. Las posibles referencias externas permanecen sin cambios y pueden necesitar resolución por separado. No valide una credencial antigua con los esquemas de registros actuales mediante una simple sustitución de URL.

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

Las marcas temporales y los resúmenes criptográficos del ejemplo son sintéticos. Los valores `...` no son resúmenes válidos ni una credencial firmada verificable.

### 5. Implemente la divulgación selectiva

Acuerde los campos que necesita el verificador y las reglas de divulgación. Pruebe el conjunto de afirmaciones presentadas y la carga útil del emisor. Consulte la [guía de divulgación selectiva](/docs/selective-disclosure/).

## Correspondencia de sistemas

La descarga del vocabulario incluye tablas de correspondencia de valores versionadas. Un `maps_to` automático exige una correspondencia exacta y no ambigua, una revisión afirmativa de cada par vinculada a la versión de la fuente y una dirección de importación explícita del sistema externo hacia PublicSchema. Sin esos elementos, revise candidatos, salvedades y brechas en lugar de convertir automáticamente. Compartir un estándar no establece por sí solo formatos de códigos compatibles ni una cobertura equivalente. Consulte la [guía de correspondencia](/handbook/map-existing-systems/).

## Artefactos disponibles

| Artefacto | URL | Descripción |
|---|---|---|
| Contexto JSON-LD | [`/ctx/draft.jsonld`](/ctx/draft.jsonld) | Mapea nombres de propiedad a URIs |
| Vocabulario completo (JSON-LD) | [`/v/draft/publicschema.jsonld`](/v/draft/publicschema.jsonld) | Vocabulario completo como un @graph JSON-LD único |
| Vocabulario completo (Turtle) | [`/v/draft/publicschema.ttl`](/v/draft/publicschema.ttl) | Vocabulario completo como RDF/Turtle |
| Formas SHACL | [`/v/draft/publicschema.shacl.ttl`](/v/draft/publicschema.shacl.ttl) | Formas de validación para todos los conceptos |
| Vocabulario JSON | [`/vocabulary.json`](/vocabulary.json) | Vocabulario completo con todos los conceptos, propiedades y vocabularios |
| Esquemas de concepto | `/{Concept}.schema.json` | Esquema JSON por concepto, con ruta de dominio cuando corresponda |
| Contratos de credencial actuales | `/schemas/credentials/0.4.0/{Type}.schema.json` | Contrato borrador de afirmaciones JSON, seleccionado por el `vct` exacto |
| Contratos históricos 0.3.0 | `/schemas/credentials/{Type}.schema.json` | Interpretación de credenciales anteriores, no nueva emisión |
| Fuente LinkML | [`/linkml-source.zip`](/linkml-source.zip) | Modelo borrador y cierre de sus importaciones relativas |

## Interoperabilidad con schema.org

El contexto JSON-LD acepta algunos alias en camelCase para propiedades que se corresponden:

- `given_name` y `givenName` ambos resuelven a `https://publicschema.org/given_name`
- `date_of_birth` y `birthDate` ambos resuelven a `https://publicschema.org/date_of_birth`
- `start_date` y `startDate` ambos resuelven a `https://publicschema.org/start_date`

Use una sola escritura por campo en cada registro JSON.

## Comportamiento de respaldo de `@vocab`

El contexto de PublicSchema declara `"@vocab": "https://publicschema.org/"`. Esto significa que cualquier clave JSON que no esté explícitamente definida en el contexto se expandirá sin advertencia a `https://publicschema.org/{key}`. Por ejemplo, un error tipográfico como `"givn_name"` se expandiría a `https://publicschema.org/givn_name` en lugar de producir un error.

Los procesadores JSON-LD no detectarán esto. Para capturar errores tipográficos y propiedades no declaradas, valide sus datos contra el esquema JSON del concepto que está usando. El esquema JSON solo permite propiedades declaradas, por lo que `"givn_name"` fallaría la validación.

## Correspondencia de `alternateName` de schema.org

Use `preferred_name` cuando la fuente identifica el nombre por el que la persona desea ser llamada. `alternateName` de schema.org incluye otros nombres, como un nombre anterior o una abreviatura. Verifique el significado previsto antes de convertir el campo. Para un documento 0.3.0, conserve su expansión original mediante el [contexto archivado](/ctx/0.3.0.jsonld).

## Extensión de PublicSchema

Consulte el [Mecanismo de extensión](/docs/extension-mechanism/) para saber cómo añadir propiedades personalizadas, valores de vocabulario y conceptos usando su propio espacio de nombres junto con los términos de PublicSchema.

## Pasos siguientes

- Para un enfoque más ligero que no requiere JSON-LD, consulte la [Guía de adopción de vocabulario](/docs/vocabulary-adoption-guide/).
- Para mapear campos entre sistemas existentes, consulte la [Guía de interoperabilidad y correspondencia](/docs/interoperability-guide/).
- Para diseñar un nuevo sistema compatible, consulte la [Guía de diseño de modelo de datos](/docs/data-model-guide/).
- Para escenarios concretos que muestran cómo se usa PublicSchema, consulte [Casos de uso](/docs/use-cases/).
