import { resolve } from "node:path";

import { buildServer } from "./server.js";

const app = await buildServer({ storeRoot: resolve(process.cwd(), "tmp", "impact-review-app"), resetOnStart: true });

await app.listen({ host: "127.0.0.1", port: 4173 });
console.log("Impact Review API listening on http://127.0.0.1:4173");
