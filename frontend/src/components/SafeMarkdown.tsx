import type { ReactNode } from "react";

function renderInline(source: string): ReactNode {
  const nodes: ReactNode[] = [];
  const pattern =
    /\[([^\]]+)\]\((https?:\/\/[^)\s]+)\)|\*\*([^*]+)\*\*|`([^`]+)`/g;
  let cursor = 0;
  let match: RegExpExecArray | null;
  while ((match = pattern.exec(source))) {
    if (match.index > cursor) {
      nodes.push(<span key={`t-${cursor}`}>{source.slice(cursor, match.index)}</span>);
    }
    if (match[1] && match[2]) {
      nodes.push(
        <a key={`a-${match.index}`} href={match[2]} target="_blank" rel="noreferrer">
          {match[1]}
        </a>,
      );
    } else if (match[3]) {
      nodes.push(<strong key={`b-${match.index}`}>{match[3]}</strong>);
    } else if (match[4]) {
      nodes.push(<code key={`c-${match.index}`}>{match[4]}</code>);
    }
    cursor = match.index + match[0].length;
  }
  if (cursor < source.length) {
    nodes.push(<span key={`t-${cursor}`}>{source.slice(cursor)}</span>);
  }
  return nodes.length ? nodes : source;
}

export function SafeMarkdown({ source }: { source: string }) {
  const lines = source.split("\n");
  const blocks: ReactNode[] = [];
  let listItems: ReactNode[] = [];

  const flushList = (key: string) => {
    if (listItems.length > 0) {
      blocks.push(<ul key={key}>{listItems}</ul>);
      listItems = [];
    }
  };

  lines.forEach((raw, idx) => {
    const trimmed = raw.trim();
    if (/^[-*]\s+/.test(trimmed)) {
      listItems.push(<li key={`li-${idx}`}>{renderInline(trimmed.replace(/^[-*]\s+/, ""))}</li>);
      return;
    }
    flushList(`ul-${idx}`);
    if (!trimmed) return;
    if (trimmed.startsWith("### ")) {
      blocks.push(<h4 key={`h4-${idx}`}>{renderInline(trimmed.slice(4))}</h4>);
    } else if (trimmed.startsWith("## ")) {
      blocks.push(<h3 key={`h3-${idx}`}>{renderInline(trimmed.slice(3))}</h3>);
    } else if (trimmed.startsWith("# ")) {
      blocks.push(<h2 key={`h2-${idx}`}>{renderInline(trimmed.slice(2))}</h2>);
    } else {
      blocks.push(<p key={`p-${idx}`}>{renderInline(raw)}</p>);
    }
  });
  flushList("ul-end");

  return <div className="safe-markdown">{blocks}</div>;
}
