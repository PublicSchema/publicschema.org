import { loadVocabulary } from '../data/vocabulary';
import { docs } from '../data/docs';
import { handbook } from '../data/handbook';

export function GET() {
  const vocab = loadVocabulary();
  const concepts = Object.values(vocab.concepts);
  const properties = Object.values(vocab.properties);
  const vocabularies = Object.entries(vocab.vocabularies);

  const lines: string[] = [];

  lines.push('# PublicSchema');
  lines.push('');
  lines.push('> An open draft reference model for government registries and public services.');
  lines.push('');
  lines.push('PublicSchema defines concepts such as Person, Household and Enrollment, plus properties and controlled code lists. Published crosswalks document the system version, direction, match quality and caveats where evidence is available.');
  lines.push('');
  lines.push('Adopters select terms for a specific exchange. A versioned profile defines the required fields, allowed codes and validation rules. Draft credential examples illustrate selected claims.');
  lines.push('');

  lines.push('## Concepts');
  lines.push('');
  for (const c of concepts) {
    lines.push(`- [${c.id}](https://publicschema.org${c.path}): ${c.definition.en}`);
  }
  lines.push('');

  lines.push('## Properties');
  lines.push('');
  for (const p of properties) {
    lines.push(`- [${p.id}](https://publicschema.org${p.path}): ${p.definition.en}`);
  }
  lines.push('');

  lines.push('## Vocabularies');
  lines.push('');
  for (const [key, v] of vocabularies) {
    lines.push(`- [${v.id}](https://publicschema.org/vocab/${key}): ${v.definition.en}`);
  }
  lines.push('');

  lines.push('## Documentation');
  lines.push('');
  for (const [slug, doc] of Object.entries(docs)) {
    lines.push(`- [${doc.title.en}](https://publicschema.org/docs/${slug}/): ${doc.description.en}`);
  }
  lines.push('');

  lines.push('## Handbook');
  lines.push('');
  for (const [slug, page] of Object.entries(handbook)) {
    lines.push(`- [${page.title}](https://publicschema.org/handbook/${slug}/): ${page.description}`);
  }
  lines.push('');

  lines.push('## Full content');
  lines.push('');
  lines.push('- [llms-full.txt](https://publicschema.org/llms-full.txt): Complete definitions for all concepts, properties, and vocabularies');
  lines.push('');

  return new Response(lines.join('\n'), {
    headers: { 'Content-Type': 'text/plain; charset=utf-8' },
  });
}
