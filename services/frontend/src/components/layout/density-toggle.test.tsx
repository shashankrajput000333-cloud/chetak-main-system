import { describe, it, expect, beforeEach } from "vitest";
import { render, screen, fireEvent } from "@/test/utils/render";
import { DensityToggle } from "./density-toggle";
import { useUIStore } from "@/stores/uiStore";

describe("DensityToggle", () => {
  beforeEach(() => {
    useUIStore.setState({ density: "normal" });
  });

  it("should render three toggle options", () => {
    render(<DensityToggle />);
    expect(screen.getByTitle("Compact")).toBeInTheDocument();
    expect(screen.getByTitle("Normal")).toBeInTheDocument();
    expect(screen.getByTitle("Relaxed")).toBeInTheDocument();
  });

  it("should update density on click", () => {
    render(<DensityToggle />);
    fireEvent.click(screen.getByTitle("Compact"));
    expect(useUIStore.getState().density).toBe("compact");
  });
});
