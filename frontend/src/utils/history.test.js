import { describe, it, expect } from "vitest";
import { formatCalendarDay } from "./history";

describe("formatCalendarDay", () => {
  // A plain date such as "2026-12-31" must never slide to the day before or after
  it.each([
    ["2026-12-15", "15"],
    ["2026-12-31", "31"],
  ])("shows the day number of %s", (isoDate, day) => {
    expect(formatCalendarDay(isoDate)).toMatch(new RegExp(day));
  });
});