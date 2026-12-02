"""RDF publications for the catalogue and its record validation shapes."""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_LINKML_COMPOSITE = ROOT / "schema" / "publicschema.yaml"
DEFAULT_CONTEXT_URL = "https://publicschema.org/ctx/draft.jsonld"


def _require_composite(composite: Path = DEFAULT_LINKML_COMPOSITE) -> Path:
    """Ensure the LinkML composite schema exists before invoking a generator."""
    if not composite.exists():
        raise FileNotFoundError(
            f"LinkML composite not found at {composite}."
        )
    return composite.resolve()


def generate_owl_graph(composite: Path = DEFAULT_LINKML_COMPOSITE):
    """Project native OWL terms and SKOS terminology from the selected composite."""
    from linkml_runtime.utils.schemaview import SchemaView

    from build.public_vocabulary_graph import vocabulary_graph

    return vocabulary_graph(SchemaView(str(_require_composite(composite))))


def write_turtle(
    output_path: Path,
    composite: Path = DEFAULT_LINKML_COMPOSITE,
    graph=None,
) -> Path:
    """Write the published ontology and terminology as Turtle.

    ``graph`` reuses an already generated OWL graph; ``composite`` is then unused.
    """
    if graph is None:
        graph = generate_owl_graph(composite)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(graph.serialize(format="turtle"), encoding="utf-8")
    return output_path


def write_shacl(
    output_path: Path,
    composite: Path = DEFAULT_LINKML_COMPOSITE,
    *,
    closed: bool = True,
) -> Path:
    """Generate LinkML constraints for the record classes in the public catalogue."""
    from linkml.generators.shaclgen import ShaclGenerator
    from linkml_runtime.utils.schemaview import SchemaView
    from rdflib import BNode, Literal
    from rdflib.collection import Collection
    from rdflib.namespace import RDF, SH, XSD

    from build.public_vocabulary_graph import (
        DECIMAL_DATATYPES,
        enum_vocabulary,
        is_json_slot,
        public_classes,
        term_uri,
    )

    class PublicShapeView(SchemaView):
        def all_classes(self, ordered_by=None, imports=True):
            # With exclude_imports, LinkML enumerates its root classes for shape
            # emission, then uses the complete view to resolve ranges and parents.
            if imports:
                return super().all_classes(ordered_by, imports=True)
            return self.ordered(self.shape_roots, ordered_by)

    class PublicCodeShaclGenerator(ShaclGenerator):
        def as_graph(self):
            view = PublicShapeView(self.schemaview.schema)
            classes = public_classes(view)
            view.shape_roots = {cls.name: cls for cls in classes}
            self.schemaview = view
            graph = super().as_graph()

            for cls in classes:
                json_paths = {
                    term_uri(self.schemaview, slot)
                    for slot in self.schemaview.class_induced_slots(cls.name)
                    if is_json_slot(slot)
                }
                for prop in graph.objects(term_uri(self.schemaview, cls), SH.property):
                    if graph.value(prop, SH.path) in json_paths:
                        graph.set((prop, SH.datatype, RDF.JSON))
            # The public context leaves decimal fields uncoerced, because
            # JSON-LD writes a fractional number as a double lexical form.
            # Accept the datatypes a JSON number becomes, plus explicit decimals.
            for property_shape in list(graph.subjects(SH.datatype, XSD.decimal)):
                graph.remove((property_shape, SH.datatype, XSD.decimal))
                alternatives = []
                for datatype in DECIMAL_DATATYPES:
                    alternative = BNode()
                    graph.add((alternative, SH.datatype, datatype))
                    alternatives.append(alternative)
                node = BNode()
                Collection(graph, node, alternatives)
                graph.add((property_shape, SH["or"], node))
            # A value type is written inline, often without a type, so check
            # the value against the value type's shape rather than its class.
            for cls in classes:
                annotation = cls.annotations.get("inline_only")
                if annotation is None or annotation.value is not True:
                    continue
                class_uri = term_uri(self.schemaview, cls)
                for property_shape in list(graph.subjects(SH["class"], class_uri)):
                    graph.remove((property_shape, SH["class"], class_uri))
                    graph.add((property_shape, SH.node, class_uri))
            return graph

        def _add_type(self, emit, name):
            # Handle both direct ranges and URI alternatives inside sh:or.
            if name == "uri":
                emit(SH.nodeKind, SH.IRI)
            else:
                super()._add_type(emit, name)

        def _add_enum(self, graph, emit, enum_name):
            enum = self.schemaview.get_enum(enum_name)
            # Reuse the reader's restoration of migrated codes, rather than
            # confusing external standard_code annotations with public codes.
            _, vocabulary = enum_vocabulary(enum)
            emit(SH.datatype, XSD.string)
            self._and_equals_string(graph, emit, [str(value["code"]) for value in vocabulary["values"]])

        def _and_equals_string(self, graph, emit, values):
            # RDF 1.1 treats plain strings and explicit xsd:string as the same
            # value. RDFLib/pySHACL distinguish the terms when evaluating sh:in.
            literals = [literal for text in values
                        for literal in (Literal(text), Literal(text, datatype=XSD.string))]
            node = BNode()
            Collection(graph, node, literals)
            emit(SH["in"], node)

    generator = PublicCodeShaclGenerator(
        str(_require_composite(composite)), closed=closed, exclude_imports=True,
    )
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(generator.serialize(), encoding="utf-8")
    return output_path


def write_full_jsonld(
    output_path: Path,
    context_url: str = DEFAULT_CONTEXT_URL,
    composite: Path = DEFAULT_LINKML_COMPOSITE,
    graph=None,
) -> Path:
    """Generate the full vocabulary JSON-LD ``@graph`` document.

    Expanded IRIs keep the graph intact when it references the hosted record
    context. A supplied graph is shared with the Turtle writer.
    """
    g = graph if graph is not None else generate_owl_graph(composite)

    # The public context describes instance fields, not every namespace
    # in the OWL vocabulary. Expanded IRIs need no serializer-only context.
    raw = g.serialize(format="json-ld", auto_compact=False)
    doc = json.loads(raw)
    if isinstance(doc, list):
        # Expanded JSON-LD is a bare graph array. Keep the public envelope.
        doc = {"@graph": doc}
    doc["@context"] = context_url

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(
        json.dumps(doc, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    return output_path
