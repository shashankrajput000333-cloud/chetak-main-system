import { describe, it, expect, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { HistorySlider, getTodayIST } from "../HistorySlider";

describe("HistorySlider", () => {
  it("renders date input with provided date", () => {
    render(<HistorySlider date="2026-03-24" onDateChange={vi.fn()} />);
    const input = screen.getByTestId("history-date-input") as HTMLInputElement;
    expect(input.value).toBe("2026-03-24");
  });

  it("renders prev and next buttons", () => {
    render(<HistorySlider date="2026-03-24" onDateChange={vi.fn()} />);
    expect(screen.getByTestId("history-prev")).toBeInTheDocument();
    expect(screen.getByTestId("history-next")).toBeInTheDocument();
  });

  it("calls onDateChange with previous day on prev click", async () => {
    const onChange = vi.fn();
    render(<HistorySlider date="2026-03-24" onDateChange={onChange} />);
    await userEvent.click(screen.getByTestId("history-prev"));
    expect(onChange).toHaveBeenCalledWith("2026-03-23");
  });

  it("calls onDateChange with next day on next click", async () => {
    const onChange = vi.fn();
    render(<HistorySlider date="2026-03-20" onDateChange={onChange} />);
    await userEvent.click(screen.getByTestId("history-next"));
    expect(onChange).toHaveBeenCalledWith("2026-03-21");
  });

  it("shows Today button when date is not today", () => {
    render(<HistorySlider date="2026-03-01" onDateChange={vi.fn()} />);
    expect(screen.getByTestId("history-today")).toBeInTheDocument();
  });

  it("does not show Today button when date is today", () => {
    const today = getTodayIST();
    render(<HistorySlider date={today} onDateChange={vi.fn()} />);
    expect(screen.queryByTestId("history-today")).not.toBeInTheDocument();
  });

  it("getTodayIST returns YYYY-MM-DD format", () => {
    const today = getTodayIST();
    expect(today).toMatch(/^\d{4}-\d{2}-\d{2}$/);
  });
});
