import context from "../../data/contexts/0.3.0.jsonld?raw";

export function GET() {
  return new Response(context, {
    headers: { "Content-Type": "application/ld+json" },
  });
}
