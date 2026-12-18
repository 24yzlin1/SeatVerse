// Minimal safe Markdown parser for AI chat replies. It returns a token tree
// rendered by Svelte elements, so untrusted model text never reaches `{@html}`.

export type MarkdownInline =
  | { type: "text"; text: string }
  | { type: "break" }
  | { type: "code"; text: string }
  | { type: "strong"; children: MarkdownInline[] }
  | { type: "emphasis"; children: MarkdownInline[] }
  | { type: "strikethrough"; children: MarkdownInline[] }
  | { type: "link"; href: string; children: MarkdownInline[] };

export type MarkdownBlock =
  | { type: "paragraph"; children: MarkdownInline[] }
  | {
      type: "heading";
      level: 1 | 2 | 3 | 4 | 5 | 6;
      children: MarkdownInline[];
    }
  | { type: "codeBlock"; language: string; text: string }
  | { type: "blockquote"; children: MarkdownBlock[] }
  | {
      type: "list";
      ordered: boolean;
      start: number;
      items: MarkdownInline[][];
    }
  | { type: "thematicBreak" }
  | {
      type: "table";
      header: MarkdownInline[][];
      rows: MarkdownInline[][][];
    };

const FENCE_PATTERN = /^ {0,3}(`{3,}|~{3,})[ \t]*(.*)$/;
const HEADING_PATTERN = /^ {0,3}(#{1,6})[ \t]+(.*)$/;
const THEMATIC_BREAK_PATTERN =
  /^ {0,3}(?:(?:\*[ \t]*){3,}|(?:-[ \t]*){3,}|(?:_[ \t]*){3,})$/;
const BLOCKQUOTE_PATTERN = /^ {0,3}>/;
const UNORDERED_LIST_PATTERN = /^ {0,3}[-*+][ \t]+(.*)$/;
const ORDERED_LIST_PATTERN = /^ {0,3}(\d{1,9})[.)][ \t]+(.*)$/;
const ESCAPABLE_CHARACTERS = new Set([
  "\\",
  "`",
  "*",
  "_",
  "{",
  "}",
  "[",
  "]",
  "(",
  ")",
  "#",
  "+",
  "-",
  ".",
  "!",
  "~",
  "|",
  ">",
]);

function isClosingFence(
  line: string,
  fenceCharacter: string,
  fenceLength: number,
): boolean {
  const trimmed = line.trim();
  if (!trimmed.startsWith(fenceCharacter.repeat(fenceLength))) {
    return false;
  }
  return Array.from(trimmed.slice(fenceLength)).every(
    (character) =>
      character === fenceCharacter || character.trim().length === 0,
  );
}

function isTableDelimiter(line: string): boolean {
  const trimmed = line.trim();
  if (trimmed.length === 0) {
    return false;
  }
  return trimmed
    .replace(/^\|/, "")
    .replace(/\|$/, "")
    .split("|")
    .every((cell) => /^\s*:?-{3,}:?\s*$/.test(cell));
}

function parseTableRow(line: string): string[] {
  const trimmed = line.trim().replace(/^\|/, "").replace(/\|$/, "");
  return trimmed
    .split(/(?<!\\)\|/)
    .map((cell) => cell.trim().replace(/\\\|/g, "|"));
}

function tableAt(
  lines: readonly string[],
  start: number,
): { block: MarkdownBlock; nextIndex: number } | null {
  const headerLine = lines[start] ?? "";
  const delimiterLine = lines[start + 1] ?? "";
  if (!headerLine.includes("|") || !isTableDelimiter(delimiterLine)) {
    return null;
  }
  const headerCells = parseTableRow(headerLine);
  const header = headerCells.map((cell) => parseInline(cell));
  const rows: MarkdownInline[][][] = [];
  let index = start + 2;
  while (index < lines.length) {
    const rowLine = lines[index] ?? "";
    if (rowLine.trim().length === 0 || !rowLine.includes("|")) {
      break;
    }
    if (
      FENCE_PATTERN.test(rowLine) ||
      HEADING_PATTERN.test(rowLine) ||
      BLOCKQUOTE_PATTERN.test(rowLine)
    ) {
      break;
    }
    const cells = parseTableRow(rowLine);
    rows.push(
      headerCells.map((_, cellIndex) => parseInline(cells[cellIndex] ?? "")),
    );
    index += 1;
  }
  return {
    block: {
      type: "table",
      header,
      rows,
    },
    nextIndex: index,
  };
}

function parseList(
  lines: readonly string[],
  start: number,
  ordered: boolean,
  startNumber: number,
  itemPattern: RegExp,
  readItem: (match: RegExpExecArray) => string,
): { block: MarkdownBlock; nextIndex: number } {
  const items: MarkdownInline[][] = [];
  let index = start;
  while (index < lines.length) {
    const line = lines[index] ?? "";
    const match = itemPattern.exec(line);
    if (!match) {
      break;
    }
    const itemLines: string[] = [readItem(match)];
    index += 1;
    while (index < lines.length) {
      const continuation = lines[index] ?? "";
      if (continuation.trim().length === 0) {
        break;
      }
      if (itemPattern.test(continuation)) {
        break;
      }
      if (/^ {2,}/.test(continuation)) {
        itemLines.push(continuation.trim());
        index += 1;
        continue;
      }
      break;
    }
    items.push(parseInline(itemLines.join("\n")));
  }
  return {
    block: {
      type: "list",
      ordered,
      start: startNumber,
      items,
    },
    nextIndex: index,
  };
}

