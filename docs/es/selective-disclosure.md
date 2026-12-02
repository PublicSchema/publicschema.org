# Diseño de divulgación selectiva para credenciales PublicSchema

## Descripción general

Las credenciales de PublicSchema están diseñadas para usarse con SD-JWT VC (credenciales verificables JWT de divulgación selectiva), lo que permite a las personas titulares revelar solo las afirmaciones necesarias para una interacción específica.

## Enfoque de clasificación de datos

El carácter identificador o revelador de los datos depende del registro, sus enlaces y su uso. Un estado, fecha, emisor o referencia de programa puede revelar circunstancias sensibles aunque se oculten los nombres. La agregación por sí sola no establece el anonimato.

Los esquemas JSON publicados definen las afirmaciones visibles permitidas. No fijan una política universal de divulgación ni determinan la licitud de la recopilación, el tratamiento o el acceso. Las políticas del emisor y del verificador deben acordar finalidad, datos mínimos, vigencia, conservación y posible vinculación al titular. Una elección en la cartera no establece consentimiento ni otra base jurídica.

Las anotaciones `sensitivity` son indicaciones de diseño, no controles de autorización. Consulte [Diseño de esquema: anotaciones de sensibilidad](/docs/schema-design/#9-sensitivity-annotations).

## Valores de vocabulario en credenciales

No todo valor de vocabulario es adecuado para cualquier credencial.

**Hechos delimitados en el tiempo.** La elegibilidad, inscripción y los estados de pago pueden cambiar. Emisores y verificadores deben acordar fecha de efecto, vigencia, caducidad y comprobación de estado. Una firma no convierte un estado antiguo en uno actual.

**Fijar las definiciones borrador.** Estos perfiles de afirmaciones son borradores. Fije versiones del esquema y vocabularios, revise su significado y pruebe el intercambio. La madurez candidata o normativa por sí sola no es aprobación institucional para producción.

**El tipo de identificador solo no basta.** `identifier_type: national_id_number` no establece asignación, emisor ni validez. Conserve el esquema y, cuando haga falta, los hechos cualificados de asignación. Un identificador sin cualificar no garantiza la identidad.

## Estructura de credencial para SD-JWT VC

Solo `IdentityCredential`, `EnrollmentCredential` y `PaymentCredential` tienen esquemas borrador publicados, seleccionados explícitamente en `schema/credentials.yaml`. Una credencial no es una exportación completa de Person ni de un expediente. Los campos visibles fuera del perfil se rechazan.

Cada esquema exige `vct`, `iss`, `iat` y `credentialSubject`. El identificador del emisor debe tener sintaxis de URI absoluto. El verificador determina quién lo controla y si confía en el emisor. El campo opcional `type` debe corresponder al sujeto o registro anidado.

En el nivel superior se admiten `aud` como cadena o lista de cadenas, `jti`, `vct#integrity` y una referencia a una lista de estado de tokens en `status.status_list`. La referencia contiene un `idx` no negativo y un `uri` absoluto. Un arreglo `_sd` en el nivel superior, en el sujeto o en un registro anidado puede estar vacío. Sus entradas son cadenas no vacías. Aplique las listas de campos admitidos a las afirmaciones visibles después de que el verificador procese las divulgaciones. [Afirmaciones JWT](https://www.rfc-editor.org/rfc/rfc7519.html#section-4.1), [resúmenes de divulgación SD-JWT](https://www.rfc-editor.org/rfc/rfc9901.html#section-4.2.4.1), [afirmaciones SD-JWT VC](https://datatracker.ietf.org/doc/html/draft-ietf-oauth-sd-jwt-vc-28#section-2.2.2.3), [referencia a la lista de estado](https://datatracker.ietf.org/doc/html/draft-ietf-oauth-status-list-21#section-6.2).

Los campos visibles obligatorios que siguen son requisitos del esquema, no una política completa de privacidad. Las afirmaciones opcionales pueden omitirse o divulgarse según una política acordada. Que un campo sea opcional no hace interoperable cualquier modo de ocultarlo.

Los perfiles actuales 0.4.0 son contratos de afirmaciones JSON. Su `vct` es `https://publicschema.org/schemas/credentials/0.4.0/<Type>` y el esquema correspondiente es `<vct>.schema.json`. El [manifiesto](/manifest.json) publica los campos `vct`, `schema` y las entradas `legacy`. Elija el contrato por el valor exacto del `vct` recibido. Los identificadores antiguos sin versión y sus URL `.schema.json` se conservan para interpretar credenciales 0.3.0 anteriores, no para nuevas emisiones.

Los contratos actuales incluyen los esquemas de registros PublicSchema de los que dependen. Los paquetes históricos conservan sus propias dependencias PublicSchema. Las posibles referencias externas permanecen sin cambios y pueden necesitar resolución por separado. No valide una credencial antigua con los esquemas de registros actuales mediante una simple sustitución de URL.

### IdentityCredential

Afirmaciones Person permitidas:

- `given_name`, `family_name`, `name`
- `date_of_birth`
- `identifiers`

Debe aparecer al menos una de estas claves. El esquema no establece que sea prueba de identidad suficiente. `gender`, `sex`, nacionalidad, estado civil, educación y teléfono quedan fuera de este perfil.

**Caso de uso:** el titular puede divulgar una fecha de nacimiento para comprobar la edad sin revelar el nombre. La fecha aún revela más que un resultado «mayor de 18 años». Una afirmación derivada de umbral de edad necesita su propio perfil acordado y no la proporciona este esquema.

### EnrollmentCredential

Las afirmaciones Person permitidas son `given_name`, `family_name` y `name`. El objeto anidado `enrollment` es obligatorio.

Afirmación de inscripción obligatoriamente visible:

- `enrollment_status`

Afirmaciones de inscripción opcionales:

- `enrollment_date`
- `program_ref`
- `is_enrolled`

`start_date`, `beneficiary` y el campo Person `date_of_birth` quedan fuera de este perfil. El esquema no exige concordancia entre `is_enrolled` y el estado, no determina elegibilidad ni calcula participación actual. El intercambio debe definir el indicador y su fecha de referencia.

**Caso de uso:** una clínica puede solicitar prueba de inscripción activa mientras el titular oculta la referencia opcional al programa y su nombre. El emisor, el tipo de credencial u otros metadatos visibles aún pueden revelar el programa o su contexto. No se garantiza el acceso anónimo al servicio.

### PaymentCredential

Las afirmaciones Person permitidas son `given_name`, `family_name` y `name`. El objeto anidado `payment_event` es obligatorio.

Afirmaciones de pago obligatoriamente visibles:

- `payment_status`
- `payment_date`

Afirmaciones de pago opcionales:

- `payment_amount`, `payment_currency`
- `delivery_channel`
- `identifiers`

`entitlement_ref`, `enrollment_ref` y `failure_reason` quedan fuera de este perfil. Una referencia de transacción puede incluirse como valor de identificador con su esquema en `identifiers`, no como afirmación sin declarar.

**Caso de uso:** un titular puede presentar fecha, estado, importe e identificador de transacción sin nombre. Es la declaración de pago del emisor. Por sí sola no demuestra crédito al beneficiario, liquidación ni firmeza. Una explicación de disputa requiere otro intercambio acordado, en lugar de añadir `failure_reason` a este perfil.

### VoucherCredential

Solo ilustración. Esta sección propone un diseño posible, no un tipo ni un esquema de credencial publicado. Los campos obligatorios y divulgables necesitan un perfil acordado, una política de emisor y pruebas del verificador por separado.

Campos visibles ilustrativos (no exigidos por un esquema publicado):

- `type` (Voucher)
- `voucher_status`
- `serial_number`
- `expiry_date`

Candidatos ilustrativos para divulgación:

- `entitlement_ref`
- `issued_to`
- `redeemable_by`
- `amount`, `currency`
- `voucher_format`
- `items` (cada artículo de entrega puede divulgarse de forma independiente)
- `issue_date`
- `redemption_date`, `redeemed_by`, `redemption_agent`

**Caso de uso**: Redención de vale en un proveedor. La persona titular presenta la credencial de vale. El proveedor necesita confirmar que el vale es válido (estado), identificarlo (número de serie) y comprobar que no ha expirado (fecha de vencimiento). La titular puede divulgar selectivamente el valor nominal o la cesta de bienes (items) mientras mantiene su identidad oculta. Los campos posteriores a la redención (redemption_date, redeemed_by) apoyan la auditoría sin necesidad de presentar nuevamente las afirmaciones de identidad.

### EntitlementCredential

Solo ilustración. Esta sección propone un diseño posible, no un tipo ni un esquema de credencial publicado. Los campos obligatorios y divulgables necesitan un perfil acordado, una política de emisor y pruebas del verificador por separado.

Campos visibles ilustrativos (no exigidos por un esquema publicado):

- `type` (Entitlement)
- `entitlement_status`
- `coverage_period_start`, `coverage_period_end`

Candidatos ilustrativos para divulgación:

- `enrollment_ref`
- `schedule_ref`
- `benefit_modality`
- `benefit_description`
- `amount`, `currency`
- `document_expiry_date`
- Afirmaciones de identidad de persona (a través de la cadena de inscripción)

**Caso de uso**: Comprobante de derecho a prestación. Una persona beneficiaria necesita demostrar que tiene derecho a una prestación por un período específico (p. ej., para acceder a un servicio complementario). La titular divulga entitlement_status (approved) y el período de cobertura, manteniendo ocultos los detalles del programa y la identidad. Un futuro perfil debe distinguir la cobertura del derecho de la caducidad de la credencial, por ejemplo `exp` en el envoltorio, y elegir sus propias reglas de renovación.

### ProfileCredential (SocioEconomicProfile, FunctioningProfile, además de subtipos humanitarios como AnthropometricProfile)

Solo ilustración. Esta sección propone un diseño posible, no un tipo ni un esquema de credencial publicado. Los campos obligatorios y divulgables necesitan un perfil acordado, una política de emisor y pruebas del verificador por separado.

SocioEconomicProfile y FunctioningProfile siguen siendo conceptos nativos PublicSchema. AnthropometricProfile pertenece a un esquema hermano con gobernanza separada, no al catálogo nativo actual. El nombre DisabilityIdentifierCredential del ejemplo siguiente también es ilustrativo, no otro tipo de credencial publicado.

Un registro Profile puede usarse como credencial según dos patrones. Quienes lo adoptan eligen según el caso de uso.

**Patrón A: el perfil como sujeto.** El sujeto de la credencial es el propio Profile. La persona (mediante la referencia `subject`) es una afirmación más dentro del contexto administrativo. Es adecuado cuando la titular quiere presentar evidencia de una aplicación concreta (una entrevista WG-SS con un encuestador, un tamizaje antropométrico), con las respuestas a cada ítem como afirmaciones divulgables.

**Patrón B: el perfil como evidencia.** El sujeto de la credencial es la persona. El Profile se incluye como evidencia que respalda una afirmación puntuada por separado sobre la persona (p. ej., «esta persona alcanza el umbral 3 del identificador de discapacidad del WG»), producida por un ScoringEvent que referencia el Profile en `inputs`. Es adecuado cuando el verificador solo necesita la categoría derivada y puede tratar las respuestas brutas como restringidas.

Campos visibles ilustrativos (no exigidos por un esquema publicado):

- `type` (subtipo de Profile)
- `instrument_used` (identidad y versión del instrumento)
- `observation_date`

Candidatos ilustrativos para divulgación:

- `subject` (identidad de la persona)
- `performed_by`, `respondent`, `respondent_relationship`
- `administration_mode`
- Todas las propiedades a nivel de ítem (cada ítem WG/CFM, cada medición antropométrica, cada ítem socioeconómico, divulgados de forma independiente)
- Campos derivados (puntuaciones z, categorías de estado)

**Caso de uso**: Una trabajadora social solicita una aplicación del WG-SS como parte de una decisión de servicio que tiene en cuenta la discapacidad. Con el patrón A, la titular divulga el instrumento utilizado, la fecha y las respuestas pertinentes (por ejemplo, solo los ítems de visión y audición), manteniendo ocultos los demás ítems de funcionamiento. Con el patrón B, la titular presenta una DisabilityIdentifierCredential cuyo sujeto es la persona y cuyo `evidence` apunta a un FunctioningProfile en poder del emisor. El verificador ve el identificador derivado, no los ítems.

Como los subtipos de Profile contienen datos potencialmente sensibles (salud, nutrición, pobreza), cada afirmación a nivel de ítem debería ser divulgable selectivamente por defecto. Los verificadores deberían solicitar el conjunto mínimo de ítems necesarios y no suponer que una respuesta positiva a un ítem implica una clasificación sin el ScoringEvent correspondiente.

## Estructura de carga útil SD-JWT VC

Este boceto EnrollmentCredential mantiene visible el estado exigido por el esquema y oculta solo afirmaciones opcionales seleccionadas. Marcas temporales, resúmenes criptográficos y coordenadas de clave son ejemplos sintéticos. No es un JWT firmado, un conjunto válido de Disclosures ni una presentación verificable criptográficamente.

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

Los esquemas publicados validan la estructura JSON de las afirmaciones visibles, no un token firmado ni un envoltorio W3C VCDM. Un `iss` con sintaxis válida no es un emisor de confianza. `cnf` solo se comprueba como objeto y su presencia no demuestra posesión de una clave. Las cadenas `_sd_alg` y `_sd` no prueban la validez del algoritmo, resumen criptográfico ni divulgación.

Use una implementación compatible para verificar la firma del emisor y los resúmenes de las divulgaciones, reconstruir las afirmaciones presentadas y aplicar el perfil aceptado. Si se exige vinculación al titular, verifique también esa prueba. Consulte [RFC 9901, verificación](https://www.rfc-editor.org/rfc/rfc9901.html#section-7). Aplique las políticas de confianza, vigencia, audiencia y nonce del despliegue cuando correspondan. Estos esquemas no realizan esas comprobaciones ni inspeccionan afirmaciones no divulgadas.

## Orientación sobre el manejo de datos tradicional

El tratamiento de datos sigue la finalidad y el contexto del despliegue, no una clasificación universal de propiedades.

- Estados de programa, fechas y metadatos del emisor pueden revelar información personal o sensible por sus enlaces.
- Identidades y expedientes necesitan controles de acceso, almacenamiento protegido y conservación definida según la política del intercambio.
- Salud, pobreza y vulnerabilidad requieren una finalidad justificada y campos mínimos. Un resumen criptográfico o la ausencia del nombre no elimina el riesgo de vinculación o correlación.
- La adecuación del consentimiento, otras bases jurídicas y la necesidad de una evaluación de impacto corresponden a la institución responsable y sus reglas aplicables. PublicSchema no toma ni aplica estas decisiones.

### Credencial de recibo de consentimiento (Consent Receipt VC)

Un `ConsentRecord` con `consent_record_type = receipt` podría orientar un futuro recibo en cartera. Es una ilustración, no un `ConsentReceiptCredential` entregado ni un convertidor implementado. Un recibo firmado podría conservar lo que el emisor registró sobre un aviso y acuerdo. No demostraría por sí solo consentimiento actual, validez jurídica ni permiso para otro uso.

**Campos visibles ilustrativos (no exigidos por un esquema publicado):**

- `data_subject` (una referencia al sujeto cuya forma debe definir un futuro perfil)
- `controllers` (las organizaciones responsables del tratamiento)
- `purposes` (los URI de finalidades DPV que fueron acordados)
- `legal_basis` (el código de base jurídica, p. ej., `consent`, `public_interest`)
- `signed_date` (la fecha en que el interesado indicó su acuerdo)
- `status` (el estado actual del consentimiento, p. ej., `given`, `withdrawn`)

**Candidatos ilustrativos para divulgación:**

- `evidence_ref` (el titular puede no desear exponer dónde se almacenan los documentos probatorios)
- `witnessed_by` (las identidades de los testigos, el titular puede elegir no divulgarlas)
- Los valores individuales dentro de `personal_data_categories` (cada URI DPV puede divulgarse de forma independiente, el titular podría divulgar las categorías de datos de salud a un proveedor de salud sin exponer las categorías de datos financieros)
- `recipients` (las identidades de las organizaciones destinatarias específicas, es posible la divulgación por destinatario)
- `expiry_date` y `effective_date` (las fechas de validez pueden divulgarse de forma independiente)
- `notice_ref` y `notice_version` (referencia al aviso, un titular puede divulgar estas informaciones a un verificador que necesita inspeccionar el aviso completo)
- `special_category_basis` (solo relevante cuando se involucran datos de categoría especial)
- `jurisdiction`

**Nota de implementación.** Las listas de campos son propuestas de diseño. Un futuro perfil debe acordar sujeto, afirmaciones obligatorias, granularidad de divulgación, gestión de estado y retirada, y `vct`. No se proporciona esquema ConsentReceiptCredential publicado ni conversión automática sin pérdida desde ConsentRecord. Un recibo en registro y una credencial en cartera son opciones de entrega distintas.

## Orientación de implementación

1. **Los emisores** eligen y fijan uno de los tres perfiles publicados, verifican sus afirmaciones completas de origen y prueban la carga visible. Añadir una Person completa o un historial de expediente infringe estas listas. Ocultar campos detrás de `_sd` no valida sus nombres ni valores.
2. **Los titulares** revisan las afirmaciones del emisor y usan una cartera que construya y muestre las divulgaciones reales. La interfaz debe distinguir metadatos visibles obligatorios de divulgaciones opcionales y mostrar riesgos de correlación.
3. **Los verificadores** verifican la credencial firmada y las divulgaciones, reconstruyen las afirmaciones, validan el perfil acordado y aplican su política de confianza, finalidad, vigencia y vinculación al titular. Solo solicitan datos justificados para la interacción.
4. **Quienes mantienen el sistema** usan las selecciones explícitas de `schema/credentials.yaml` y los esquemas generados como contrato estructural. Los metadatos de sensibilidad de `vocabulary.json` y las ilustraciones de esta guía no son políticas ejecutables de cartera o privacidad.
