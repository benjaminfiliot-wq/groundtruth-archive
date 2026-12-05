import { readFile } from "node:fs/promises";
import { apiUrl } from "./gt-config.ts";

const filename = process.argv[2];
const source = await readFile(filename, "utf8");
process.stdout.write(source.replace(
  'import { apiUrl } from "./gt-config.ts";',
  () => `const apiUrl = ${JSON.stringify(apiUrl)};`,
));