function parseListAt(
  lines: readonly string[],
  start: number,
): { block: MarkdownBlock; nextIndex: number } | null {
  const firstLine = lines[start] ?? "";
  const orderedMatch = ORDERED_LIST_PATTERN.exec(firstLine);
  if (orderedMatch) {
    return parseList(
      lines,
      start,
      true,
      Number(orderedMatch[1]),
      ORDERED_LIST_PATTERN,
      (match) => match[2] ?? "",
    );
  }
  if (UNORDERED_LIST_PATTERN.test(firstLine)) {
    return parseList(
      lines,
      start,
      false,
      1,
      UNORDERED_LIST_PATTERN,
      (match) => match[1] ?? "",
    );
  }
  return null;
}

function blockStartAt(lines: readonly string[], index: number): boolean {
  const line = lines[index] ?? "";
  if (
    FENCE_PATTERN.test(line) ||
    HEADING_PATTERN.test(line) ||
    THEMATIC_BREAK_PATTERN.test(line) ||
    BLOCKQUOTE_PATTERN.test(line) ||
    UNORDERED_LIST_PATTERN.test(line) ||
    ORDERED_LIST_PATTERN.test(line)
  ) {
    return true;
  }
  return line.includes("|") && isTableDelimiter(lines[index + 1] ?? "");
}

