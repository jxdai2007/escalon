#!/usr/bin/env node
import { readFileSync } from "node:fs";
import { startServer } from "../src/server.js";
import type { AgentSpec } from "../src/spec-types.js";

const specPath = process.argv[2];
if (!specPath) {
  console.error("Usage: escalon-agent <agent-spec.json>");
  process.exit(1);
}

const spec: AgentSpec = JSON.parse(readFileSync(specPath, "utf8"));
await startServer(spec);
