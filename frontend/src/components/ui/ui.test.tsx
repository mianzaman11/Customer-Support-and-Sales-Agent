import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { Badge, Modal, Pagination, UsageBar } from "./index";

describe("ui components", () => {
  it("shows status with fill weight instead of colour", () => {
    render(<><Badge value="hot" /><Badge value="warm" /><Badge value="cold" /></>);
    expect(screen.getByText("Hot")).toHaveClass("badge-strong");
    expect(screen.getByText("Warm")).toHaveClass("badge-medium");
    expect(screen.getByText("Cold")).toHaveClass("badge-quiet");
  });

  it("pages forward and back", () => {
    const onChange = vi.fn();
    render(<Pagination total={45} limit={20} offset={20} onChange={onChange} />);
    expect(screen.getByText("Page 2 of 3")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Next" }));
    expect(onChange).toHaveBeenCalledWith(40);
    fireEvent.click(screen.getByRole("button", { name: "Previous" }));
    expect(onChange).toHaveBeenCalledWith(0);
  });

  it("closes a modal with Escape", () => {
    const onClose = vi.fn();
    render(<Modal title="Confirm" open onClose={onClose}><p>Body</p></Modal>);
    expect(screen.getByRole("dialog", { name: "Confirm" })).toBeInTheDocument();
    fireEvent.keyDown(window, { key: "Escape" });
    expect(onClose).toHaveBeenCalled();
  });

  it("labels unlimited usage", () => {
    render(<UsageBar label="Agents" used={3} limit={null} />);
    expect(screen.getByText("3 (unlimited)")).toBeInTheDocument();
  });
});
