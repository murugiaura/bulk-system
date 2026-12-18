import { describe, it, expect } from "vitest";
import { INTERVALS, niceAxis } from "./charts";

describe("niceAxis", () => {
  it.each([
    [560, 200, 800],
    [1200, 500, 2000],
    [40, 10, 40],
    [41, 20, 80],
    [3, 1, 4],
    [1, 1, 4],
    [0, 1, 4],
  ])("for a maximum of %i the step is %i and the top is %i", (max, step, top) => {
    expect(niceAxis(max)).toEqual({ step, top });
  });

  it("always gives whole-number steps and a top at least as high as the data", () => {
    for (let max = 0; max <= 5000; max++) {
      const { step, top } = niceAxis(max);
      expect(Number.isInteger(step)).toBe(true);
      expect(top).toBe(step * INTERVALS);
      expect(top).toBeGreaterThanOrEqual(max);
    }
  });
});