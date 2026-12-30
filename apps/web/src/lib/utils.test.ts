import { describe, expect, it } from "vitest";
import { classificationLabel, classTone, formatPct } from "./utils";

describe("frontend utils", () => {
  it("formats percentages accurately", () => {
    expect(formatPct(0.9531, 1)).toBe("95.3%");
    expect(formatPct(0, 1)).toBe("0.0%");
    expect(formatPct(null)).toBe("—");
  });

  it("maps clearance levels and tones", () => {
    expect(classificationLabel(0)).toBe("Public");
    expect(classificationLabel(3)).toBe("Restricted");
    expect(classTone("restricted")).toBe("rose");
    expect(classTone("public")).toBe("emerald");
  });
});