function parseBlocks(lines: readonly string[]): MarkdownBlock[] {
  const blocks: MarkdownBlock[] = [];
  let index = 0;

  while (index < lines.length) {
    const line = lines[index] ?? "";
    if (line.trim().length === 0) {
      index += 1;
      continue;
    }

    const fenceMatch = FENCE_PATTERN.exec(line);
    if (fenceMatch) {
      const marker = fenceMatch[1] ?? "```";
      const fenceCharacter = marker.charAt(0);
      const fenceLength = marker.length;
      const language = (fenceMatch[2] ?? "").trim().split(/\s+/)[0] ?? "";
      const codeLines: string[] = [];
      index += 1;
      while (index < lines.length) {
        const current = lines[index] ?? "";
        if (isClosingFence(current, fenceCharacter, fenceLength)) {
          index += 1;
          break;
        }
        codeLines.push(current);
        index += 1;
      }
      blocks.push({
        type: "codeBlock",
        language,
        text: codeLines.join("\n"),
      });
      continue;
    }

    const headingMatch = HEADING_PATTERN.exec(line);
    if (headingMatch) {
      const level = (headingMatch[1] ?? "#").length as 1 | 2 | 3 | 4 | 5 | 6;
      const headingText = (headingMatch[2] ?? "")
        .replace(/[ \t]+#+[ \t]*$/, "")
        .trim();
      blocks.push({
        type: "heading",
        level,
        children: parseInline(headingText),
      });
      index += 1;
      continue;
    }

    if (THEMATIC_BREAK_PATTERN.test(line)) {
      blocks.push({ type: "thematicBreak" });
      index += 1;
      continue;
    }

    if (BLOCKQUOTE_PATTERN.test(line)) {
      const quoteLines: string[] = [];
      while (
        index < lines.length &&
        BLOCKQUOTE_PATTERN.test(lines[index] ?? "")
      ) {
        quoteLines.push((lines[index] ?? "").replace(/^ {0,3}> ?/, ""));
        index += 1;
      }
      blocks.push({
        type: "blockquote",
        children: parseBlocks(quoteLines),
      });
      continue;
    }

    const listBlock = parseListAt(lines, index);
    if (listBlock) {
      blocks.push(listBlock.block);
      index = listBlock.nextIndex;
      continue;
    }

    const tableBlock = tableAt(lines, index);
    if (tableBlock) {
      blocks.push(tableBlock.block);
      index = tableBlock.nextIndex;
      continue;
    }

    const paragraphLines: string[] = [];
    while (index < lines.length) {
      const current = lines[index] ?? "";
      if (current.trim().length === 0) {
        break;
      }
      if (paragraphLines.length > 0 && blockStartAt(lines, index)) {
        break;
      }
      paragraphLines.push(current.trim());
      index += 1;
    }
    blocks.push({
      type: "paragraph",
      children: parseInline(paragraphLines.join("\n")),
    });
  }

  return blocks;
}

function pushText(nodes: MarkdownInline[], text: string): void {
  if (text.length === 0) {
    return;
  }
  const last = nodes[nodes.length - 1];
  if (last?.type === "text") {
    nodes[nodes.length - 1] = { type: "text", text: last.text + text };
    return;
  }
  nodes.push({ type: "text", text });
}

function canOpenEmphasis(
  source: string,
  index: number,
  marker: string,
): boolean {
  const next = source.charAt(index + 1);
  if (next.length === 0 || /\s/.test(next) || next === marker) {
    return false;
  }
  if (marker === "_") {
    const previous = source.charAt(index - 1);
    if (previous.length > 0 && /[A-Za-z0-9]/.test(previous)) {
      return false;
    }
  }
  return true;
}

function findEmphasisClose(
  source: string,
  from: number,
  marker: string,
): number {
  for (let index = from; index < source.length; index += 1) {
    if (source.charAt(index) !== marker) {
      continue;
    }
    if (
      source.charAt(index - 1) === marker ||
      source.charAt(index + 1) === marker
    ) {
      continue;
    }
    if (index === from || /\s/.test(source.charAt(index - 1))) {
      continue;
    }
    if (marker === "_" && /[A-Za-z0-9]/.test(source.charAt(index + 1))) {
      continue;
    }
    return index;
  }
  return -1;
}

function isSafeHref(href: string): boolean {
  return /^(?:https?:\/\/|mailto:)/i.test(href);
}

export function parseInline(source: string): MarkdownInline[] {
  const nodes: MarkdownInline[] = [];
  let index = 0;

  while (index < source.length) {
    const character = source.charAt(index);

    if (character === "\\" && index + 1 < source.length) {
      const escaped = source.charAt(index + 1);
      if (ESCAPABLE_CHARACTERS.has(escaped)) {
        pushText(nodes, escaped);
        index += 2;
        continue;
      }
    }

    if (character === "\n") {
      nodes.push({ type: "break" });
      index += 1;
      continue;
    }

    if (character === "`") {
      let markerLength = 1;
      while (source.charAt(index + markerLength) === "`") {
        markerLength += 1;
      }
      const marker = "`".repeat(markerLength);
      const closeIndex = source.indexOf(marker, index + markerLength);
      if (closeIndex !== -1) {
        let code = source.slice(index + markerLength, closeIndex);
        if (
          code.length >= 2 &&
          code.startsWith(" ") &&
          code.endsWith(" ") &&
          code.trim().length > 0
        ) {
          code = code.slice(1, -1);
        }
        nodes.push({ type: "code", text: code });
        index = closeIndex + markerLength;
        continue;
      }
    }

    if (source.startsWith("***", index) || source.startsWith("___", index)) {
      const marker = source.slice(index, index + 3);
      const closeIndex = source.indexOf(marker, index + 3);
      if (closeIndex > index + 3) {
        nodes.push({
          type: "strong",
          children: [
            {
              type: "emphasis",
              children: parseInline(source.slice(index + 3, closeIndex)),
            },
          ],
        });
        index = closeIndex + 3;
        continue;
      }
    }

    if (source.startsWith("**", index) || source.startsWith("__", index)) {
      const marker = source.slice(index, index + 2);
      const closeIndex = source.indexOf(marker, index + 2);
      if (closeIndex > index + 2) {
        nodes.push({
          type: "strong",
          children: parseInline(source.slice(index + 2, closeIndex)),
        });
        index = closeIndex + 2;
        continue;
      }
    }

    if (source.startsWith("~~", index)) {
      const closeIndex = source.indexOf("~~", index + 2);
      if (closeIndex > index + 2) {
        nodes.push({
          type: "strikethrough",
          children: parseInline(source.slice(index + 2, closeIndex)),
        });
        index = closeIndex + 2;
        continue;
      }
    }

    if (character === "*" || character === "_") {
      if (canOpenEmphasis(source, index, character)) {
        const closeIndex = findEmphasisClose(source, index + 1, character);
        if (closeIndex !== -1) {
          nodes.push({
            type: "emphasis",
            children: parseInline(source.slice(index + 1, closeIndex)),
          });
          index = closeIndex + 1;
          continue;
        }
      }
    }

    if (character === "[") {
      const linkMatch = /^\[([^\]]*)\]\(([^)\s]+)(?:\s+"[^"]*")?\)/.exec(
        source.slice(index),
      );
      if (linkMatch) {
        const label = linkMatch[1] ?? "";
        const href = (linkMatch[2] ?? "").trim();
        if (isSafeHref(href)) {
          nodes.push({
            type: "link",
            href,
            children: parseInline(label.length > 0 ? label : href),
          });
          index += linkMatch[0].length;
          continue;
        }
      }
    }

    if (character === "h" || character === "H") {
      const urlMatch = /^https?:\/\/[^\s<>()]+/i.exec(source.slice(index));
      if (urlMatch) {
        let url = urlMatch[0];
        const trailingMatch = /[.,;:!?，。；：！？]+$/.exec(url);
        if (trailingMatch) {
          url = url.slice(0, url.length - trailingMatch[0].length);
        }
        if (url.length > 0 && isSafeHref(url)) {
          nodes.push({
            type: "link",
            href: url,
            children: [{ type: "text", text: url }],
          });
          index += url.length;
          continue;
        }
      }
    }

    pushText(nodes, character);
    index += 1;
  }

  return nodes;
}

export function parseMarkdown(source: string): MarkdownBlock[] {
  return parseBlocks(source.replace(/\r\n?/g, "\n").split("\n"));
}
