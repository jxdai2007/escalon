export function parseBlankSeparated(text: string): string[] {
  return text
    .split(/\n\s*\n/)
    .map((s) => s.trim())
    .filter((s) => s.length > 0);
}

export function joinBlankSeparated(items: string[]): string {
  return items.join("\n\n");
}
