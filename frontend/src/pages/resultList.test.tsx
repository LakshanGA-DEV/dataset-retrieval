import { describe, expect, it } from "vitest";
import type { Result } from "../api";
import { apply, NO_FILTERS } from "./resultList";

const make = (rank: number, overall: number, rows: number | null, extra: object = {}): Result => ({
  rank, duplicates: [], explanation: {} as Result["explanation"],
  evaluation: { overall, relevance: overall, quality: null, evidence: 1, rank_score: 1, task_compatibility: null, version: "t", dimensions: [] },
  dataset: { id: String(rank), name: `d${rank}`, provider: "uci", modalities: ["tabular"], rows, updated_at: null, access: "direct",
    inspection: "metadata_only", license: { name: null, category: "unknown", url: null }, ...extra } as Result["dataset"],
});
const ids = (list: Result[]) => list.map((r) => r.rank);

describe("sorting and filtering results", () => {
  const all = [make(1, 0.7, null), make(2, 0.9, 10), make(3, 0.8, 500, { provider: "kaggle", inspection: "full" })];
  it("keeps the ranked order for the best match", () => expect(ids(apply(all, NO_FILTERS, "best"))).toEqual([1, 2, 3]));
  it("sorts by the visible score", () => expect(ids(apply(all, NO_FILTERS, "suitability"))).toEqual([2, 3, 1]));
  it("puts unknown values last instead of treating them as zero", () => expect(ids(apply(all, NO_FILTERS, "rows"))).toEqual([3, 2, 1]));
  it("combines filters", () => {
    expect(ids(apply(all, { ...NO_FILTERS, minimum: "0.7", inspected: true }, "best"))).toEqual([3]);
    expect(ids(apply(all, { ...NO_FILTERS, provider: "uci", minimum: "0.85" }, "best"))).toEqual([2]);
  });
});
