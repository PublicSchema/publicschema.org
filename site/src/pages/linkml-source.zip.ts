import { existsSync, readFileSync } from "node:fs";
import { resolve } from "node:path";

export function GET() {
  const path = resolve(process.cwd(), "../dist/linkml-source.zip");
  if (!existsSync(path)) return new Response(null, { status: 404 });
  return new Response(new Uint8Array(readFileSync(path)), {
    headers: {
      "Content-Type": "application/zip",
      "Content-Disposition": 'attachment; filename="linkml-source.zip"',
    },
  });
}
