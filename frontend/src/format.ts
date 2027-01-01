import type { ReplyStats } from "@/types";

export function formatDuration(seconds: number): string {
  const total = Math.round(seconds);
  if (total < 1) return "under 1s";
  if (total < 60) return `${total}s`;
  return `${Math.floor(total / 60)}m ${String(total % 60).padStart(2, "0")}s`;
}

export function formatTokens(count: number): string {
  return `${count.toLocaleString()} token${count === 1 ? "" : "s"}`;
}

/** For example "3m 07s · 1,332 tokens · 7.3 tokens/s · 2 tools used". */
export function formatStats(stats: ReplyStats): string {
  const parts = [formatDuration(stats.seconds)];
  if (stats.tokens > 0) parts.push(formatTokens(stats.tokens));
  if (stats.tokens_per_second) parts.push(`${stats.tokens_per_second} tokens/s`);
  const tools = stats.tools.length;
  if (tools > 0) parts.push(`${tools} tool${tools === 1 ? "" : "s"} used`);
  return parts.join(" · ");
}
