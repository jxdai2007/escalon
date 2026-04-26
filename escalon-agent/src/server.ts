import { Server } from "@modelcontextprotocol/sdk/server/index.js";
import { StdioServerTransport } from "@modelcontextprotocol/sdk/server/stdio.js";
import {
  CallToolRequestSchema,
  ListToolsRequestSchema,
} from "@modelcontextprotocol/sdk/types.js";
import type { AgentSpec } from "./spec-types.js";
import { run } from "./runtime.js";

export async function startServer(spec: AgentSpec): Promise<void> {
  const server = new Server(
    { name: spec.agent_id ?? "escalon-agent", version: "0.1.0" },
    { capabilities: { tools: {} } },
  );

  server.setRequestHandler(ListToolsRequestSchema, async () => ({
    tools: [
      {
        name: "run",
        description: "Execute the Escalon agent on the given input text",
        inputSchema: {
          type: "object",
          properties: {
            input: { type: "string", description: "Input text for the agent" },
          },
          required: ["input"],
        },
      },
    ],
  }));

  server.setRequestHandler(CallToolRequestSchema, async (req) => {
    if (req.params.name !== "run") {
      throw new Error(`Unknown tool: ${req.params.name}`);
    }
    const input = (req.params.arguments as { input: string }).input;
    const [output, trace] = await run(spec, input);
    return {
      content: [
        {
          type: "text",
          text: output,
        },
        {
          type: "text",
          text: JSON.stringify(trace),
        },
      ],
    };
  });

  const transport = new StdioServerTransport();
  await server.connect(transport);
}
