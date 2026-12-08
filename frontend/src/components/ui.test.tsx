import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { Pagination, RiskBadge, StatusPill } from "./ui";

describe("ui components", () => {
  it("risk badge always carries a text label, not colour alone", () => {
    render(<RiskBadge band="critical" score={0.912} />);
    expect(screen.getByText("Critical")).toBeInTheDocument();
    expect(screen.getByText("91%")).toBeInTheDocument();
  });

  it("status pill humanises status keys", () => {
    render(<StatusPill status="out_for_delivery" />);
    expect(screen.getByText("out for delivery")).toBeInTheDocument();
  });

  it("pagination reports the range and moves pages", async () => {
    const onPage = vi.fn();
    render(<Pagination page={2} pageSize={25} total={60} onPage={onPage} />);
    expect(screen.getByText("26-50 of 60")).toBeInTheDocument();
    await userEvent.click(screen.getByLabelText("Next page"));
    expect(onPage).toHaveBeenCalledWith(3);
    await userEvent.click(screen.getByLabelText("Previous page"));
    expect(onPage).toHaveBeenCalledWith(1);
  });

  it("disables next on the last page", () => {
    render(<Pagination page={3} pageSize={25} total={60} onPage={() => {}} />);
    expect(screen.getByLabelText("Next page")).toBeDisabled();
  });
});
