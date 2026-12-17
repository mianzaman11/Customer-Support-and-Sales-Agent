import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { AuthProvider } from "../../context/AuthContext";
import { ToastProvider } from "../../context/ToastContext";
import LoginPage from "./LoginPage";
import ProtectedRoute from "../../components/layout/ProtectedRoute";

const me = vi.fn();
const login = vi.fn();
vi.mock("../../api/endpoints", () => ({
  authApi: { me: () => me(), login: (...a: unknown[]) => login(...a) },
}));

function renderAt(path: string) {
  return render(
    <ToastProvider><AuthProvider>
      <MemoryRouter initialEntries={[path]}>
        <Routes>
          <Route path="/login" element={<LoginPage />} />
          <Route path="/app" element={<ProtectedRoute />}><Route index element={<p>Dashboard</p>} /></Route>
        </Routes>
      </MemoryRouter>
    </AuthProvider></ToastProvider>,
  );
}

const ME = {
  user: { id: "u1", email: "a@b.co", full_name: "A", is_verified: true, created_at: "" },
  memberships: [{ organization_id: "o1", organization_name: "Acme", organization_slug: "acme", role: "owner" }],
};

describe("login flow", () => {
  beforeEach(() => { me.mockReset(); login.mockReset(); localStorage.clear(); });

  it("sends signed-out visitors from the dashboard to the login page", async () => {
    me.mockRejectedValue(new Error("401"));
    renderAt("/app");
    expect(await screen.findByRole("heading", { name: "Log in" })).toBeInTheDocument();
  });

  it("validates before calling the API", async () => {
    me.mockRejectedValue(new Error("401"));
    renderAt("/login");
    fireEvent.click(await screen.findByRole("button", { name: "Log in" }));
    expect(await screen.findByText("Enter a valid email")).toBeInTheDocument();
    expect(login).not.toHaveBeenCalled();
  });

  it("logs in, picks the organization and opens the dashboard", async () => {
    me.mockRejectedValue(new Error("401"));
    login.mockResolvedValue(ME);
    renderAt("/login");
    fireEvent.change(await screen.findByLabelText("Email"), { target: { value: "a@b.co" } });
    fireEvent.change(screen.getByLabelText("Password"), { target: { value: "secret123" } });
    fireEvent.click(screen.getByRole("button", { name: "Log in" }));
    expect(await screen.findByText("Dashboard")).toBeInTheDocument();
    expect(login).toHaveBeenCalledWith("a@b.co", "secret123");
    await waitFor(() => expect(localStorage.getItem("currentOrgId")).toBe("o1"));
  });
});
