import { describe, it, expect } from "vitest";
import { normalizeKenyanPhone } from "./phone";

describe("normalizeKenyanPhone", () => {
  it.each([
    "0712345678",
    "254712345678",
    "+254712345678",
    "+254 712 345 678",
    "0712-345-678",
    "712345678",
  ])("accepts %s", (input) => {
    expect(normalizeKenyanPhone(input)).toBe("+254712345678");
  });

  it("accepts numbers that start with 01", () => {
    expect(normalizeKenyanPhone("0112345678")).toBe("+254112345678");
  });

  it.each(["", "12345", "0812345678", "07123456789", "abc", "+255712345678"])(
    "rejects %j",
    (input) => {
      expect(normalizeKenyanPhone(input)).toBeNull();
    }
  );
});