import { assert, describe, it } from "@effect/vitest";
import { pinOffsets, pinStyle } from "@/components/ui/table";

describe("pinOffsets", () => {
  it("sets each pinned column at the sum of the widths before it", () => {
    assert.deepEqual(pinOffsets(["5.5rem", "3rem", "4rem", "3.5rem"]), ["0px", "5.5rem", "8.5rem", "12.5rem"]);
  });

  it("adds widths of mixed units with calc rather than guessing", () => {
    assert.deepEqual(pinOffsets(["6rem", "40px", "3rem"]), ["0px", "6rem", "calc(6rem + 40px)"]);
  });

  it("pins nothing for no columns", () => {
    assert.deepEqual(pinOffsets([]), []);
  });
});

describe("pinStyle", () => {
  it("holds a pinned column at its offset and its declared width", () => {
    assert.deepEqual(pinStyle(["5.5rem", "3rem"], 1), { left: "5.5rem", width: "3rem", minWidth: "3rem" });
  });
});
