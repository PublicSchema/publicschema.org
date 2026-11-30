# Guía de correspondencia FHIR

Esta guía explica cómo intercambiar los datos de discapacidad y funcionamiento de PublicSchema a través de FHIR R4. Cubre las dos formas comunes (`Observation` para resultados procesados, `QuestionnaireResponse` para capturas brutas de encuesta), el sistema de codificación LOINC, y dónde termina PublicSchema y comienza la elección del implementador.

Alcance: las propiedades de funcionamiento del Washington Group (WG-SS, WG-ES, CFM WG/UNICEF) y el resumen de embarazo conservado. Los perfiles antropométricos detallados, sus medidas y las clasificaciones derivadas de crecimiento quedan fuera del modelo nativo PublicSchema. Esta guía describe patrones de representación, no una conversión FHIR probada ni una conformidad demostrada.

## Por qué FHIR importa para la protección social

Los datos sobre discapacidad y estado funcional provienen frecuentemente de los sistemas de salud. Cuando esos datos fluyen hacia los programas de protección social (elegibilidad para transferencias monetarias, asignación por discapacidad, derivaciones), el formato de intercambio suele ser FHIR.

PublicSchema no impone FHIR. Documenta la correspondencia para que los implementadores alineen su código con las observaciones codificadas en LOINC sin inventar su propia representación.

## Los dos patrones

- **`Observation`**: un resultado procesado, almacenado una vez en un registro de beneficiarios. `Observation.code` lleva el código LOINC de la pregunta WG; `valueCodeableConcept` lleva la respuesta (no_difficulty, some_difficulty, a_lot_of_difficulty, cannot_do).
- **`QuestionnaireResponse`**: la captura bruta del formulario tal como fue administrado, con todos los ítems del panel, el orden preservado y las trazas de lógica de salto. Apunta al panel LOINC WG-SS en `http://loinc.org/q/90151-4`.

Los sistemas de SP que reciben WG-SS desde una encuesta normalmente reciben un `QuestionnaireResponse` y luego derivan `Observation` por ítem para las reglas de elegibilidad.

## Códigos LOINC

El panel WG-SS es LOINC `90151-4`. Los códigos de ítem individuales de WG-SS, WG-ES y CFM están disponibles a través del CSV de publicación de LOINC (cuenta gratuita requerida en loinc.org), el servidor de terminología FHIR de LOINC (`https://fhir.loinc.org`), o la tabla de correspondencia LOINC publicada por el Washington Group.

Si no existe un código LOINC para un ítem determinado, los implementadores usan un `CodeSystem` local y documentan la laguna. No inventar códigos LOINC.

## Propiedades antropométricas y otras propiedades de salud

PublicSchema conserva un campo de resumen limitado:

- [`pregnancy_status`](/pregnancy_status/): el [vocabulario de estado de embarazo](/vocab/pregnancy-status/) referencia LOINC `82810-3` y la lista de respuestas `LL4129-4`. Su valor adicional `postpartum` no pertenece a esa lista y no debe copiarse como código de respuesta LOINC. El perfil FHIR receptor debe indicar sus reglas de codificación y observación. No se trata de una conversión conforme con IPS.

`AnthropometricProfile` y los campos detallados como `height`, `body_weight`, `muac`,
`stunting_status`, `wasting_status`, `underweight_status` y `acute_malnutrition_status`
fueron extraídos de PublicSchema. No tienen término PublicSchema actual ni ruta de
validación. Conserve las observaciones sanitarias detalladas en los recursos y perfiles
FHIR nativos elegidos, o use el esquema hermano con gobernanza independiente cuando
corresponda. Un resumen local `nutrition_status` no reconstruye las medidas, el
instrumento, la referencia de crecimiento, la fecha de efecto ni la procedencia
necesarias para una observación detallada. No se proporciona aquí una proyección sin
pérdida de ese resumen a resultados antropométricos.

## Véase también

- [Integración de registros con FHIR R5 nativo](/es/docs/fhir-registry-integration/): definiciones de medicamentos y directorios sanitarios, separados de las correspondencias R4 del funcionamiento descritas aquí.
- La versión en inglés de esta guía contiene los ejemplos JSON completos y la discusión detallada de IPS y perfiles nacionales.
- [Guía de interoperabilidad y correspondencia](/es/docs/interoperability-guide/)
- [Divulgación selectiva](/es/docs/selective-disclosure/)
