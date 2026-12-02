# Extender PublicSchema

## Definir un perfil de intercambio

Parta de los datos que el destinatario necesita para una tarea concreta. Reutilice los términos que conservan el significado previsto. El perfil fija los campos obligatorios, los conjuntos de códigos, los límites del registro y las reglas de evidencia. Publique su definición y sus artefactos de validación con ejemplos válidos e inválidos.

Descargue el [archivo fuente LinkML](/linkml-source.zip), descomprímalo en `publicschema/` junto a su esquema y conserve su huella. El perfil LinkML de abajo especializa `PublicService`, exige el campo existente `name` y añade el campo local `intake_route`. Los atributos `class_uri` y `slot_uri` identifican los términos locales.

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

Use el esquema del perfil para validar JSON. Si también intercambia RDF, publique un contexto para expandir los términos locales y un grafo de formas que seleccione las clases acordadas. Al combinar formas SHACL cerradas que seleccionan el mismo nodo, cada forma aplica su propia lista de propiedades permitidas. Valide con las formas seleccionadas e incluya los nodos de destino tipados cuando las formas restrinjan un valor enlazado. [Importaciones de LinkML](https://linkml.io/linkml/schemas/imports.html), [formas SHACL cerradas](https://www.w3.org/TR/shacl/#ClosedConstraintComponent).

Use un nombre y un IRI distintos para cada declaración local. Refine un campo heredado con `slot_usage` en la clase local. Los generadores LinkML pueden rechazar la redefinición de un nombre importado. Use las herramientas nativas de LinkML para generar el perfil. El sitio de PublicSchema publica el catálogo de referencia.

## Mantener el ámbito de los códigos locales

Un campo como `enrollment_status` acepta cadenas de un conjunto acordado. La cadena `myorg:waitlisted` sigue siendo un valor literal en ese campo. Conserve un código sin correspondencia en un campo local de tipo `CodedValue` con `code_value` y `code_scheme`. También puede publicar un campo local cuyo vocabulario defina el perfil. Emita un código PublicSchema cuando una correspondencia revisada permita usarlo en el sentido del intercambio.

## Definir las extensiones de credenciales por separado

Los esquemas de credenciales en borrador permiten un conjunto explícito de declaraciones. Para divulgar más datos, defina un perfil de credencial, una lista de campos permitidos y un acuerdo con el verificador. Consulte la [guía de declaraciones y divulgación](/es/docs/selective-disclosure/).
