import { fmtPct, fmtRelative, fmtKg, hoursBetween, titleCase, fmtCompactUsd } from "./format";

describe("format helpers", () => {
  it("formats percentages and handles missing values", () => {
    expect(fmtPct(0.734, 1)).toBe("73.4%");
    expect(fmtPct(null)).toBe("n/a");
  });
  it("treats API timestamps as UTC", () => {
    expect(hoursBetween("2026-12-06T00:00:00", "2026-12-06T06:30:00")).toBe(6.5);
  });
  it("describes relative times in both directions", () => {
    expect(fmtRelative("2026-12-06T10:00:00", "2026-12-06T08:00:00")).toBe("in 2.0 h");
    expect(fmtRelative("2026-12-06T08:00:00", "2026-12-09T08:00:00")).toBe("3.0 d ago");
    expect(fmtRelative("2026-12-06T08:20:00", "2026-12-06T08:00:00")).toBe("in 20 min");
  });
  it("formats weights, money and labels", () => {
    expect(fmtKg(2500)).toBe("2.5 t");
    expect(fmtKg(4.25)).toBe("4.3 kg");
    expect(fmtCompactUsd(283100)).toBe("$283.1K");
    expect(titleCase("out_for_delivery")).toBe("Out For Delivery");
  });
});
