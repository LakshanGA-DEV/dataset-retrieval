import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { bytes, licenseLabel, number, plural } from "../format";
import { Bars, Histogram } from "./charts";
import { Relationships } from "./quality";
import { Popover, ScoreRing } from "./ui";
import type { Profile } from "../api";

describe("ScoreRing", () => {
  it("names what it measures", () => {
    render(<ScoreRing value={0.873} label="Suitability" />);
    expect(screen.getByRole("img", { name: "Suitability: 87%" })).toHaveTextContent("87%");
  });
  it("shows an unknown score as unknown, not as zero", () => {
    render(<ScoreRing value={null} label="Data quality" />);
    const ring = screen.getByRole("img", { name: "Data quality: not known" });
    expect(ring).toHaveTextContent("–");
    expect(ring.querySelector(".ring__value")).toBeNull();
  });
});

describe("Popover", () => {
  it("opens, and closes with Escape while returning the focus", async () => {
    const opened = vi.fn();
    render(<Popover label="Filters" trigger="Filters" onOpen={opened}>{() => <p>Inside</p>}</Popover>);
    const button = screen.getByRole("button", { name: "Filters" });
    await userEvent.click(button);
    expect(screen.getByText("Inside")).toBeVisible();
    expect(opened).toHaveBeenCalledOnce();
    await userEvent.keyboard("{Escape}");
    expect(screen.queryByText("Inside")).toBeNull();
    expect(button).toHaveFocus();
  });
});

describe("charts", () => {
  it("describe their data in text", () => {
    render(<Histogram name="age" data={[{ from: 0, to: 10, count: 4 }, { from: 10, to: 20, count: 9 }]} />);
    expect(screen.getByRole("figure", { name: /age from 0 to 20, highest bar 9 rows/ })).toBeInTheDocument();
  });
  it("show counts and shares", () => {
    render(<Bars unit="Rows" total={200} data={[{ label: "yes", value: 50 }]} />);
    expect(screen.getByRole("row", { name: /yes.*50\s*25\.0%/ })).toBeInTheDocument();
  });
});

describe("Relationships", () => {
  const profile = (extra: object) => ({ sha256: "x", target_column: "survived", relations: { rows: 90, sampled: false, left_out: 1,
    columns: ["age", "survived", "alive", "empty"], values: [[null, 0.2, 0.3, null], [0.2, null, 0.99, null], [0.3, 0.99, null, null], [null, null, null, null]] }, ...extra }) as unknown as Profile;
  it("starts with the column to predict and warns about a column that repeats it", () => {
    render(<Relationships profile={profile({})} />);
    expect(screen.getByRole("combobox", { name: "Column (the one to predict)" })).toHaveValue("survived");
    expect(screen.getByText(/alive almost repeats “survived”/)).toBeInTheDocument();
    expect(screen.getByText(/One column is left out/)).toBeInTheDocument();
  });
  it("starts with the strongest relation when the target is unknown", async () => {
    render(<Relationships profile={profile({ target_column: null })} />);
    expect(screen.getByRole("combobox", { name: "Column" })).toHaveValue("survived");
    await userEvent.selectOptions(screen.getByRole("combobox"), "empty");
    expect(screen.getByText(/too few complete rows/)).toBeInTheDocument();
  });
  it("shows nothing for an inspection made before relations existed", () => {
    const { container } = render(<Relationships profile={profile({ relations: undefined })} />);
    expect(container).toBeEmptyDOMElement();
  });
});

describe("formatting", () => {
  it("never presents missing information as a fact", () => {
    expect(licenseLabel({ name: null, category: "unknown" })).toBe("Licence not stated");
    expect(licenseLabel({ name: "CC BY 4.0", category: "attribution" })).toBe("Open (CC BY 4.0)");
    expect(licenseLabel({ name: "CC BY-NC 4.0", category: "non_commercial" })).toBe("Non-commercial (CC BY-NC 4.0)");
    expect(bytes(null)).toBe("Size not published");
  });
  it("formats numbers", () => {
    expect(number(20640)).toBe("20,640");
    expect(bytes(1_500_000)).toBe("1.5 MB");
    expect(plural(1, "match", "matches")).toBe("1 match");
  });
});
